import asyncio
import secrets
from pathlib import Path
from typing import Any

import pytest
from conftest import ServidorMCP, gravar, porta_livre, subir_servidor_mcp

from mcp.types import ElicitRequest, ElicitRequestFormParams, InputRequiredResult

from agente_de_salas.host_mcp import (
    FALHA_GENERICA,
    Abertura,
    Concluida,
    Erro,
    Pausada,
    Recusada,
    RespostaInesperada,
    _ler_pausa,
    conectar,
)

TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"
TRACEPARENT = f"00-{TRACE}-00f067aa0ba902b7-01"
LIVRE = {
    "sala": "sala-aquario",
    "inicio": "2026-11-03T14:00:00-03:00",
    "fim": "2026-11-03T15:00:00-03:00",
    "responsavel": "Doc",
}
OCUPADA = {**LIVRE, "sala": "sala-garagem"}


def abrir(url: str, argumentos: dict[str, str], traceparent: str | None = None) -> Abertura:
    async def executar() -> Abertura:
        async with conectar(url) as host:
            return await host.abrir(argumentos, traceparent)

    return asyncio.run(executar())


def test_reserva_livre_descobre_le_a_politica_e_chama(servidor_mcp: ServidorMCP):
    abertura = abrir(servidor_mcp.url, LIVRE, TRACEPARENT)

    assert isinstance(abertura.resultado, Concluida)
    assert abertura.resultado.reserva["reserva"] == "res-0003"
    assert abertura.politica == "2026-11-01"
    log = servidor_mcp.requests_no_log()
    assert [item["method"] for item in log] == ["tools/list", "resources/read", "tools/call"]
    assert all(item["traceparent"].split("-")[1] == TRACE for item in log)


def test_sem_traceparent_o_campo_nao_e_enviado(servidor_mcp: ServidorMCP):
    abrir(servidor_mcp.url, LIVRE)

    assert all("traceparent" not in item for item in servidor_mcp.requests_no_log())


def test_erro_da_tool_chega_com_o_texto_dela(servidor_mcp: ServidorMCP):
    abertura = abrir(servidor_mcp.url, {**LIVRE, "sala": "sala-x"})

    assert isinstance(abertura.resultado, Erro)
    assert abertura.resultado.mensagem.endswith("Sala inexistente: sala-x")


def test_conflito_chega_como_pausa_sem_resposta_automatica(servidor_mcp: ServidorMCP):
    pausa = abrir(servidor_mcp.url, OCUPADA).resultado

    assert isinstance(pausa, Pausada)
    assert pausa.alternativas == ["sala-fusca", "sala-mirante"]
    assert pausa.argumentos == OCUPADA
    assert pausa.request_state
    assert pausa.request_state not in repr(pausa)
    assert [item["method"] for item in servidor_mcp.requests_no_log()].count("tools/call") == 1


def test_recusa(servidor_mcp: ServidorMCP):
    async def executar():
        async with conectar(servidor_mcp.url) as host:
            pausa = (await host.abrir(OCUPADA, None)).resultado
            return await host.recusar(pausa, None)

    assert asyncio.run(executar()) == Recusada()


def test_wire_de_todos_os_requests(servidor_mcp: ServidorMCP):
    async def executar(url: str):
        async with conectar(url) as host:
            pausa = (await host.abrir(OCUPADA, TRACEPARENT)).resultado
            return pausa, await host.escolher(pausa, "sala-fusca", TRACEPARENT)

    with gravar(servidor_mcp.url) as gravacao:
        pausa, final = asyncio.run(executar(gravacao.url))

    assert isinstance(final, Concluida)
    assert final.reserva["sala"] == "sala-fusca"
    corpos = [item["corpo"] for item in gravacao.requests]
    assert [corpo["method"] for corpo in corpos] == ["tools/list", "resources/read", "tools/call", "tools/call"]
    for item in gravacao.requests:
        headers, corpo = item["headers"], item["corpo"]
        meta = corpo["params"]["_meta"]
        assert meta["io.modelcontextprotocol/protocolVersion"] == "2026-07-28"
        assert meta["io.modelcontextprotocol/clientCapabilities"] == {"elicitation": {"form": {}}}
        assert meta["traceparent"].split("-")[1] == TRACE
        assert headers["mcp-protocol-version"] == "2026-07-28"
        assert headers["mcp-method"] == corpo["method"]
        nome = corpo["params"].get("name") or corpo["params"].get("uri")
        assert headers.get("mcp-name") == nome

    inicial, retry = corpos[2], corpos[3]
    assert retry["id"] != inicial["id"]
    assert retry["params"]["arguments"] == inicial["params"]["arguments"] == OCUPADA
    assert retry["params"]["requestState"] == pausa.request_state
    assert retry["params"]["inputResponses"] == {
        pausa.chave: {"action": "accept", "content": {"sala": "sala-fusca"}}
    }


def test_retry_com_restart_do_servidor_no_meio(tmp_path: Path):
    porta, segredo = porta_livre(), secrets.token_hex(32)

    async def executar():
        with subir_servidor_mcp(tmp_path, porta, segredo) as antes:
            contexto = conectar(antes.url)
            host = await contexto.__aenter__()
            pausa = (await host.abrir(OCUPADA, TRACEPARENT)).resultado
        with subir_servidor_mcp(tmp_path, porta, segredo) as depois:
            final = await host.escolher(pausa, "sala-mirante", TRACEPARENT)
            await contexto.__aexit__(None, None, None)
        return antes, depois, final

    antes, depois, final = asyncio.run(executar())

    assert isinstance(final, Concluida)
    assert final.reserva["sala"] == "sala-mirante"
    [retry] = depois.requests_no_log()
    assert retry["method"] == "tools/call"
    assert retry["id"] not in [item["id"] for item in antes.requests_no_log()]


def test_servidor_fora_do_ar_e_erro_tratado_e_o_agente_se_recupera(tmp_path: Path):
    porta = porta_livre()

    async def executar():
        async with conectar(f"http://127.0.0.1:{porta}/mcp") as host:
            fora = await host.abrir(LIVRE, None)
            with subir_servidor_mcp(tmp_path, porta, secrets.token_hex(32)):
                return fora, await host.abrir(LIVRE, None)

    fora, de_volta = asyncio.run(executar())

    assert fora == Abertura(Erro(FALHA_GENERICA))
    assert isinstance(de_volta.resultado, Concluida)


def pausa_com(campo: dict[str, Any]) -> InputRequiredResult:
    schema = {"type": "object", "properties": {"sala": {"type": "string", **campo}}, "required": ["sala"]}
    pedido = ElicitRequest(params=ElicitRequestFormParams(message="Escolha", requested_schema=schema))
    return InputRequiredResult(input_requests={"chave": pedido}, request_state="estado")


@pytest.mark.parametrize("campo, esperadas", [({"enum": ["b", "a"]}, ["b", "a"]), ({"const": "a"}, ["a"])])
def test_alternativas_em_enum_ou_const(campo: dict[str, Any], esperadas: list[str]):
    assert _ler_pausa(pausa_com(campo), LIVRE).alternativas == esperadas


@pytest.mark.parametrize("campo", [{}, {"enum": []}])
def test_pausa_sem_alternativas_e_resposta_inesperada(campo: dict[str, Any]):
    with pytest.raises(RespostaInesperada):
        _ler_pausa(pausa_com(campo), LIVRE)
