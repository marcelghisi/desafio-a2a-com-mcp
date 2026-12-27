"""Tasks em memória: estados, histórico e a separação entre o que é interno e o que é público."""

import asyncio
import json
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any
from uuid import uuid4

from agente_de_salas.host_mcp import Pausada


class Estado(StrEnum):
    SUBMITTED = "TASK_STATE_SUBMITTED"
    WORKING = "TASK_STATE_WORKING"
    INPUT_REQUIRED = "TASK_STATE_INPUT_REQUIRED"
    COMPLETED = "TASK_STATE_COMPLETED"
    CANCELED = "TASK_STATE_CANCELED"
    FAILED = "TASK_STATE_FAILED"


TERMINAIS = frozenset({Estado.COMPLETED, Estado.CANCELED, Estado.FAILED})
TRANSICOES = {
    Estado.SUBMITTED: {Estado.WORKING},
    Estado.WORKING: {Estado.INPUT_REQUIRED, *TERMINAIS},
    Estado.INPUT_REQUIRED: {Estado.WORKING, Estado.INPUT_REQUIRED},
}


class TransicaoInvalida(Exception):
    pass


@dataclass
class RegistroDeTask:
    """Uma Task com seus dados internos. Para fora do agente vai só a visão pública."""

    id: str = field(default_factory=lambda: f"task-{uuid4().hex}")
    context_id: str = field(default_factory=lambda: f"ctx-{uuid4().hex}")
    estado: Estado = Estado.SUBMITTED
    mensagem: dict[str, Any] | None = None
    historico: list[dict[str, Any]] = field(default_factory=list)
    artifacts: list[dict[str, Any]] = field(default_factory=list)
    pausa: Pausada | None = None
    politica: str | None = None
    traceparent: str | None = None
    trava: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    @property
    def terminal(self) -> bool:
        return self.estado in TERMINAIS

    def receber(self, mensagem: dict[str, Any]) -> None:
        self.historico.append(mensagem)

    def trabalhar(self) -> None:
        self._transitar(Estado.WORKING)

    def pausar(self, pausa: Pausada, texto: str) -> None:
        self._transitar(Estado.INPUT_REQUIRED, texto)
        self.pausa = pausa

    def concluir(self, texto: str, reserva: dict[str, Any]) -> None:
        self._transitar(Estado.COMPLETED, texto)
        self.artifacts.append(
            {
                "artifactId": f"art-{uuid4().hex}",
                "name": "reserva",
                "parts": [{"text": json.dumps(reserva, ensure_ascii=False)}],
            }
        )

    def cancelar(self, texto: str) -> None:
        self._transitar(Estado.CANCELED, texto)

    def falhar(self, texto: str) -> None:
        self._transitar(Estado.FAILED, texto)

    def publica(self) -> dict[str, Any]:
        # invariant: montada campo a campo. Um campo interno novo não vaza por esquecimento.
        status: dict[str, Any] = {"state": self.estado.value}
        if self.mensagem is not None:
            status["message"] = self.mensagem
        return {
            "id": self.id,
            "contextId": self.context_id,
            "status": status,
            "history": list(self.historico),
            "artifacts": list(self.artifacts),
        }

    def _transitar(self, destino: Estado, texto: str | None = None) -> None:
        if destino not in TRANSICOES.get(self.estado, set()):
            raise TransicaoInvalida(f"{self.estado.value} nao vai para {destino.value}")
        self.estado = destino
        self.mensagem = None
        if texto is not None:
            self.mensagem = {
                "messageId": f"msg-{uuid4().hex}",
                "role": "ROLE_AGENT",
                "parts": [{"text": texto}],
                "taskId": self.id,
                "contextId": self.context_id,
            }
            self.historico.append(self.mensagem)
        if self.terminal:
            self.pausa = None


class Tarefas:
    def __init__(self) -> None:
        self._itens: dict[str, RegistroDeTask] = {}

    def abrir(self, mensagem: dict[str, Any], traceparent: str | None) -> RegistroDeTask:
        tarefa = RegistroDeTask(traceparent=traceparent)
        tarefa.receber(mensagem)
        self._itens[tarefa.id] = tarefa
        return tarefa

    def buscar(self, id: str) -> RegistroDeTask | None:
        return self._itens.get(id)
