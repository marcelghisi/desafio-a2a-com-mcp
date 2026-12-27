import ast
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[2]
COMMIT_INICIAL = "263f17e"
SDKS_DE_LLM = re.compile(
    r"^(openai|anthropic|google-genai|google-generativeai|google-adk|mistralai|cohere|groq|ollama|litellm"
    r"|langchain.*|llama-index.*|transformers|boto3|together|replicate)$"
)


def git(*argumentos: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", "-C", str(RAIZ), *argumentos], capture_output=True, text=True)


def importados(arquivo: Path) -> set[str]:
    modulos = set()
    for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
        if isinstance(no, ast.Import):
            modulos.update(nome.name.split(".")[0] for nome in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module:
            modulos.add(no.module.split(".")[0])
    return modulos


def test_agente_nao_importa_o_servidor_nem_le_os_dados():
    arquivos = list((RAIZ / "agente" / "agente_de_salas").glob("**/*.py"))
    assert arquivos
    for arquivo in arquivos:
        assert "central_de_salas" not in importados(arquivo), arquivo.name
        texto = arquivo.read_text(encoding="utf-8")
        assert not re.search(r"salas\.json|reservas\.json|politica-de-uso", texto), arquivo.name


@pytest.mark.parametrize("projeto", ["agente", "servidor-mcp"])
def test_nenhum_sdk_de_llm_nas_dependencias(projeto: str):
    travadas = tomllib.loads((RAIZ / projeto / "uv.lock").read_text(encoding="utf-8"))["package"]

    nomes = {pacote["name"] for pacote in travadas}
    assert "mcp" in nomes
    assert {nome for nome in nomes if SDKS_DE_LLM.match(nome)} == set()


def test_arquivos_do_starter_nao_mudaram():
    if git("cat-file", "-e", f"{COMMIT_INICIAL}^{{commit}}").returncode != 0:
        pytest.skip("o historico do git nao esta disponivel")
    pastas = ("dados", "validador", "exemplos")

    diferenca = git("diff", "--name-only", COMMIT_INICIAL, "--", *pastas)
    novos = git("ls-files", "--others", "--exclude-standard", "--", *pastas)

    assert (diferenca.returncode, diferenca.stdout) == (0, "")
    assert (novos.returncode, novos.stdout) == (0, "")
