"""Sobe os dois processos reais e grava os requests que o agente envia ao servidor MCP."""

import json
import os
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

PROJETO_AGENTE = Path(__file__).resolve().parents[1]
PROJETO_MCP = Path(__file__).resolve().parents[2] / "servidor-mcp"
PYTHON_MCP = PROJETO_MCP / ".venv" / "bin" / "python"


@dataclass
class ServidorMCP:
    porta: int
    arquivo_stderr: Path

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.porta}/mcp"

    def requests_no_log(self) -> list[dict[str, Any]]:
        linhas = self.arquivo_stderr.read_text(encoding="utf-8").splitlines()
        return [json.loads(linha) for linha in linhas if linha.startswith('{"method"')]


@pytest.fixture
def servidor_mcp(tmp_path: Path) -> Iterator[ServidorMCP]:
    with subir_servidor_mcp(tmp_path, porta_livre(), secrets.token_hex(32)) as servidor:
        yield servidor


@contextmanager
def subir_servidor_mcp(pasta: Path, porta: int, segredo: str) -> Iterator[ServidorMCP]:
    if not PYTHON_MCP.exists():
        pytest.fail("instale antes o servidor MCP: uv sync --locked --directory servidor-mcp")
    arquivo = pasta / f"mcp-{time.monotonic_ns()}.log"
    ambiente = {**os.environ, "MCP_PORT": str(porta), "REQUEST_STATE_SECRET": segredo}
    with arquivo.open("wb") as saida:
        processo = subprocess.Popen(
            [str(PYTHON_MCP), "-m", "central_de_salas"], cwd=PROJETO_MCP, env=ambiente, stderr=saida
        )
    try:
        esperar_porta(processo, porta, arquivo)
        yield ServidorMCP(porta, arquivo)
    finally:
        encerrar(processo)


@dataclass
class AgenteReal:
    base: str
    arquivo_stderr: Path

    def enviar(
        self,
        texto: str,
        *,
        task_id: str | None = None,
        headers: dict[str, str] | None = None,
        **campos: Any,
    ) -> dict[str, Any]:
        mensagem = {"messageId": f"msg-{secrets.token_hex(6)}", "role": "ROLE_USER", "parts": [{"text": texto}]}
        if task_id is not None:
            mensagem["taskId"] = task_id
        return self.rpc("SendMessage", {"message": {**mensagem, **campos}}, headers)

    def rpc(self, metodo: str, params: Any, headers: dict[str, str] | None = None) -> dict[str, Any]:
        corpo = {"jsonrpc": "2.0", "id": 7, "method": metodo, "params": params}
        resposta = self.postar(json.dumps(corpo).encode(), headers)
        assert resposta["id"] == 7
        return resposta

    def postar(self, corpo: bytes, headers: dict[str, str] | None = None) -> dict[str, Any]:
        pedido = urllib.request.Request(
            f"{self.base}/a2a",
            data=corpo,
            headers={"Content-Type": "application/json", **(headers or {})},
            method="POST",
        )
        with urllib.request.urlopen(pedido, timeout=20) as resposta:
            assert resposta.status == 200
            return json.loads(resposta.read())


@pytest.fixture
def agente(tmp_path: Path, servidor_mcp: ServidorMCP) -> Iterator[AgenteReal]:
    with subir_agente(tmp_path, servidor_mcp.url) as real:
        yield real


@contextmanager
def subir_agente(pasta: Path, url_do_mcp: str) -> Iterator[AgenteReal]:
    porta = porta_livre()
    arquivo = pasta / f"agente-{porta}.log"
    ambiente = {**os.environ, "AGENTE_PORT": str(porta), "MCP_URL": url_do_mcp}
    with arquivo.open("wb") as saida:
        processo = subprocess.Popen(
            [sys.executable, "-m", "agente_de_salas"], cwd=PROJETO_AGENTE, env=ambiente, stderr=saida
        )
    try:
        esperar_porta(processo, porta, arquivo)
        yield AgenteReal(f"http://127.0.0.1:{porta}", arquivo)
    finally:
        encerrar(processo)


@dataclass
class Gravacao:
    url: str
    requests: list[dict[str, Any]] = field(default_factory=list)


@contextmanager
def gravar(destino: str) -> Iterator[Gravacao]:
    """Proxy que repassa cada request ao servidor real e guarda headers e corpo."""

    class Repasse(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            corpo = self.rfile.read(int(self.headers["Content-Length"]))
            headers = {nome.lower(): valor for nome, valor in self.headers.items()}
            gravacao.requests.append({"headers": headers, "corpo": json.loads(corpo)})
            repassados = {n: v for n, v in headers.items() if n not in {"host", "content-length", "connection"}}
            pedido = urllib.request.Request(destino, data=corpo, headers=repassados, method="POST")
            try:
                with urllib.request.urlopen(pedido, timeout=10) as resposta:
                    status, tipo, conteudo = resposta.status, resposta.headers["Content-Type"], resposta.read()
            except urllib.error.HTTPError as erro:
                status, tipo, conteudo = erro.code, erro.headers["Content-Type"], erro.read()
            self.send_response(status)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(conteudo)))
            self.end_headers()
            self.wfile.write(conteudo)

        def log_message(self, *_: Any) -> None:
            pass

    proxy = ThreadingHTTPServer(("127.0.0.1", 0), Repasse)
    gravacao = Gravacao(f"http://127.0.0.1:{proxy.server_port}/mcp")
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    try:
        yield gravacao
    finally:
        proxy.shutdown()
        proxy.server_close()


def porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def esperar_porta(processo: subprocess.Popen, porta: int, arquivo: Path) -> None:
    limite = time.monotonic() + 20
    while time.monotonic() < limite and processo.poll() is None:
        try:
            socket.create_connection(("127.0.0.1", porta), timeout=0.2).close()
            return
        except OSError:
            time.sleep(0.05)
    pytest.fail(f"o processo nao subiu:\n{arquivo.read_text(encoding='utf-8')}")


def encerrar(processo: subprocess.Popen) -> None:
    processo.terminate()
    try:
        processo.wait(timeout=10)
    except subprocess.TimeoutExpired:
        processo.kill()
        processo.wait()
