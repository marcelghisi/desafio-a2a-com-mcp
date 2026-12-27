"""Pedidos de reserva usados pelos testes do ciclo de pausa e retry."""

from typing import Any

from conftest import Resposta, ServidorReal

DE_GARAGEM = {
    "sala": "sala-garagem",
    "inicio": "2026-11-03T14:00:00-03:00",
    "fim": "2026-11-03T15:00:00-03:00",
    "responsavel": "Doc",
}


def reservar(servidor: ServidorReal, argumentos: dict[str, str], **extras: Any) -> Resposta:
    return servidor.chamar("tools/call", {"name": "reservar_sala", "arguments": argumentos, **extras}, id=1)


def pausar(servidor: ServidorReal, argumentos: dict[str, str]) -> dict[str, Any]:
    resultado = reservar(servidor, argumentos).corpo["result"]
    assert resultado["resultType"] == "input_required"
    return resultado


def responder(
    servidor: ServidorReal,
    argumentos: dict[str, str],
    pausa: dict[str, Any],
    resposta: dict[str, Any],
    estado: str | None = None,
) -> Resposta:
    [chave] = pausa["inputRequests"]
    extras = {"inputResponses": {chave: resposta}, "requestState": estado or pausa["requestState"]}
    params = {"name": "reservar_sala", "arguments": argumentos, **extras}
    return servidor.chamar("tools/call", params, id=2)


def aceitar(sala: str) -> dict[str, Any]:
    return {"action": "accept", "content": {"sala": sala}}


def opcoes(pausa: dict[str, Any]) -> list[str]:
    [pedido] = pausa["inputRequests"].values()
    return pedido["params"]["requestedSchema"]["properties"]["sala"]["enum"]


def proximo_id(servidor: ServidorReal) -> str:
    """Cria uma reserva qualquer: o id mostra quantas já existiam."""
    livre = {**DE_GARAGEM, "sala": "sala-aquario"}
    return reservar(servidor, livre).corpo["result"]["structuredContent"]["reserva"]
