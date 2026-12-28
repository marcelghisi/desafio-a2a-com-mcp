---
libs:
  "mcp":
    version: "2.4.1"
    context7_id: "/modelcontextprotocol/python-sdk"
    fetched_at: "2026-12-27T02:07:29+0100"
  "starlette":
    version: "1.11.2"
    context7_id: "/kludex/starlette"
    fetched_at: "2026-12-27T02:07:29+0100"
  "uvicorn":
    version: "0.58.0"
    context7_id: "/kludex/uvicorn"
    fetched_at: "2026-12-27T02:07:29+0100"
  "pytest":
    version: "9.2.0"
    context7_id: "/pytest-dev/pytest"
    fetched_at: "2026-12-27T02:07:29+0100"
sources_mtime:
  docs/decisions/technical-decisions-a-ponte.md: "2026-12-27T02:06:45+0100"
---

# Library References

Trechos resumidos da documentação do Context7 para o que esta fase usa. **Testado** indica comportamento executado localmente com a versão fixada. Versões exatas, a travar no `pyproject.toml`.

### mcp

Versão 2.4.1. Exige Python 3.11 ou mais novo.

**Servidor, retorno manual do MRTR**

```python
from mcp.server.mcpserver import Context, MCPServer, RequestStateSecurity
from mcp.types import ElicitRequest, ElicitRequestFormParams, ElicitResult, InputRequiredResult

mcp = MCPServer("central-de-salas", request_state_security=RequestStateSecurity(keys=[key], ttl=900))

@mcp.tool()
def reservar_sala(sala: str, inicio: str, fim: str, responsavel: str, ctx: Context) -> Reserva | InputRequiredResult:
    ...
    return InputRequiredResult(
        input_requests={"escolha": ElicitRequest(params=ElicitRequestFormParams(
            message="...", requested_schema={"type": "object", "properties": {"sala": {"type": "string", "enum": alternativas}}, "required": ["sala"]}))},
        request_state=estado,
    )
```

- No retry, `ctx.input_responses` traz as respostas pela mesma chave, e `ctx.request_state` traz o estado já verificado e decifrado. Na primeira chamada, os dois são `None`.
- `@mcp.tool()` aceita `Modelo | InputRequiredResult` e gera o `outputSchema` a partir do modelo (**testado**). Um trecho da documentação do SDK diz que esse registro é recusado, mas na 2.4.1 ele funciona.
- O retorno manual não checa a capability. A tool precisa responder `MCPError(code=-32021, data={"requiredCapabilities": {"elicitation": {"form": {}}}})` quando falta elicitation em form mode (**testado**, HTTP 400).
- `RequestStateSecurity(keys=[...])` aceita uma ou mais chaves de pelo menos 32 bytes. Sem chave explícita, o SDK usa uma chave por processo e o retry após restart falha com `-32602` (**testado**).
- O nome do servidor faz parte da proteção: mudar o nome invalida os estados emitidos.
- App ASGI: `mcp.streamable_http_app(json_response=True, stateless_http=True)`.

**Cliente, ciclo cru**

```python
from mcp import Client

result = await client.session.call_tool(
    "reservar_sala", args, meta=meta, allow_input_required=True,
    input_responses=respostas, request_state=estado)
```

- `allow_input_required=True` devolve `CallToolResult | InputRequiredResult`. Sem isso, o cliente tenta responder sozinho pelo callback.
- No retry, enviar o mesmo nome de tool e os mesmos `arguments`, com as respostas nas mesmas chaves de `input_requests`.
- `meta` vira o `_meta` do corpo, onde entra o `traceparent`. O SDK preenche as chaves `io.modelcontextprotocol/*`.
- Declarar a capability com `elicitation_capabilities=ElicitationCapability(form=FormElicitationCapability())`, junto de um `elicitation_callback` que nunca deve disparar (**testado**).
- Manter um único `Client` vivo no processo do agente: um cliente novo por mensagem reinicia a contagem, e o retry sai com o mesmo id do request inicial (**testado**).

### starlette

Versão 1.11.2.

- Rotas: `Starlette(routes=[Route("/a2a", rpc, methods=["POST"]), Route("/.well-known/agent-card.json", card)], lifespan=lifespan)`.
- `await request.json()` lê o corpo. JSON malformado precisa virar o erro JSON-RPC `-32700`, no nosso código.
- `request.headers` não diferencia maiúsculas, então `request.headers.get("traceparent")` basta.
- O `lifespan` pode entregar um dicionário com `yield {"mcp": client}`, lido em `request.state.mcp`. Cada request recebe uma cópia rasa. É o lugar do `Client` MCP único.

### uvicorn

Versão 0.58.0.

- `uvicorn.run(app, host="127.0.0.1", port=7301, log_level="warning")` recebe a instância do app quando não há `workers` nem `reload`. Colocar sob `if __name__ == "__main__":`.
- Um processo com um worker só: as reservas e as Tasks ficam em memória.
- Na configuração padrão, o log de erros vai para o stderr e o de acesso para o stdout. O registro de método, id e `traceparent` precisa ser escrito no stderr pelo nosso código.

### pytest

Versão 9.2.0.

- Fixture com `yield`: o que vem depois do `yield` é a limpeza, na ordem inversa da criação. Usar para subir e encerrar os dois processos reais.
- `scope="module"` reaproveita os processos entre testes. Para restart e estado inicial limpo, usar o escopo padrão de função.
- `tmp_path` dá uma pasta única por teste, útil para guardar o stderr do servidor.
- `@pytest.mark.parametrize` cobre as bordas da política em uma tabela só.
