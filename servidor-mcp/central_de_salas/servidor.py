"""Tools e resources do servidor MCP central-de-salas."""

from typing import Annotated

from mcp import MCPError
from mcp.server import MCPServer
from mcp.server.mcpserver import Context, RequestStateSecurity
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import (
    MISSING_REQUIRED_CLIENT_CAPABILITY,
    ClientCapabilities,
    ElicitationCapability,
    ElicitRequest,
    ElicitRequestFormParams,
    FormElicitationCapability,
    InputRequiredResult,
)
from pydantic import AfterValidator, BaseModel

from central_de_salas.dados import Dados, Sala
from central_de_salas.regras import (
    ErroDeRegra,
    Intervalo,
    buscar_alternativas,
    buscar_conflitos,
    ler_instante,
    validar_pedido,
)
from central_de_salas.reservas import Reservas

CHAVE_DA_ESCOLHA = "escolha_de_sala"
TTL_DO_ESTADO = 15 * 60
COM_FORMULARIO = ClientCapabilities(elicitation=ElicitationCapability(form=FormElicitationCapability()))


def _exigir_iso_com_offset(texto: str) -> str:
    ler_instante(texto)
    return texto


# why: o valor segue como string porque a resposta devolve a data como foi recebida.
DataHora = Annotated[str, AfterValidator(_exigir_iso_com_offset)]


class ListaDeSalas(BaseModel):
    salas: list[Sala]


class ConflitoOut(BaseModel):
    id: str
    inicio: str
    fim: str
    responsavel: str


class Disponibilidade(BaseModel):
    sala: str
    livre: bool
    conflitos: list[ConflitoOut]


class ReservaOut(BaseModel):
    reserva: str | None = None
    reservado: bool = True
    sala: str | None = None
    inicio: str | None = None
    fim: str | None = None
    responsavel: str | None = None
    politica: str | None = None
    motivo: str | None = None


class PedidoSelado(BaseModel):
    """Conteúdo do requestState: tudo o que o retry precisa, porque o servidor não guarda a pausa."""

    sala: str
    inicio: str
    fim: str
    responsavel: str
    alternativas: list[str]


def criar_servidor(dados: Dados, segredo: str, ttl_do_estado: float = TTL_DO_ESTADO) -> MCPServer:
    servidor = MCPServer(
        "central-de-salas",
        version="1.0.0",
        request_state_security=RequestStateSecurity(keys=[segredo], ttl=ttl_do_estado),
    )
    reservas = Reservas(dados.reservas)

    def validar(sala: str, inicio: str, fim: str) -> tuple[Sala, Intervalo]:
        try:
            return validar_pedido(sala, inicio, fim, dados.salas)
        except ErroDeRegra as erro:
            raise ToolError(str(erro)) from erro

    @servidor.tool(description="Lista todas as salas com capacidade e recursos.")
    def listar_salas() -> ListaDeSalas:
        return ListaDeSalas(salas=dados.salas)

    @servidor.tool(description="Diz se uma sala esta livre no intervalo, e quais reservas conflitam.")
    def consultar_disponibilidade(sala: str, inicio: DataHora, fim: DataHora) -> Disponibilidade:
        pedida, intervalo = validar(sala, inicio, fim)
        conflitos = buscar_conflitos(pedida.id, intervalo, reservas.todas())
        return Disponibilidade(
            sala=pedida.id,
            livre=not conflitos,
            conflitos=[ConflitoOut(**item.model_dump(exclude={"sala"})) for item in conflitos],
        )

    # invariant: async e sem await entre a checagem de conflito e a gravação. O SDK roda tools síncronas
    # em threads, e dois pedidos simultâneos poderiam reservar a mesma sala.
    @servidor.tool(
        description="Reserva uma sala. Se o intervalo estiver ocupado, pergunta qual alternativa usar."
    )
    async def reservar_sala(
        sala: str, inicio: DataHora, fim: DataHora, responsavel: str, ctx: Context
    ) -> ReservaOut | InputRequiredResult:
        pedida, intervalo = validar(sala, inicio, fim)
        if buscar_conflitos(pedida.id, intervalo, reservas.todas()):
            alternativas = buscar_alternativas(pedida, intervalo, dados.salas, reservas.todas())
            if not alternativas:
                raise ToolError("Sem alternativas disponiveis no intervalo")
            _exigir_formulario(ctx)
            return _pedir_escolha(
                PedidoSelado(
                    sala=sala,
                    inicio=inicio,
                    fim=fim,
                    responsavel=responsavel,
                    alternativas=[alternativa.id for alternativa in alternativas],
                )
            )
        criada = reservas.criar(pedida.id, inicio, fim, responsavel)
        return ReservaOut(
            reserva=criada.id,
            sala=criada.sala,
            inicio=criada.inicio,
            fim=criada.fim,
            responsavel=criada.responsavel,
            politica=dados.versao_da_politica,
        )

    @servidor.resource(
        "politica://uso",
        name="politica-de-uso",
        description="Politica de uso das salas.",
        mime_type="text/markdown",
    )
    def politica_de_uso() -> str:
        return dados.politica

    return servidor


def _exigir_formulario(ctx: Context) -> None:
    # why: no retorno manual do InputRequiredResult o SDK não faz esta checagem.
    if not ctx.session.check_client_capability(COM_FORMULARIO):
        raise MCPError(
            code=MISSING_REQUIRED_CLIENT_CAPABILITY,
            message="O cliente nao declarou a capability de elicitation em form mode",
            data={"requiredCapabilities": {"elicitation": {"form": {}}}},
        )


def _pedir_escolha(pedido: PedidoSelado) -> InputRequiredResult:
    formulario = ElicitRequestFormParams(
        message="A sala pedida esta ocupada nesse intervalo. Escolha uma alternativa.",
        requested_schema={
            "type": "object",
            "properties": {
                "sala": {
                    "type": "string",
                    "title": "Sala",
                    "description": "Sala alternativa escolhida",
                    "enum": pedido.alternativas,
                }
            },
            "required": ["sala"],
        },
    )
    return InputRequiredResult(
        input_requests={CHAVE_DA_ESCOLHA: ElicitRequest(params=formulario)},
        # why: o SDK cifra e assina este texto antes de enviar, com a chave de REQUEST_STATE_SECRET.
        request_state=pedido.model_dump_json(),
    )
