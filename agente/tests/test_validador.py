import re
import subprocess
import sys
from pathlib import Path

from conftest import AgenteReal, ServidorMCP

RAIZ = Path(__file__).resolve().parents[2]


def test_validador_oficial_aprova_os_dois_processos(agente: AgenteReal, servidor_mcp: ServidorMCP):
    # why: usa localhost, como no comando que o avaliador executa.
    execucao = subprocess.run(
        [
            sys.executable,
            str(RAIZ / "validador" / "validar.py"),
            "--agente",
            agente.base.replace("127.0.0.1", "localhost"),
            "--mcp",
            f"http://localhost:{servidor_mcp.porta}",
        ],
        capture_output=True,
        text=True,
        timeout=120,
    )

    falhas = [linha for linha in execucao.stdout.splitlines() if linha.startswith("FAIL")]
    assert falhas == [], execucao.stderr
    assert "resumo: 36 passaram, 0 falharam, de 36 verificacoes" in execucao.stdout
    assert execucao.returncode == 0

    impresso = re.search(r"trace-id desta execucao: ([0-9a-f]{32})", execucao.stdout)
    assert impresso is not None
    recebidos = {item["traceparent"].split("-")[1] for item in servidor_mcp.requests_no_log() if "traceparent" in item}
    assert impresso[1] in recebidos
