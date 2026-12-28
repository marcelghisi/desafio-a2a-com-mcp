"""Sobe o servidor MCP em Streamable HTTP, sem sessão."""

import os
import sys

import uvicorn

from central_de_salas.dados import carregar_dados
from central_de_salas.registro import RegistroDeRequests
from central_de_salas.servidor import TTL_DO_ESTADO, criar_servidor

HOST = "127.0.0.1"
TAMANHO_MINIMO_DO_SEGREDO = 32


def main(ttl_do_estado: float = TTL_DO_ESTADO) -> None:
    segredo = ler_segredo()
    porta = int(os.environ.get("MCP_PORT", "7301"))
    servidor = criar_servidor(carregar_dados(), segredo, ttl_do_estado)
    app = servidor.streamable_http_app(json_response=True, stateless_http=True, host=HOST)
    uvicorn.run(RegistroDeRequests(app), host=HOST, port=porta, log_level="warning")


def ler_segredo() -> str:
    segredo = os.environ.get("REQUEST_STATE_SECRET", "")
    if len(segredo.encode()) < TAMANHO_MINIMO_DO_SEGREDO:
        # hazard: a mensagem vai para o log, então não pode trazer o valor recebido.
        sys.exit(
            "REQUEST_STATE_SECRET ausente ou com menos de 32 bytes. Gere uma chave e exporte antes de subir:\n"
            '  export REQUEST_STATE_SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")'
        )
    return segredo


if __name__ == "__main__":
    main()
