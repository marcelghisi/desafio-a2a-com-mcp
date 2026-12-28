import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from conftest import ServidorReal


def h(hora: str) -> str:
    return f"2026-11-03T{hora}:00-03:00"


def chamar_tool(servidor: ServidorReal, nome: str, **argumentos: str) -> dict[str, Any]:
    resposta = servidor.chamar("tools/call", {"name": nome, "arguments": argumentos})
    assert resposta.status == 200
    return resposta.corpo["result"]


def reservar(servidor: ServidorReal, sala: str, inicio: str, fim: str) -> dict[str, Any]:
    return chamar_tool(servidor, "reservar_sala", sala=sala, inicio=inicio, fim=fim, responsavel="Doc")


def conflitos(servidor: ServidorReal, sala: str, inicio: str, fim: str) -> list[dict[str, Any]]:
    resultado = chamar_tool(servidor, "consultar_disponibilidade", sala=sala, inicio=inicio, fim=fim)
    return resultado["structuredContent"]["conflitos"]


def test_reserva_em_intervalo_livre(servidor: ServidorReal):
    resultado = reservar(servidor, "sala-aquario", h("09:00"), h("10:00"))

    assert resultado["resultType"] == "complete"
    assert not resultado.get("isError")
    assert resultado["structuredContent"] == {
        "reserva": "res-0003",
        "reservado": True,
        "sala": "sala-aquario",
        "inicio": h("09:00"),
        "fim": h("10:00"),
        "responsavel": "Doc",
        "politica": "2026-11-01",
        "motivo": None,
    }
    assert json.loads(resultado["content"][0]["text"]) == resultado["structuredContent"]


def test_reserva_criada_aparece_na_consulta(servidor: ServidorReal):
    reservar(servidor, "sala-aquario", h("09:00"), h("10:00"))

    assert conflitos(servidor, "sala-aquario", h("09:30"), h("10:30")) == [
        {"id": "res-0003", "inicio": h("09:00"), "fim": h("10:00"), "responsavel": "Doc"}
    ]


@pytest.mark.parametrize(
    "sala, inicio, fim",
    [
        ("sala-x", h("09:00"), h("10:00")),
        ("sala-aquario", h("07:00"), h("08:00")),
        ("sala-aquario", h("09:00"), h("12:00")),
        ("sala-aquario", h("10:00"), h("09:00")),
    ],
)
def test_erros_iguais_aos_da_consulta_e_sem_reserva(servidor: ServidorReal, sala: str, inicio: str, fim: str):
    da_consulta = chamar_tool(servidor, "consultar_disponibilidade", sala=sala, inicio=inicio, fim=fim)
    da_reserva = reservar(servidor, sala, inicio, fim)

    assert da_reserva["isError"] is True
    assert _mensagem(da_reserva) == _mensagem(da_consulta)
    proxima = reservar(servidor, "sala-aquario", h("09:00"), h("10:00"))
    assert proxima["structuredContent"]["reserva"] == "res-0003"


def test_pedidos_simultaneos_criam_uma_so_reserva(servidor: ServidorReal):
    with ThreadPoolExecutor(8) as executor:
        list(executor.map(lambda _: reservar(servidor, "sala-aquario", h("09:00"), h("10:00")), range(8)))

    assert len(conflitos(servidor, "sala-aquario", h("09:00"), h("10:00"))) == 1


def test_tools_list_traz_exatamente_as_tres_tools(servidor: ServidorReal):
    tools = servidor.chamar("tools/list").corpo["result"]["tools"]

    assert sorted(tool["name"] for tool in tools) == ["consultar_disponibilidade", "listar_salas", "reservar_sala"]
    assert all(tool["inputSchema"]["type"] == "object" and tool["outputSchema"] for tool in tools)


def _mensagem(resultado: dict[str, Any]) -> str:
    return resultado["content"][0]["text"].partition(": ")[2]
