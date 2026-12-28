"""Reservas em memória, iniciadas com os dados do arquivo."""

from collections.abc import Iterable

from central_de_salas.dados import Reserva

PREFIXO = "res-"


class Reservas:
    def __init__(self, iniciais: Iterable[Reserva]) -> None:
        self._itens = list(iniciais)
        self._ultimo = max((int(item.id.removeprefix(PREFIXO)) for item in self._itens), default=0)

    def todas(self) -> list[Reserva]:
        return list(self._itens)

    def criar(self, sala: str, inicio: str, fim: str, responsavel: str) -> Reserva:
        self._ultimo += 1
        reserva = Reserva(
            id=f"{PREFIXO}{self._ultimo:04d}", sala=sala, inicio=inicio, fim=fim, responsavel=responsavel
        )
        self._itens.append(reserva)
        return reserva
