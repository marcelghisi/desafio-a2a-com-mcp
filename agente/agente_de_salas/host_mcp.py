"""O lado host MCP do agente: descobre, lê a política e chama a reserva."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

from mcp import Client, MCPError
from mcp.types import (
    CallToolResult,
    ElicitationCapability,
    ElicitRequest,
    ElicitResult,
    FormElicitationCapability,
    Implementation,
    InputRequiredResult,
    TextContent,
)

from agente_de_salas.traceparent import derivar

VERSAO_DO_PROTOCOLO = "2026-07-28"
TOOL_DE_RESERVA = "reservar_sala"
URI_DA_POLITICA = "politica://uso"
FALHA_GENERICA = "Falha ao falar com o servidor MCP"
TEMPO_LIMITE = 30.0

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Concluida:
    reserva: dict[str, Any]


@dataclass(frozen=True)
class Recusada:
    pass


@dataclass(frozen=True)
class Pausada:
    chave: str
    alternativas: list[str]
    argumentos: dict[str, str]
    # hazard: opaco e fora do repr, para não vazar em log nem em mensagem de erro.
    request_state: str | None = field(repr=False)


@dataclass(frozen=True)
class Erro:
    mensagem: str


Resultado = Concluida | Recusada | Pausada | Erro


@dataclass(frozen=True)
class Abertura:
    resultado: Resultado
    politica: str | None = None


class RespostaInesperada(Exception):
    """O servidor respondeu algo que o agente não sabe traduzir."""


class HostMCP:
    def __init__(self, cliente: Client) -> None:
        self._cliente = cliente

    async def abrir(self, argumentos: dict[str, str], traceparent: str | None) -> Abertura:
        politica = None
        try:
            if TOOL_DE_RESERVA not in await self._descobrir(traceparent):
                return Abertura(Erro(f"O servidor MCP nao oferece a tool {TOOL_DE_RESERVA}"))
            politica = await self._ler_versao_da_politica(traceparent)
            return Abertura(await self._chamar(argumentos, traceparent), politica)
        except (MCPError, RuntimeError, RespostaInesperada) as erro:
            return Abertura(_falha(erro), politica)

    async def escolher(self, pausa: Pausada, alternativa: str, traceparent: str | None) -> Resultado:
        return await self._responder(pausa, ElicitResult(action="accept", content={"sala": alternativa}), traceparent)

    async def recusar(self, pausa: Pausada, traceparent: str | None) -> Resultado:
        return await self._responder(pausa, ElicitResult(action="decline"), traceparent)

    async def _responder(self, pausa: Pausada, resposta: ElicitResult, traceparent: str | None) -> Resultado:
        try:
            return await self._chamar(
                pausa.argumentos,
                traceparent,
                input_responses={pausa.chave: resposta},
                request_state=pausa.request_state,
            )
        except (MCPError, RuntimeError, RespostaInesperada) as erro:
            return _falha(erro)

    async def _descobrir(self, traceparent: str | None) -> set[str]:
        nomes: set[str] = set()
        cursor = None
        while True:
            pagina = await self._cliente.list_tools(cursor=cursor, meta=_meta(traceparent))
            nomes.update(tool.name for tool in pagina.tools)
            cursor = pagina.next_cursor
            if cursor is None:
                return nomes

    async def _ler_versao_da_politica(self, traceparent: str | None) -> str:
        lido = await self._cliente.read_resource(URI_DA_POLITICA, meta=_meta(traceparent))
        texto = next((getattr(item, "text", "") for item in lido.contents), "")
        rotulo, _, versao = texto.partition("\n")[0].partition(":")
        if rotulo.strip() != "versao" or not versao.strip():
            raise RespostaInesperada("a politica nao declara a versao na primeira linha")
        return versao.strip()

    async def _chamar(self, argumentos: dict[str, str], traceparent: str | None, **retry: Any) -> Resultado:
        # why: allow_input_required entrega a pausa crua. Sem ele, o SDK tentaria responder pelo callback.
        resposta = await self._cliente.session.call_tool(
            TOOL_DE_RESERVA, argumentos, meta=_meta(traceparent), allow_input_required=True, **retry
        )
        if isinstance(resposta, InputRequiredResult):
            return _ler_pausa(resposta, argumentos)
        return _ler_conclusao(resposta)


@asynccontextmanager
async def conectar(url: str) -> AsyncIterator[HostMCP]:
    # invariant: um só cliente por processo. Um cliente novo recomeçaria a contagem de ids,
    # e o retry sairia com o mesmo id do request inicial.
    cliente = Client(
        url,
        mode=VERSAO_DO_PROTOCOLO,
        client_info=Implementation(name="agente-central-de-salas", version="1.0.0"),
        elicitation_callback=_nunca_responder,
        elicitation_capabilities=ElicitationCapability(form=FormElicitationCapability()),
        read_timeout_seconds=TEMPO_LIMITE,
        cache=None,
        # why: por padrão, uma falha de rede encerraria o cliente, e o agente não voltaria a funcionar.
        keep_open_on_network_error=True,
    )
    async with cliente:
        yield HostMCP(cliente)


async def _nunca_responder(*_: Any) -> ElicitResult:
    raise RuntimeError("a escolha e do cliente A2A, nunca do agente")


def _meta(traceparent: str | None) -> Any:
    derivado = derivar(traceparent)
    return {"traceparent": derivado} if derivado else None


def _ler_pausa(resposta: InputRequiredResult, argumentos: dict[str, str]) -> Pausada:
    pedidos = resposta.input_requests or {}
    if len(pedidos) != 1:
        raise RespostaInesperada("a pausa nao trouxe um unico pedido")
    [(chave, pedido)] = pedidos.items()
    if not isinstance(pedido, ElicitRequest):
        raise RespostaInesperada("a pausa nao e uma elicitation")
    schema = getattr(pedido.params, "requested_schema", None) or {}
    campo = schema.get("properties", {}).get("sala", {})
    # why: com uma só alternativa, alguns servidores emitem const no lugar de enum.
    alternativas = campo.get("enum") or ([campo["const"]] if "const" in campo else [])
    if not alternativas:
        raise RespostaInesperada("a elicitation nao trouxe alternativas")
    return Pausada(chave, list(alternativas), argumentos, resposta.request_state)


def _ler_conclusao(resposta: CallToolResult) -> Resultado:
    if resposta.is_error:
        textos = [bloco.text for bloco in resposta.content if isinstance(bloco, TextContent)]
        return Erro("\n".join(textos) or FALHA_GENERICA)
    conteudo = resposta.structured_content
    if not isinstance(conteudo, dict) or "reservado" not in conteudo:
        raise RespostaInesperada("a reserva nao trouxe structuredContent")
    return Concluida(conteudo) if conteudo["reservado"] else Recusada()


def _falha(erro: Exception) -> Erro:
    logger.warning("falha no servidor MCP: %s: %r", type(erro).__name__, str(erro))
    return Erro(FALHA_GENERICA)
