import os
import subprocess
import sys

import pytest
from conftest import RAIZ_DO_PROJETO

CURTO = "valor-curto-demais-para-usar-01"


@pytest.mark.parametrize("segredo", [None, "", CURTO])
def test_servidor_nao_sobe_sem_segredo_valido(segredo: str | None):
    assert len(CURTO.encode()) == 31
    ambiente = {nome: valor for nome, valor in os.environ.items() if nome != "REQUEST_STATE_SECRET"}
    ambiente["MCP_PORT"] = "0"
    if segredo is not None:
        ambiente["REQUEST_STATE_SECRET"] = segredo

    processo = subprocess.run(
        [sys.executable, "-m", "central_de_salas"],
        cwd=RAIZ_DO_PROJETO,
        env=ambiente,
        capture_output=True,
        text=True,
        timeout=20,
    )

    assert processo.returncode != 0
    assert "REQUEST_STATE_SECRET" in processo.stderr
    assert "secrets.token_hex(32)" in processo.stderr
    assert "Traceback" not in processo.stderr
    assert CURTO not in processo.stdout + processo.stderr
