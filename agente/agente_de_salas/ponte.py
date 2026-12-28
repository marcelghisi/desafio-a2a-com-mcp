"""A ponte: a pausa do MCP vira a pausa da Task, e a escolha do cliente A2A vira o retry do MCP."""

import logging
from collections.abc import Awaitable

from agente_de_salas.host_mcp import FALHA_GENERICA, Concluida, Erro, HostMCP, Pausada, Recusada, Resultado
from agente_de_salas.pedido import FORMATO_DO_PEDIDO, RECUSAR, ler_escolha, ler_pedido
from agente_de_salas.tarefas import RegistroDeTask
from agente_de_salas.traceparent import derivar

CAMPOS_DA_RESERVA = ("reserva", "sala", "inicio", "fim", "responsavel")

logger = logging.getLogger(__name__)


class Ponte:
    """Traduz entre os dois protocolos. Quem chama precisa segurar a trava da Task."""

    def __init__(self, host: HostMCP) -> None:
        self._host = host

    async def abrir(self, tarefa: RegistroDeTask, texto: str) -> None:
        tarefa.trabalhar()
        argumentos = ler_pedido(texto)
        if argumentos is None:
            tarefa.falhar(f"Pedido fora do formato: use {FORMATO_DO_PEDIDO}")
            return
        await self._executar(tarefa, self._reservar(tarefa, argumentos))

    async def continuar(self, tarefa: RegistroDeTask, pausa: Pausada, texto: str, traceparent: str | None) -> None:
        escolha = ler_escolha(texto)
        # why: sem um traceparent válido na continuação, vale o da abertura, para a Task manter o mesmo trace.
        trace = derivar(traceparent) or tarefa.traceparent
        if escolha == RECUSAR:
            retry = self._host.recusar(pausa, trace)
        elif escolha in pausa.alternativas:
            retry = self._host.escolher(pausa, escolha, trace)
        else:
            tarefa.pausar(pausa, _listar(pausa))
            return
        tarefa.trabalhar()
        await self._executar(tarefa, retry)

    async def _reservar(self, tarefa: RegistroDeTask, argumentos: dict[str, str]) -> Resultado:
        abertura = await self._host.abrir(argumentos, tarefa.traceparent)
        tarefa.politica = abertura.politica
        return abertura.resultado

    async def _executar(self, tarefa: RegistroDeTask, chamada: Awaitable[Resultado]) -> None:
        try:
            resultado = await chamada
        except Exception:
            # why: sem isto, uma falha inesperada deixaria a Task presa em WORKING.
            logger.exception("falha inesperada ao processar a Task %s", tarefa.id)
            resultado = Erro(FALHA_GENERICA)
        _aplicar(tarefa, resultado)


def _aplicar(tarefa: RegistroDeTask, resultado: Resultado) -> None:
    match resultado:
        case Pausada():
            # invariant: o requestState fica só em tarefa.pausa. O cliente recebe apenas a lista.
            tarefa.pausar(resultado, _listar(resultado))
        case Concluida(reserva):
            conteudo = {campo: reserva.get(campo) for campo in CAMPOS_DA_RESERVA}
            conteudo["politica"] = tarefa.politica
            tarefa.concluir(f"Reserva {conteudo['reserva']} confirmada na {conteudo['sala']}.", conteudo)
        case Recusada():
            tarefa.cancelar("Reserva recusada.")
        case Erro(mensagem):
            tarefa.falhar(mensagem)


def _listar(pausa: Pausada) -> str:
    return f"alternativas: {', '.join(pausa.alternativas)}"
