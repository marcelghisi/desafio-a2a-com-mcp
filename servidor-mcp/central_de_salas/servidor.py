"""Tools e resources do servidor MCP central-de-salas."""

from mcp.server import MCPServer
from pydantic import BaseModel

from central_de_salas.dados import Dados, Sala


class ListaDeSalas(BaseModel):
    salas: list[Sala]


def criar_servidor(dados: Dados) -> MCPServer:
    servidor = MCPServer("central-de-salas", version="1.0.0")

    @servidor.tool(description="Lista todas as salas com capacidade e recursos.")
    def listar_salas() -> ListaDeSalas:
        return ListaDeSalas(salas=dados.salas)

    @servidor.resource(
        "politica://uso",
        name="politica-de-uso",
        description="Politica de uso das salas.",
        mime_type="text/markdown",
    )
    def politica_de_uso() -> str:
        return dados.politica

    return servidor
