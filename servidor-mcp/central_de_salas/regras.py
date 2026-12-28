"""Regras de uso das salas, em funções puras."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, time, timedelta, timezone

from central_de_salas.dados import Reserva, Sala

SAO_PAULO = timezone(timedelta(hours=-3))
ABERTURA = time(8)
FECHAMENTO = time(20)
DURACAO_MAXIMA = timedelta(hours=2)
MAXIMO_DE_ALTERNATIVAS = 3


class ErroDeRegra(Exception):
    """Pedido recusado pela política, com a mensagem que o cliente recebe."""


@dataclass(frozen=True)
class Intervalo:
    inicio: datetime
    fim: datetime

    def sobrepoe(self, outro: "Intervalo") -> bool:
        return self.inicio < outro.fim and outro.inicio < self.fim


def ler_instante(texto: str) -> datetime:
    """Lê uma data ISO 8601 com offset, já no horário de São Paulo."""
    instante = datetime.fromisoformat(texto)
    if instante.tzinfo is None:
        raise ValueError("a data precisa ter offset, como -03:00")
    try:
        return instante.astimezone(SAO_PAULO)
    except OverflowError:
        raise ValueError("data fora do limite suportado") from None


def validar_pedido(sala: str, inicio: str, fim: str, salas: Iterable[Sala]) -> tuple[Sala, Intervalo]:
    # invariant: a ordem é a do enunciado e decide qual mensagem sai quando mais de uma regra falha.
    pedida = next((item for item in salas if item.id == sala), None)
    if pedida is None:
        raise ErroDeRegra(f"Sala inexistente: {sala}")
    intervalo = Intervalo(ler_instante(inicio), ler_instante(fim))
    if not all(ABERTURA <= instante.time() <= FECHAMENTO for instante in (intervalo.inicio, intervalo.fim)):
        raise ErroDeRegra("Fora da janela de uso: a politica permite reservas entre 08:00 e 20:00")
    if intervalo.fim - intervalo.inicio > DURACAO_MAXIMA:
        raise ErroDeRegra("Duracao acima do limite: a politica permite no maximo 2 horas")
    if intervalo.fim <= intervalo.inicio:
        raise ErroDeRegra("Intervalo invalido: fim deve ser posterior a inicio")
    return pedida, intervalo


def buscar_conflitos(sala: str, intervalo: Intervalo, reservas: Iterable[Reserva]) -> list[Reserva]:
    return [
        reserva
        for reserva in reservas
        if reserva.sala == sala
        and intervalo.sobrepoe(Intervalo(ler_instante(reserva.inicio), ler_instante(reserva.fim)))
    ]


def buscar_alternativas(
    pedida: Sala, intervalo: Intervalo, salas: Iterable[Sala], reservas: list[Reserva]
) -> list[Sala]:
    livres = [
        sala
        for sala in salas
        if sala.id != pedida.id
        and sala.capacidade >= pedida.capacidade
        and not buscar_conflitos(sala.id, intervalo, reservas)
    ]
    return sorted(livres, key=lambda sala: (sala.capacidade, sala.id))[:MAXIMO_DE_ALTERNATIVAS]
