import pytest

from central_de_salas.dados import Reserva, Sala
from central_de_salas.regras import (
    ErroDeRegra,
    Intervalo,
    buscar_alternativas,
    buscar_conflitos,
    ler_instante,
    validar_pedido,
)

JANELA = "Fora da janela de uso: a politica permite reservas entre 08:00 e 20:00"
DURACAO = "Duracao acima do limite: a politica permite no maximo 2 horas"
INTERVALO = "Intervalo invalido: fim deve ser posterior a inicio"


def criar_sala(id: str, capacidade: int = 4) -> Sala:
    return Sala(id=id, nome=id, capacidade=capacidade, recursos=[])


def criar_reserva(sala: str, inicio: str, fim: str) -> Reserva:
    return Reserva(id="res-0001", sala=sala, inicio=h(inicio), fim=h(fim), responsavel="Doc")


def h(hora: str, offset: str = "-03:00") -> str:
    return f"2026-11-03T{hora}:00{offset}"


def intervalo(inicio: str, fim: str) -> Intervalo:
    return Intervalo(ler_instante(h(inicio)), ler_instante(h(fim)))


SALAS = [criar_sala("a")]


@pytest.mark.parametrize(
    "inicio, fim",
    [
        (h("08:00"), h("09:00")),
        (h("19:00"), h("20:00")),
        (h("10:00"), h("12:00")),
        (h("11:00", "+00:00"), h("12:00", "+00:00")),
        (h("22:00", "+00:00"), h("23:00", "+00:00")),
    ],
)
def test_bordas_permitidas(inicio: str, fim: str):
    pedida, _ = validar_pedido("a", inicio, fim, SALAS)

    assert pedida.id == "a"


@pytest.mark.parametrize(
    "inicio, fim, mensagem",
    [
        (h("07:59"), h("09:00"), JANELA),
        (h("19:00"), h("20:01"), JANELA),
        (h("10:00", "+00:00"), h("11:00", "+00:00"), JANELA),
        (h("10:00"), h("12:01"), DURACAO),
        (h("10:00"), "2026-11-04T10:00:00-03:00", DURACAO),
        (h("10:00"), h("09:00"), INTERVALO),
        (h("10:00"), h("10:00"), INTERVALO),
        (h("10:00"), h("13:00", "+00:00"), INTERVALO),
    ],
)
def test_pedidos_recusados(inicio: str, fim: str, mensagem: str):
    with pytest.raises(ErroDeRegra) as erro:
        validar_pedido("a", inicio, fim, SALAS)

    assert str(erro.value) == mensagem


def test_ordem_das_validacoes():
    with pytest.raises(ErroDeRegra, match="^Sala inexistente: x$"):
        validar_pedido("x", h("07:00"), h("12:00"), SALAS)
    with pytest.raises(ErroDeRegra, match="^Fora da janela"):
        validar_pedido("a", h("07:00"), h("12:00"), SALAS)


@pytest.mark.parametrize("texto", ["amanha", "2026-11-03T14:00:00", "2026-13-03T14:00:00-03:00", "0001-01-01T00:00:00+05:00"])
def test_data_sem_offset_ou_invalida(texto: str):
    with pytest.raises(ValueError):
        ler_instante(texto)


@pytest.mark.parametrize(
    "inicio, fim, conflita",
    [
        ("13:00", "14:00", False),
        ("15:00", "16:00", False),
        ("13:30", "14:01", True),
        ("14:59", "15:30", True),
        ("14:15", "14:45", True),
        ("13:30", "15:30", True),
    ],
)
def test_sobreposicao(inicio: str, fim: str, conflita: bool):
    reservas = [criar_reserva("a", "14:00", "15:00")]

    assert bool(buscar_conflitos("a", intervalo(inicio, fim), reservas)) is conflita
    assert buscar_conflitos("b", intervalo(inicio, fim), reservas) == []


def test_alternativas_ordenadas_por_capacidade_e_id_com_limite_de_tres():
    pedida = criar_sala("pedida", 10)
    salas = [
        criar_sala("grande", 30),
        criar_sala("c", 12),
        pedida,
        criar_sala("b", 12),
        criar_sala("igual", 10),
        criar_sala("pequena", 9),
        criar_sala("ocupada", 11),
    ]
    reservas = [criar_reserva("pedida", "14:00", "15:00"), criar_reserva("ocupada", "14:30", "15:30")]

    alternativas = buscar_alternativas(pedida, intervalo("14:00", "15:00"), salas, reservas)

    assert [sala.id for sala in alternativas] == ["igual", "b", "c"]
