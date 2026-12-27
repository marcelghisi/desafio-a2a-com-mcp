import json
from pathlib import Path

import pytest
from conftest import ServidorReal, meta_padrao

DADOS = Path(__file__).resolve().parents[2] / "dados"


def test_tools_list_descreve_listar_salas(servidor: ServidorReal):
    resposta = servidor.chamar("tools/list")

    assert resposta.status == 200
    tools = {tool["name"]: tool for tool in resposta.corpo["result"]["tools"]}
    assert tools["listar_salas"]["inputSchema"]["type"] == "object"
    assert "salas" in tools["listar_salas"]["outputSchema"]["properties"]


def test_resposta_identifica_o_servidor(servidor: ServidorReal):
    meta = servidor.chamar("tools/list").corpo["result"]["_meta"]

    assert meta["io.modelcontextprotocol/serverInfo"] == {"name": "central-de-salas", "version": "1.0.0"}


def test_listar_salas_devolve_as_cinco_salas_nos_dois_formatos(servidor: ServidorReal):
    resposta = servidor.chamar("tools/call", {"name": "listar_salas", "arguments": {}})

    assert resposta.status == 200
    resultado = resposta.corpo["result"]
    assert resultado["resultType"] == "complete"
    salas = json.loads((DADOS / "salas.json").read_text(encoding="utf-8"))
    assert len(salas) == 5
    assert resultado["structuredContent"] == {"salas": salas}
    assert resultado["content"][0]["type"] == "text"
    assert json.loads(resultado["content"][0]["text"]) == resultado["structuredContent"]


@pytest.mark.parametrize("ausente", ["protocolVersion", "clientCapabilities"])
def test_meta_incompleto_e_recusado(servidor: ServidorReal, ausente: str):
    meta = meta_padrao()
    del meta[f"io.modelcontextprotocol/{ausente}"]

    resposta = servidor.chamar("tools/list", meta=meta)

    assert resposta.status == 400
    assert resposta.corpo["error"]["code"] == -32602


@pytest.mark.parametrize("header, valor", [("Mcp-Method", "tools/list"), ("Mcp-Name", "outra_tool")])
def test_header_diferente_do_corpo_e_recusado(servidor: ServidorReal, header: str, valor: str):
    resposta = servidor.chamar("tools/call", {"name": "listar_salas", "arguments": {}}, headers={header: valor})

    assert resposta.status == 400
    assert resposta.corpo["error"]["code"] == -32020


def test_politica_e_identica_ao_arquivo(servidor: ServidorReal):
    resposta = servidor.chamar("resources/read", {"uri": "politica://uso"})

    assert resposta.status == 200
    [conteudo] = resposta.corpo["result"]["contents"]
    assert conteudo["uri"] == "politica://uso"
    assert conteudo["mimeType"] == "text/markdown"
    assert conteudo["text"].encode() == (DADOS / "politica-de-uso.md").read_bytes()


def test_resource_inexistente_e_recusado(servidor: ServidorReal):
    resposta = servidor.chamar("resources/read", {"uri": "politica://outra"})

    assert resposta.corpo["error"]["code"] == -32602


def test_tool_inexistente_e_recusada(servidor: ServidorReal):
    corpo = servidor.chamar("tools/call", {"name": "nao_existe", "arguments": {}}).corpo

    recusada_no_protocolo = corpo.get("error", {}).get("code") == -32602
    recusada_na_execucao = corpo.get("result", {}).get("isError") is True
    assert recusada_no_protocolo or recusada_na_execucao
