"""Sobe o agente A2A."""

import logging
import os

import uvicorn

from agente_de_salas.a2a import criar_app

HOST = "127.0.0.1"


def main() -> None:
    logging.basicConfig(level=logging.WARNING)
    porta = int(os.environ.get("AGENTE_PORT", "7300"))
    url_do_mcp = os.environ.get("MCP_URL", "http://127.0.0.1:7301/mcp")
    uvicorn.run(criar_app(url_do_mcp, f"http://{HOST}:{porta}/a2a"), host=HOST, port=porta, log_level="warning")


if __name__ == "__main__":
    main()
