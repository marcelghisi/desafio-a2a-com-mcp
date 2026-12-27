# agente

Agente A2A v1.0 que consome o servidor MCP como host. Python 3.12 com `uv`. Decide por regra, sem LLM.

## Comandos (a partir da raiz do repositório)

- Instalar: `uv sync --locked --directory agente`
- Subir: `uv run --directory agente python -m agente_de_salas`
- Testar tudo: `uv run --directory agente pytest`
- Testar um arquivo: `uv run --directory agente pytest tests/<arquivo>.py`

Os comandos rodam direto na máquina, sem contêiner. Os testes de ponta a ponta sobem também o servidor MCP, então instale antes as dependências de `servidor-mcp`.

## Variáveis de ambiente

- `AGENTE_PORT`: padrão `7300`.
- `MCP_URL`: padrão `http://127.0.0.1:7301/mcp`.

## Regras

- O agente fala com o servidor só por HTTP: nunca importa `central_de_salas` nem lê `dados/`.
- Nenhuma dependência de SDK de provedor de LLM.
- O `requestState` é opaco: não é aberto, registrado nem devolvido ao cliente A2A.
- `docs/ENUNCIADO.md` é a única fonte de requisitos, e `exemplos/wire/` é a forma das mensagens.
- `dados/`, `validador/` e `exemplos/` não mudam.
- Comentários de código começam com `why:`, `hazard:` ou `invariant:`.
