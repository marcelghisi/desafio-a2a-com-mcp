import pytest

from agente_de_salas.traceparent import derivar

TRACE = "4bf92f3577b34da6a3ce929d0e0e4736"
SPAN = "00f067aa0ba902b7"


def test_mantem_o_trace_id_e_troca_o_span():
    primeiro = derivar(f"00-{TRACE}-{SPAN}-01")
    segundo = derivar(f"00-{TRACE}-{SPAN}-01")

    versao, trace, span, flags = primeiro.split("-")
    assert (versao, trace, flags) == ("00", TRACE, "01")
    assert len(span) == 16
    assert len({SPAN, span, segundo.split("-")[2]}) == 3


@pytest.mark.parametrize(
    "valor",
    [
        None,
        "",
        "qualquer coisa",
        f"00-{TRACE}-{SPAN}",
        f"00-{TRACE.upper()}-{SPAN}-01",
        f"ff-{TRACE}-{SPAN}-01",
        f"00-{'0' * 32}-{SPAN}-01",
        f"00-{TRACE}-{'0' * 16}-01",
        f"00-{TRACE}-{SPAN}-01\n",
    ],
)
def test_valor_ausente_ou_malformado_e_ignorado(valor: str | None):
    assert derivar(valor) is None
