"""Endpoint A2A v1.0 no binding JSON-RPC, com SendMessage e GetTask."""

import json
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from agente_de_salas.card import criar_card
from agente_de_salas.host_mcp import FALHA_GENERICA, Concluida, Erro, HostMCP, Resultado, conectar
from agente_de_salas.pedido import FORMATO_DO_PEDIDO, ler_pedido
from agente_de_salas.tarefas import RegistroDeTask, Tarefas

VERSAO_A2A = "1.0"
CAMPOS_DA_RESERVA = ("reserva", "sala", "inicio", "fim", "responsavel")

JSON_INVALIDO = -32700
REQUEST_INVALIDO = -32600
METODO_INEXISTENTE = -32601
PARAMS_INVALIDOS = -32602
ERRO_INTERNO = -32603
TASK_INEXISTENTE = -32001
OPERACAO_NAO_SUPORTADA = -32004
VERSAO_NAO_SUPORTADA = -32009

logger = logging.getLogger(__name__)


class ErroA2A(Exception):
    def __init__(self, codigo: int, mensagem: str) -> None:
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem


@dataclass(frozen=True)
class MensagemRecebida:
    original: dict[str, Any]
    texto: str
    task_id: str | None
    context_id: str | None


class ServicoA2A:
    def __init__(self, host: HostMCP) -> None:
        self._host = host
        self._tarefas = Tarefas()

    async def atender(self, metodo: str, params: dict[str, Any], traceparent: str | None) -> dict[str, Any]:
        if metodo == "SendMessage":
            tarefa = await self._enviar_mensagem(_ler_mensagem(params), traceparent)
        elif metodo == "GetTask":
            tarefa = self._buscar(_texto_obrigatorio(params, "id"))
        else:
            raise ErroA2A(METODO_INEXISTENTE, "Method not found")
        return {"task": tarefa.publica()}

    def _buscar(self, id: str) -> RegistroDeTask:
        tarefa = self._tarefas.buscar(id)
        if tarefa is None:
            raise ErroA2A(TASK_INEXISTENTE, "Task not found")
        return tarefa

    async def _enviar_mensagem(self, mensagem: MensagemRecebida, traceparent: str | None) -> RegistroDeTask:
        if mensagem.task_id is None:
            if mensagem.context_id is not None:
                # why: cada Task tem contexto próprio, e a spec manda recusar o contextId que não será usado.
                raise ErroA2A(PARAMS_INVALIDOS, "contextId sem taskId nao e aceito: cada Task abre o seu contexto")
            tarefa = self._tarefas.abrir(mensagem.original, traceparent)
            await self._processar_abertura(tarefa, mensagem.texto)
            return tarefa

        tarefa = self._buscar(mensagem.task_id)
        if mensagem.context_id not in (None, tarefa.context_id):
            raise ErroA2A(PARAMS_INVALIDOS, "contextId nao corresponde a Task")
        raise ErroA2A(OPERACAO_NAO_SUPORTADA, "A Task nao aceita novas mensagens")

    async def _processar_abertura(self, tarefa: RegistroDeTask, texto: str) -> None:
        tarefa.trabalhar()
        argumentos = ler_pedido(texto)
        if argumentos is None:
            tarefa.falhar(f"Pedido fora do formato: use {FORMATO_DO_PEDIDO}")
            return
        try:
            abertura = await self._host.abrir(argumentos, tarefa.traceparent)
        except Exception:
            # why: sem isto, uma falha inesperada deixaria a Task presa em WORKING.
            logger.exception("falha inesperada ao processar a Task %s", tarefa.id)
            tarefa.falhar(FALHA_GENERICA)
            return
        tarefa.politica = abertura.politica
        _aplicar(tarefa, abertura.resultado)


def _aplicar(tarefa: RegistroDeTask, resultado: Resultado) -> None:
    match resultado:
        case Concluida(reserva):
            conteudo = {campo: reserva.get(campo) for campo in CAMPOS_DA_RESERVA}
            conteudo["politica"] = tarefa.politica
            tarefa.concluir(f"Reserva {reserva['reserva']} confirmada na {reserva['sala']}.", conteudo)
        case Erro(mensagem):
            tarefa.falhar(mensagem)
        case _:
            tarefa.falhar("Conflito ainda sem suporte a pausa")


def criar_app(url_do_mcp: str, url_do_endpoint: str) -> Starlette:
    @asynccontextmanager
    async def ciclo_de_vida(_: Starlette) -> AsyncIterator[dict[str, Any]]:
        async with conectar(url_do_mcp) as host:
            yield {"servico": ServicoA2A(host)}

    async def card(_: Request) -> JSONResponse:
        return JSONResponse(criar_card(url_do_endpoint))

    return Starlette(
        routes=[
            Route("/.well-known/agent-card.json", card, methods=["GET"]),
            Route("/a2a", _rpc, methods=["POST"]),
        ],
        lifespan=ciclo_de_vida,
    )


async def _rpc(request: Request) -> Response:
    id = None
    try:
        pedido = _ler_json(await request.body())
        id = _ler_id(pedido)
        metodo, params = _ler_chamada(pedido)
        _conferir_versao(request)
        servico: ServicoA2A = request.state.servico
        resultado = await servico.atender(metodo, params, request.headers.get("traceparent"))
        return _responder(id, result=resultado)
    except ErroA2A as erro:
        return _responder(id, error={"code": erro.codigo, "message": erro.mensagem})
    except Exception:
        logger.exception("falha inesperada no endpoint A2A")
        return _responder(id, error={"code": ERRO_INTERNO, "message": "Internal error"})


def _responder(id: str | int | None, **conteudo: Any) -> Response:
    # why: json.dumps escapa caracteres que o JSONResponse não consegue codificar, como surrogates soltos.
    return Response(json.dumps({"jsonrpc": "2.0", "id": id, **conteudo}), media_type="application/json")


def _ler_json(corpo: bytes) -> Any:
    try:
        return json.loads(corpo)
    except (ValueError, RecursionError):
        raise ErroA2A(JSON_INVALIDO, "Invalid JSON payload") from None


def _ler_id(pedido: Any) -> str | int:
    id = pedido.get("id") if isinstance(pedido, dict) else None
    if isinstance(id, bool) or not isinstance(id, str | int):
        raise ErroA2A(REQUEST_INVALIDO, "Request payload validation error")
    return id


def _ler_chamada(pedido: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    metodo, params = pedido.get("method"), pedido.get("params", {})
    if pedido.get("jsonrpc") != "2.0" or not isinstance(metodo, str):
        raise ErroA2A(REQUEST_INVALIDO, "Request payload validation error")
    if not isinstance(params, dict):
        raise ErroA2A(PARAMS_INVALIDOS, "params precisa ser um objeto")
    return metodo, params


def _conferir_versao(request: Request) -> None:
    # why: a spec manda ler versão ausente como 0.3, mas o validador e os exemplos do desafio não a enviam.
    versao = request.headers.get("A2A-Version") or request.query_params.get("A2A-Version") or VERSAO_A2A
    if versao != VERSAO_A2A:
        raise ErroA2A(VERSAO_NAO_SUPORTADA, f"Versao da A2A nao suportada. Use {VERSAO_A2A}")


def _ler_mensagem(params: dict[str, Any]) -> MensagemRecebida:
    mensagem = params.get("message")
    if not isinstance(mensagem, dict):
        raise ErroA2A(PARAMS_INVALIDOS, "message e obrigatorio")
    _texto_obrigatorio(mensagem, "messageId")
    if mensagem.get("role") != "ROLE_USER":
        raise ErroA2A(PARAMS_INVALIDOS, "role precisa ser ROLE_USER")
    partes = mensagem.get("parts")
    if not isinstance(partes, list) or not all(isinstance(parte, dict) for parte in partes):
        raise ErroA2A(PARAMS_INVALIDOS, "parts precisa ser uma lista de objetos")
    textos = [parte["text"] for parte in partes if isinstance(parte.get("text"), str)]
    if not any(textos):
        raise ErroA2A(PARAMS_INVALIDOS, "message precisa ter ao menos uma parte com text")
    return MensagemRecebida(
        original=mensagem,
        texto="\n".join(textos),
        task_id=_texto_opcional(mensagem, "taskId"),
        context_id=_texto_opcional(mensagem, "contextId"),
    )


def _texto_obrigatorio(objeto: dict[str, Any], campo: str) -> str:
    valor = _texto_opcional(objeto, campo)
    if valor is None:
        raise ErroA2A(PARAMS_INVALIDOS, f"{campo} e obrigatorio")
    return valor


def _texto_opcional(objeto: dict[str, Any], campo: str) -> str | None:
    valor = objeto.get(campo)
    if valor is not None and not isinstance(valor, str):
        raise ErroA2A(PARAMS_INVALIDOS, f"{campo} precisa ser texto")
    # why: na serialização ProtoJSON, string vazia equivale a campo ausente.
    return valor or None
