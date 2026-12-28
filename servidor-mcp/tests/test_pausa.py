from typing import Any

import pytest
from conftest import Resposta, ServidorReal, meta_padrao


def h(hora: str) -> str:
    return f"2026-11-03T{hora}:00-03:00"


def reservar(servidor: ServidorReal, sala: str, inicio: str, fim: str, meta: dict[str, Any] | None = None) -> Resposta:
    argumentos = {"sala": sala, "inicio": inicio, "fim": fim, "responsavel": "Doc"}
    return servidor.chamar("tools/call", {"name": "reservar_sala", "arguments": argumentos}, meta=meta)


def com_elicitation(capability: dict[str, Any] | None) -> dict[str, Any]:
    capabilities = {} if capability is None else {"elicitation": capability}
    return {**meta_padrao(), "io.modelcontextprotocol/clientCapabilities": capabilities}


def test_conflito_pausa_com_formulario_e_estado(servidor: ServidorReal):
    resposta = reservar(servidor, "sala-garagem", h("14:00"), h("15:00"))

    assert resposta.status == 200
    resultado = resposta.corpo["result"]
    assert resultado["resultType"] == "input_required"
    assert isinstance(resultado["requestState"], str) and resultado["requestState"]
    [pedido] = resultado["inputRequests"].values()
    assert pedido["method"] == "elicitation/create"
    assert pedido["params"]["mode"] == "form"
    assert pedido["params"]["message"] == (
        "A sala pedida esta ocupada nesse intervalo. Escolha uma alternativa."
    )
    schema = pedido["params"]["requestedSchema"]
    assert schema["type"] == "object"
    assert schema["required"] == ["sala"]
    assert list(schema["properties"]) == ["sala"]
    assert schema["properties"]["sala"]["type"] == "string"
    assert schema["properties"]["sala"]["enum"] == ["sala-fusca", "sala-mirante"]


def test_pausa_nao_cria_reserva_nem_expoe_o_pedido(servidor: ServidorReal):
    pausa = reservar(servidor, "sala-garagem", h("14:00"), h("15:00")).corpo["result"]

    assert "sala-garagem" not in pausa["requestState"]
    assert pausa["requestState"] not in servidor.stderr()
    seguinte = reservar(servidor, "sala-aquario", h("14:00"), h("15:00")).corpo["result"]
    assert seguinte["structuredContent"]["reserva"] == "res-0003"


@pytest.mark.parametrize("capability", [None, {"url": {}}])
def test_cliente_sem_formulario_e_recusado(servidor: ServidorReal, capability: dict[str, Any] | None):
    resposta = reservar(servidor, "sala-garagem", h("14:00"), h("15:00"), meta=com_elicitation(capability))

    assert resposta.status == 400
    assert resposta.corpo["error"]["code"] == -32021
    assert resposta.corpo["error"]["data"] == {"requiredCapabilities": {"elicitation": {"form": {}}}}


def test_sem_elicitation_a_reserva_livre_funciona(servidor: ServidorReal):
    resposta = reservar(servidor, "sala-aquario", h("09:00"), h("10:00"), meta=com_elicitation(None))

    assert resposta.corpo["result"]["structuredContent"]["reservado"] is True


@pytest.mark.parametrize("capability", [None, {"form": {}}])
def test_conflito_sem_alternativas_e_erro_de_execucao(servidor: ServidorReal, capability: dict[str, Any] | None):
    reservar(servidor, "sala-mirante", h("10:00"), h("11:00"))

    resposta = reservar(servidor, "sala-mirante", h("10:00"), h("11:00"), meta=com_elicitation(capability))

    assert resposta.status == 200
    resultado = resposta.corpo["result"]
    assert resultado["isError"] is True
    assert resultado["content"][0]["text"].endswith("Sem alternativas disponiveis no intervalo")
    assert "inputRequests" not in resultado
