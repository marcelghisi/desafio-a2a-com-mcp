"""Sobe o servidor real em uma porta livre e fala com ele por HTTP."""

import json
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

RAIZ_DO_PROJETO = Path(__file__).resolve().parents[1]
VERSAO = "2026-07-28"
TRACEPARENT = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"


def meta_padrao() -> dict[str, Any]:
    return {
        "io.modelcontextprotocol/protocolVersion": VERSAO,
        "io.modelcontextprotocol/clientInfo": {"name": "teste", "version": "1.0.0"},
        "io.modelcontextprotocol/clientCapabilities": {"elicitation": {"form": {}}},
    }


@dataclass
class Resposta:
    status: int
    corpo: dict[str, Any]


@dataclass
class ServidorReal:
    url: str
    arquivo_stderr: Path

    def chamar(
        self,
        metodo: str,
        params: dict[str, Any] | None = None,
        *,
        id: int | str = 1,
        meta: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Resposta:
        params = dict(params or {})
        nome = params.get("name") or params.get("uri")
        todos = {"MCP-Protocol-Version": VERSAO, "Mcp-Method": metodo}
        if nome:
            todos["Mcp-Name"] = nome
        params["_meta"] = meta_padrao() if meta is None else meta
        corpo = {"jsonrpc": "2.0", "id": id, "method": metodo, "params": params}
        return self.enviar(json.dumps(corpo).encode(), {**todos, **(headers or {})})

    def enviar(self, corpo: bytes, headers: dict[str, str]) -> Resposta:
        pedido = urllib.request.Request(
            self.url,
            data=corpo,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                **headers,
            },
        )
        try:
            with urllib.request.urlopen(pedido, timeout=10) as resposta:
                return Resposta(resposta.status, json.loads(resposta.read()))
        except urllib.error.HTTPError as erro:
            return Resposta(erro.code, json.loads(erro.read()))

    def stderr(self) -> str:
        return self.arquivo_stderr.read_text(encoding="utf-8")

    def requests_no_log(self) -> list[dict[str, Any]]:
        linhas = [linha for linha in self.stderr().splitlines() if linha.startswith('{"method"')]
        return [json.loads(linha) for linha in linhas]


@pytest.fixture
def servidor(tmp_path: Path) -> Iterator[ServidorReal]:
    with subir_servidor(tmp_path, secrets.token_hex(32)) as real:
        yield real


@contextmanager
def subir_servidor(
    pasta: Path, segredo: str, argumentos: Sequence[str] = ("-m", "central_de_salas")
) -> Iterator[ServidorReal]:
    porta = _porta_livre()
    arquivo = pasta / f"stderr-{porta}.log"
    ambiente = {**os.environ, "MCP_PORT": str(porta), "REQUEST_STATE_SECRET": segredo}
    with arquivo.open("wb") as saida:
        processo = subprocess.Popen(
            [sys.executable, *argumentos], cwd=RAIZ_DO_PROJETO, env=ambiente, stderr=saida
        )
    try:
        _esperar_subir(processo, porta, arquivo)
        yield ServidorReal(f"http://127.0.0.1:{porta}/mcp", arquivo)
    finally:
        processo.terminate()
        try:
            processo.wait(timeout=10)
        except subprocess.TimeoutExpired:
            processo.kill()
            processo.wait()


def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _esperar_subir(processo: subprocess.Popen, porta: int, arquivo: Path) -> None:
    limite = time.monotonic() + 20
    while time.monotonic() < limite:
        if processo.poll() is not None:
            break
        try:
            socket.create_connection(("127.0.0.1", porta), timeout=0.2).close()
            return
        except OSError:
            time.sleep(0.05)
    pytest.fail(f"o servidor nao subiu:\n{arquivo.read_text(encoding='utf-8')}")
