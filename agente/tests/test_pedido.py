import pytest

from agente_de_salas.pedido import ler_escolha, ler_pedido

DATAS = "inicio=2026-11-03T14:00:00-03:00 fim=2026-11-03T15:00:00-03:00"


@pytest.mark.parametrize("responsavel", ["Marty", "Doc Brown", "José da Silva"])
def test_pedido_no_formato(responsavel: str):
    assert ler_pedido(f"reservar sala=sala-garagem {DATAS} responsavel={responsavel}") == {
        "sala": "sala-garagem",
        "inicio": "2026-11-03T14:00:00-03:00",
        "fim": "2026-11-03T15:00:00-03:00",
        "responsavel": responsavel,
    }


def test_valores_nao_sao_validados_pelo_agente():
    assert ler_pedido("reservar sala=x inicio=amanha fim=ontem responsavel=Doc") is not None


@pytest.mark.parametrize(
    "texto",
    [
        "",
        "quero uma sala amanha",
        f"reservar {DATAS} responsavel=Doc",
        f"reservar sala=sala-garagem {DATAS}",
        f"reservar sala=sala-garagem {DATAS} responsavel=",
        f"reservar sala= {DATAS} responsavel=Doc",
        f"reservar sala=a sala=b {DATAS} responsavel=Doc",
        f"reservar sala=a {DATAS} responsavel=Doc sala=b",
        f"reservar {DATAS} sala=a responsavel=Doc",
        f"por favor reservar sala=a {DATAS} responsavel=Doc",
        f"reservar sala=a {DATAS} responsavel=Doc\nreservar sala=b",
        "escolha=sala-garagem",
    ],
)
def test_pedido_fora_do_formato(texto: str):
    assert ler_pedido(texto) is None


@pytest.mark.parametrize(
    "texto, valor",
    [
        ("escolha=sala-fusca", "sala-fusca"),
        ("escolha=recusar", "recusar"),
        ("escolha=", None),
        ("escolha=sala-fusca por favor", None),
        ("sala-fusca", None),
        ("", None),
    ],
)
def test_escolha(texto: str, valor: str | None):
    assert ler_escolha(texto) == valor
