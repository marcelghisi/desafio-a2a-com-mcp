from typing import Any

import pytest
from conftest import ServidorReal


def h(hora: str, offset: str = "-03:00") -> str:
    return f"2026-11-03T{hora}:00{offset}"


def consultar(servidor: ServidorReal, sala: str, inicio: str, fim: str) -> dict[str, Any]:
    argumentos = {"sala": sala, "inicio": inicio, "fim": fim}
    resposta = servidor.chamar("tools/call", {"name": "consultar_disponibilidade", "arguments": argumentos})
    assert resposta.status == 200
    return resposta.corpo["result"]


def test_sala_ocupada_mostra_a_reserva_em_conflito(servidor: ServidorReal):
    resultado = consultar(servidor, "sala-garagem", h("14:00"), h("15:00"))

    assert not resultado.get("isError")
    assert resultado["structuredContent"] == {
        "sala": "sala-garagem",
        "livre": False,
        "conflitos": [{"id": "res-0001", "inicio": h("14:00"), "fim": h("15:00"), "responsavel": "Marty"}],
    }


def test_intervalo_encostado_e_de_duas_horas_esta_livre(servidor: ServidorReal):
    resultado = consultar(servidor, "sala-garagem", h("15:00"), h("17:00"))

    assert resultado["structuredContent"] == {"sala": "sala-garagem", "livre": True, "conflitos": []}


@pytest.mark.parametrize(
    "sala, inicio, fim, mensagem",
    [
        ("sala-x", h("09:00"), h("10:00"), "Sala inexistente: sala-x"),
        (
            "sala-aquario",
            h("10:00", "+00:00"),
            h("11:00", "+00:00"),
            "Fora da janela de uso: a politica permite reservas entre 08:00 e 20:00",
        ),
        ("sala-aquario", h("09:00"), h("12:00"), "Duracao acima do limite: a politica permite no maximo 2 horas"),
        ("sala-aquario", h("10:00"), h("09:00"), "Intervalo invalido: fim deve ser posterior a inicio"),
    ],
)
def test_erros_de_regra(servidor: ServidorReal, sala: str, inicio: str, fim: str, mensagem: str):
    resultado = consultar(servidor, sala, inicio, fim)

    assert resultado["isError"] is True
    assert resultado["resultType"] == "complete"
    assert resultado["content"][0]["text"].endswith(mensagem)


@pytest.mark.parametrize("inicio", ["amanha", "2026-11-03T09:00:00"])
def test_data_invalida_e_erro_de_execucao_sem_falha_interna(servidor: ServidorReal, inicio: str):
    resultado = consultar(servidor, "sala-aquario", inicio, h("10:00"))

    assert resultado["isError"] is True
    assert "inicio" in resultado["content"][0]["text"]
    assert "Traceback" not in servidor.stderr()
