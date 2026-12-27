"""Sobe o servidor MCP em Streamable HTTP, sem sessão."""

import os

import uvicorn

from central_de_salas.dados import carregar_dados
from central_de_salas.registro import RegistroDeRequests
from central_de_salas.servidor import criar_servidor

HOST = "127.0.0.1"


def main() -> None:
    porta = int(os.environ.get("MCP_PORT", "7301"))
    app = criar_servidor(carregar_dados()).streamable_http_app(json_response=True, stateless_http=True, host=HOST)
    uvicorn.run(RegistroDeRequests(app), host=HOST, port=porta, log_level="warning")


if __name__ == "__main__":
    main()
