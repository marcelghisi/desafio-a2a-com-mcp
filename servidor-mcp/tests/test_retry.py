from typing import Any

import pytest
from apoio import DE_GARAGEM, aceitar, opcoes, pausar, proximo_id, reservar, responder
from conftest import ServidorReal


@pytest.mark.parametrize("sala", ["sala-fusca", "sala-mirante"])
def test_aceite_reserva_a_sala_escolhida(servidor: ServidorReal, sala: str):
    pausa = pausar(servidor, DE_GARAGEM)

    resposta = responder(servidor, DE_GARAGEM, pausa, aceitar(sala))

    assert resposta.status == 200
    resultado = resposta.corpo["result"]
    assert resultado["resultType"] == "complete"
    assert not resultado.get("isError")
    assert resultado["structuredContent"] == {
        **DE_GARAGEM,
        "sala": sala,
        "reserva": "res-0003",
        "reservado": True,
        "politica": "2026-11-01",
        "motivo": None,
    }


@pytest.mark.parametrize("acao", ["decline", "cancel"])
def test_recusa_conclui_sem_reservar(servidor: ServidorReal, acao: str):
    pausa = pausar(servidor, DE_GARAGEM)

    resultado = responder(servidor, DE_GARAGEM, pausa, {"action": acao}).corpo["result"]

    assert resultado["resultType"] == "complete"
    assert not resultado.get("isError")
    assert resultado["structuredContent"] == {
        "reserva": None,
        "reservado": False,
        "sala": None,
        "inicio": None,
        "fim": None,
        "responsavel": None,
        "politica": None,
        "motivo": "recusado",
    }
    assert proximo_id(servidor) == "res-0003"


def test_sala_ocupada_durante_a_pausa_gera_nova_pausa(servidor: ServidorReal):
    primeira = pausar(servidor, DE_GARAGEM)
    reservar(servidor, {**DE_GARAGEM, "sala": "sala-fusca"})

    segunda = responder(servidor, DE_GARAGEM, primeira, aceitar("sala-fusca")).corpo["result"]

    assert segunda["resultType"] == "input_required"
    assert opcoes(segunda) == ["sala-mirante"]
    final = responder(servidor, DE_GARAGEM, segunda, aceitar("sala-mirante")).corpo["result"]
    assert final["structuredContent"]["sala"] == "sala-mirante"


def test_todas_ocupadas_durante_a_pausa_e_erro_de_execucao(servidor: ServidorReal):
    pausa = pausar(servidor, DE_GARAGEM)
    reservar(servidor, {**DE_GARAGEM, "sala": "sala-fusca"})
    reservar(servidor, {**DE_GARAGEM, "sala": "sala-mirante"})

    resultado = responder(servidor, DE_GARAGEM, pausa, aceitar("sala-fusca")).corpo["result"]

    assert resultado["isError"] is True
    assert resultado["content"][0]["text"].endswith("Sem alternativas disponiveis no intervalo")


@pytest.mark.parametrize(
    "resposta",
    [aceitar("sala-aquario"), aceitar("sala-garagem"), {"action": "accept", "content": {}}, {"action": "accept"}],
)
def test_escolha_fora_das_alternativas_e_recusada(servidor: ServidorReal, resposta: dict[str, Any]):
    pausa = pausar(servidor, DE_GARAGEM)

    recusado = responder(servidor, DE_GARAGEM, pausa, resposta)

    assert recusado.corpo["error"]["code"] == -32602
    assert proximo_id(servidor) == "res-0003"


@pytest.mark.parametrize("respostas", [{}, {"inputResponses": {"outra_chave": aceitar("sala-fusca")}}])
def test_retry_sem_a_resposta_esperada_e_recusado(servidor: ServidorReal, respostas: dict[str, Any]):
    pausa = pausar(servidor, DE_GARAGEM)

    recusado = reservar(servidor, DE_GARAGEM, requestState=pausa["requestState"], **respostas)

    assert recusado.corpo["error"]["code"] == -32602
    assert proximo_id(servidor) == "res-0003"
