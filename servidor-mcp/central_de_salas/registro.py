"""Log de cada request recebido, em uma linha JSON no stderr."""

import json
import sys
from typing import Any

from starlette.types import ASGIApp, Message, Receive, Scope, Send

LIMITE_DO_CORPO = 1024 * 1024
LIMITE_DO_CAMPO = 200


class RegistroDeRequests:
    """Camada ASGI por fora do SDK, para registrar também o que ele recusa."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        lidas: list[Message] = []
        corpo = b""
        continua = True
        # why: acima do limite o log sai sem os campos, e o SDK aplica o limite dele ao restante.
        while continua and len(corpo) <= LIMITE_DO_CORPO:
            mensagem = await receive()
            lidas.append(mensagem)
            corpo += mensagem.get("body", b"")
            continua = mensagem["type"] == "http.request" and mensagem.get("more_body", False)

        print(json.dumps(campos_do_log(corpo)), file=sys.stderr, flush=True)

        async def repetir() -> Message:
            return lidas.pop(0) if lidas else await receive()

        await self.app(scope, repetir, send)


def campos_do_log(corpo: bytes) -> dict[str, Any]:
    # invariant: só estes três campos saem do corpo, então requestState e argumentos nunca vão para o log.
    try:
        pedido = json.loads(corpo)
    except (ValueError, RecursionError):
        pedido = None
    pedido = _objeto(pedido)
    meta = _objeto(_objeto(pedido.get("params")).get("_meta"))
    campos = {"method": _simples(pedido.get("method")), "id": _simples(pedido.get("id"))}
    if "traceparent" in meta:
        campos["traceparent"] = _simples(meta["traceparent"])
    return campos


def _objeto(valor: Any) -> dict[str, Any]:
    return valor if isinstance(valor, dict) else {}


def _simples(valor: Any) -> str | int | None:
    if isinstance(valor, str):
        return valor[:LIMITE_DO_CAMPO]
    return valor if isinstance(valor, int) else None
