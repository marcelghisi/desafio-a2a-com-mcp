# servidor-mcp

Servidor MCP `central-de-salas` (Streamable HTTP, sem sessão). É o dono das regras de sala. Python 3.12 com `uv`.

## Comandos (a partir da raiz do repositório)

- Instalar: `uv sync --locked --directory servidor-mcp`
- Subir: `uv run --directory servidor-mcp python -m central_de_salas`
- Testar tudo: `uv run --directory servidor-mcp pytest`
- Testar um arquivo: `uv run --directory servidor-mcp pytest tests/<arquivo>.py`

Os comandos rodam direto na máquina, sem contêiner. Os testes sobem processos reais em portas livres.

## Variáveis de ambiente

- `REQUEST_STATE_SECRET`: obrigatória para subir, com no mínimo 32 bytes. Gere com `openssl rand -hex 32`. O valor nunca vai para código, log, README ou commit. Os testes geram a própria chave.
- `MCP_PORT`: padrão `7301`.

## Regras

- `docs/ENUNCIADO.md` é a única fonte de requisitos, e `exemplos/wire/` é a forma das mensagens.
- `dados/`, `validador/` e `exemplos/` não mudam.
- O log vai para o stderr e nunca registra o `requestState`.
- Comentários de código começam com `why:`, `hazard:` ou `invariant:`.
