"""Leitura dos dados iniciais, feita uma vez ao subir."""

import json
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel

PASTA_DE_DADOS = Path(__file__).resolve().parents[2] / "dados"


class Sala(BaseModel):
    id: str
    nome: str
    capacidade: int
    recursos: list[str]


class Reserva(BaseModel):
    id: str
    sala: str
    inicio: str
    fim: str
    responsavel: str


@dataclass
class Dados:
    salas: list[Sala]
    reservas: list[Reserva]
    politica: str

    @property
    def versao_da_politica(self) -> str:
        return self.politica.splitlines()[0].removeprefix("versao:").strip()


def carregar_dados(pasta: Path = PASTA_DE_DADOS) -> Dados:
    return Dados(
        salas=[Sala.model_validate(item) for item in _ler_json(pasta / "salas.json")],
        reservas=[Reserva.model_validate(item) for item in _ler_json(pasta / "reservas.json")],
        # why: read_text normalizaria as quebras de linha, e o resource precisa ser idêntico ao arquivo.
        politica=(pasta / "politica-de-uso.md").read_bytes().decode("utf-8"),
    )


def _ler_json(caminho: Path) -> list[dict]:
    return json.loads(caminho.read_text(encoding="utf-8"))
