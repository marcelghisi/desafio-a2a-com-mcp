# A Ponte: agente A2A com MCP por dentro

Dois processos para a Central de Salas da Hill Valley Tech:

- **`servidor-mcp/`**: servidor MCP (spec `2026-07-28`, Streamable HTTP sem sessão) com as tools `listar_salas`, `consultar_disponibilidade` e `reservar_sala`, e o resource `politica://uso`. As regras de sala ficam todas aqui.
- **`agente/`**: servidor A2A v1.0 para o cliente e host MCP para o servidor acima. Só traduz protocolo, sem LLM.

Quando a sala pedida está ocupada, a pausa do MCP (`input_required`) vira a pausa da Task (`TASK_STATE_INPUT_REQUIRED`), e a escolha do cliente retoma as duas.

O enunciado original está em [`docs/ENUNCIADO.md`](docs/ENUNCIADO.md).

## Como rodar

**Pré-requisitos:** [uv](https://docs.astral.sh/uv/getting-started/installation/) e Python 3.10 ou superior para o validador. Os dois projetos usam Python 3.12, que o `uv` baixa se não estiver instalado.

Execute todos os comandos na raiz do repositório.

**1. Clonar e instalar**

```bash
git clone <url-do-fork> a-ponte
cd a-ponte
uv sync --locked --directory servidor-mcp
uv sync --locked --directory agente
```

**2. Terminal 1: servidor MCP**, em `http://127.0.0.1:7301/mcp`

```bash
export REQUEST_STATE_SECRET=$(python3 -c "import secrets; print(secrets.token_hex(32))")
uv run --directory servidor-mcp python -m central_de_salas
```

O servidor não sobe sem essa chave, nem com uma menor que 32 bytes. Para reiniciá-lo no meio de uma pausa, use o mesmo terminal e repita só o segundo comando: uma chave nova invalida os `requestState` já emitidos.

O stderr mostra uma linha JSON por request, com `method`, `id` e `traceparent`.

**3. Terminal 2: agente**, em `http://127.0.0.1:7300/a2a`

```bash
uv run --directory agente python -m agente_de_salas
```

**4. Terminal 3: validador**

```bash
python3 validador/validar.py --agente http://localhost:7300 --mcp http://localhost:7301
```

Reinicie os dois processos antes de cada execução do validador. As reservas ficam em memória, e as criadas por uma execução mudam o resultado da seguinte.

**Testes automatizados** (sobem os próprios processos, em portas livres):

```bash
uv run --directory servidor-mcp pytest
uv run --directory agente pytest
```

**Variáveis de ambiente**

| Variável | Processo | Padrão |
|---|---|---|
| `REQUEST_STATE_SECRET` | servidor MCP | sem padrão, obrigatória |
| `MCP_PORT` | servidor MCP | `7301` |
| `AGENTE_PORT` | agente | `7300` |
| `MCP_URL` | agente | `http://127.0.0.1:7301/mcp` |

## Onde a ponte acontece

O `input_required` vira `TASK_STATE_INPUT_REQUIRED` na função `_aplicar` de [`agente/agente_de_salas/ponte.py`](agente/agente_de_salas/ponte.py): o caso `Pausada` chama `tarefa.pausar(...)`, que guarda o `requestState` no registro interno daquela Task e devolve ao cliente só a linha `alternativas: ...`. O caminho de volta começa em `Ponte.continuar`, no mesmo arquivo, que lê o `escolha=...`. O `requestState` retorna ao servidor em `HostMCP._responder`, de [`agente/agente_de_salas/host_mcp.py`](agente/agente_de_salas/host_mcp.py), que repete o `tools/call` com id novo, os argumentos originais, o `inputResponses` com a mesma chave e o `requestState` sem alteração. Do lado do servidor, a pausa nasce em `_pedir_escolha` e o retry é tratado em `reservar_sala`, ambos em [`servidor-mcp/central_de_salas/servidor.py`](servidor-mcp/central_de_salas/servidor.py).

## Decisões técnicas

**Proteção do `requestState`.** Usa o `RequestStateSecurity` do SDK, que cifra e autentica o conteúdo com AES-256-GCM, com a chave derivada de `REQUEST_STATE_SECRET`. O estado também fica preso aos argumentos do pedido. Adulterado, expirado ou reenviado com outros argumentos, ele é recusado com `-32602`.

**Validade do `requestState`.** 15 minutos (`TTL_DO_ESTADO`), dentro da faixa de 5 a 30 minutos do enunciado.

**Conteúdo do `requestState`.** O pedido original e as alternativas oferecidas. No retry, o servidor usa só o que está selado, por isso a escolha continua válida depois de um restart, mesmo que a reserva que causou o conflito só existisse em memória. O resolver automático do SDK foi descartado porque recalcula o conflito no retry: em um protótipo com restart, ele reservou a sala original no lugar da escolhida.

**Estado das Tasks.** Em memória, no processo do agente: um registro por Task, com a pausa e uma trava próprias ([`tarefas.py`](agente/agente_de_salas/tarefas.py)). O que sai para o cliente é montado campo a campo, então o `requestState` não vaza. As Tasks se perdem se o agente reiniciar.

**SDK e versões.** `mcp` 2.4.1, oficial, com versões travadas no `pyproject.toml` e no `uv.lock`. O enunciado fala em Python 3.10 ou superior, mas essa versão do SDK exige 3.11; os projetos usam 3.12.

**Camada A2A própria.** `SendMessage`, `GetTask` e o card sobre Starlette, seguindo `exemplos/wire/`.

**Um único cliente MCP por processo.** Os ids de JSON-RPC seguem crescendo, e o retry nunca repete o id do request inicial.

### Desvio da spec do A2A

A spec manda tratar a ausência do header `A2A-Version` como versão 0.3. O validador e os exemplos falam v1.0 sem enviar esse header, então o agente trata a ausência como 1.0. Outra versão declarada é recusada com `-32009`.

### Casos que o enunciado não define

- **Pedido fora do formato:** a Task termina em `TASK_STATE_FAILED`, com o formato esperado na mensagem.
- **Sala escolhida ocupada durante a pausa:** a Task pausa de novo com as alternativas atualizadas, ou falha com `Sem alternativas disponiveis no intervalo`.
- **Servidor MCP fora do ar, ou estado expirado na escolha:** a Task termina em `TASK_STATE_FAILED`, com uma mensagem genérica. É preciso refazer o pedido.
- **Mensagem com `contextId` e sem `taskId`:** recusada com `-32602`, porque cada Task abre o próprio contexto.

### Limitações conhecidas

- **Reuso do `requestState`:** dentro dos 15 minutos, o mesmo estado pode ser enviado direto ao servidor MCP mais de uma vez, e cada escolha diferente cria uma reserva. Impedir isso exigiria guardar estado entre a pausa e o retry, o que o enunciado proíbe. Pelo agente isso não acontece, porque a Task encerrada recusa novas mensagens.
- **Prefixo nas mensagens de erro:** o SDK acrescenta `Error executing tool <nome>: ` antes do texto da tool. O agente repassa a mensagem como a recebeu.

## Saída do validador

```text
trace-id desta execucao: a06470af73b7ac9967bf73868914fb47
procure esse valor no stderr do servidor MCP para conferir a propagacao do traceparent.

PASS 01 tools/list traz as tres tools
PASS 02 toda tool tem inputSchema de objeto
PASS 03 listar_salas devolve structuredContent e o mesmo JSON em texto
PASS 04 _meta sem protocolVersion devolve -32602 e HTTP 400
PASS 05 _meta sem clientCapabilities devolve -32602 e HTTP 400
PASS 06 tool inexistente e recusada, por -32602 ou por isError
PASS 07 resources/read de politica://uso devolve a politica
PASS 08 resources/read de URI inexistente devolve -32602
PASS 09 sala inexistente devolve isError com a mensagem exata
PASS 10 fora da janela devolve isError com a mensagem exata
PASS 11 duracao acima de 2h devolve isError com a mensagem exata
PASS 12 intervalo invertido devolve isError com a mensagem exata
PASS 13 conflito devolve input_required com inputRequests e requestState
PASS 14 a elicitation e form mode e oferece as alternativas na ordem certa
PASS 15 conflito sem a capability elicitation devolve -32021 e HTTP 400
PASS 16 retry com inputResponses e requestState conclui a reserva
PASS 17 requestState adulterado e rejeitado com -32602
PASS 18 argumentos adulterados no retry nao tomam efeito
PASS 19 recusa conclui sem reservar e sem isError
PASS 20 conflito sem alternativa possivel devolve isError com a mensagem exata

PASS 21 agent card responde 200 no well-known com JSON
PASS 22 o card declara a interface JSON-RPC com url e versao 1.0
PASS 23 o card declara a skill reservar-sala
PASS 24 SendMessage com sala livre conclui a Task
PASS 25 o artifact chama reserva e traz a versao da politica
PASS 26 GetTask devolve id, contextId e estado corrente
PASS 27 SendMessage com sala ocupada pausa a Task
PASS 28 a Task pausada lista as alternativas na ordem certa
PASS 29 escolha fora do enum mantem a Task pausada
PASS 30 a continuacao conclui a Task na sala escolhida
PASS 31 SendMessage em Task terminal e recusado
PASS 32 a recusa termina a Task em CANCELED
PASS 33 duas Tasks pausadas ao mesmo tempo concluem cada uma com a sua reserva
PASS 34 nenhuma resposta A2A carrega o requestState
PASS 35 sala inexistente termina a Task em FAILED com a mensagem da tool
PASS 36 o agente e deterministico: o mesmo pedido produz a mesma pausa

resumo: 36 passaram, 0 falharam, de 36 verificacoes
```

## Extra: teste manual pelo Open WebUI

Além do validador, o agente foi usado em um chat local do [Open WebUI](https://openwebui.com/), ligado a ele por um pequeno adaptador. A interface e o adaptador serviram só para este teste: não fazem parte da entrega e não são necessários para rodar o projeto.

![Conversa no Open WebUI: tabela de salas livres e ocupadas e, abaixo, a reserva res-0007 confirmada na sala-porao, com a Task em TASK_STATE_COMPLETED](docs/evidencias/open-webui-reserva.png)

- **`livres ...`** é um comando do adaptador, que consulta `consultar_disponibilidade` direto no servidor MCP, sem passar pelo agente.
- **`reservar ...`** segue para o agente por `SendMessage`. A Task termina em `TASK_STATE_COMPLETED`, com o artifact `reserva`.
