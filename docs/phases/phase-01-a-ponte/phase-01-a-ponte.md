---
kind: phase
name: phase-01-a-ponte
test_specs_aware: true
sources_mtime:
  docs/phases/phase-01-a-ponte/context.md: "2026-12-27T02:07:40+0100"
  docs/phases/phase-01-a-ponte/library-refs.md: "2026-12-27T02:07:29+0100"
  docs/decisions/technical-decisions-a-ponte.md: "2026-12-27T02:06:45+0100"
  docs/project-plan.md: "2026-12-27T01:45:49+0100"
---

# Phase 01 — A Ponte

## Objective

Entregar dois processos que conversam por HTTP, um servidor MCP que detém as regras de reserva de salas e um agente A2A que o consome como host MCP, em que o `input_required` do MCP vira uma Task A2A pausada e a escolha do cliente retoma o pedido, com o validador aprovado em 36 de 36 verificações, reserva concluída após restart do servidor MCP, trace-id propagado no log e README conferido em clone limpo.

---

## Step Implementations

### SI-01.1 — Preparar os dois projetos Python

**Description:** Cria a base reproduzível dos dois processos, sem dependência de código entre eles.

**Technical actions:**

1. Criar `servidor-mcp/pyproject.toml` com `requires-python` `>=3.12,<3.13`, `mcp==2.4.1`, `starlette==1.11.2` e `uvicorn==0.58.0`, e `pytest==9.2.0` no grupo de desenvolvimento (per `a-ponte/TD-01`, `a-ponte/TD-06`)
2. Criar `agente/pyproject.toml` com `mcp==2.4.1`, `starlette==1.11.2` e `uvicorn==0.58.0`, e o mesmo `pytest` (per `a-ponte/TD-01`, `a-ponte/TD-02`)
3. Gerar e versionar `uv.lock` nos dois projetos, e criar os pacotes `servidor-mcp/central_de_salas/` e `agente/agente_de_salas/`
4. Escrever `servidor-mcp/CLAUDE.md` e `agente/CLAUDE.md` com os comandos de execução e teste, as variáveis de ambiente e a proibição de o agente importar o servidor
5. Criar `.gitignore` na raiz para ambientes virtuais, caches e arquivos `.env`

**Tests:** _(empty — Infra)_

**Dependencies:** none

**Acceptance criteria:**

- `uv sync --locked` em cada um dos dois diretórios termina com código 0 em um clone limpo
- `uv run --directory servidor-mcp python --version` e o equivalente em `agente` mostram Python 3.12
- A lista de pacotes instalados não contém SDK de provedor de LLM
- `git status` não mostra mudança em `dados/`, `validador/` ou `exemplos/`

---

### SI-01.2 — Subir o servidor MCP com listar_salas e a política

**Description:** Prova o transporte, o `_meta` obrigatório e o log antes de qualquer regra de reserva.

**Technical actions:**

1. Criar `central_de_salas/dados.py` — lê salas, reservas e política de `dados/` ao subir, a partir da raiz do repositório
2. Criar `central_de_salas/servidor.py` — função `criar_servidor` com `MCPServer`, tool `listar_salas` com modelo de saída e resource `politica://uso` em `text/markdown` (per `a-ponte/TD-01`)
3. Criar `central_de_salas/registro.py` — camada ASGI que escreve no stderr método, id e `traceparent` de todo request, inclusive os que o SDK recusa, sem registrar `requestState`
4. Criar `central_de_salas/__main__.py` — `streamable_http_app` com resposta JSON e sem sessão, em `127.0.0.1` e `MCP_PORT`, padrão `7301`
5. Criar `servidor-mcp/tests/conftest.py` — fixture que sobe o processo real em porta livre, captura o stderr e o encerra no fim (per `a-ponte/TD-06`)

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| Transporte, `_meta`, headers, tools e resource | Processo real: HTTP e JSON-RPC | `servidor-mcp/tests/test_transporte.py` |
| Log no stderr | Processo real: request aceito e recusado | `servidor-mcp/tests/test_registro.py` |

**Dependencies:** SI-01.1 — projeto e dependências

**Acceptance criteria:**

- `POST /mcp` com `tools/list` retorna `200`, e `listar_salas` tem `inputSchema` de `type` `object` e `outputSchema`
- `POST /mcp` com `tools/call` de `listar_salas` retorna as cinco salas em `structuredContent` e o mesmo JSON em bloco de texto
- `POST /mcp` sem `io.modelcontextprotocol/protocolVersion` ou sem `io.modelcontextprotocol/clientCapabilities` retorna `400` com `-32602`
- `POST /mcp` com `Mcp-Method` ou `Mcp-Name` diferente do corpo retorna `400` com `-32020`
- `resources/read` de `politica://uso` retorna o conteúdo idêntico ao de `dados/politica-de-uso.md`, e de URI inexistente retorna `-32602`
- `tools/call` de tool inexistente é recusado, com `-32602` ou `isError`
- Cada request recebido, aceito ou recusado, causa uma linha no stderr com método, id e `traceparent` quando ele vem no `_meta`

---

### SI-01.3 — Aplicar a política em consultar_disponibilidade

**Description:** Entrega as regras de sala e as mensagens exatas, em funções puras que a reserva reaproveita.

**Technical actions:**

1. Criar `central_de_salas/regras.py` — validação de sala, janela, duração e intervalo na ordem de `Validation Rules`, sobreposição e alternativas, sem dependência do SDK (per `a-ponte/TD-06`)
2. Criar `central_de_salas/reservas.py` — repositório em memória iniciado com `dados/reservas.json`, com id sequencial
3. Registrar a tool `consultar_disponibilidade` em `servidor.py`, com `sala`, `livre` e `conflitos`
4. Converter os erros de regra em erro de execução da tool, com o texto do Error Catalog

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `regras.py` | Unidade: bordas da janela, 2 horas exatas, offset diferente, reservas encostadas, ordem e limite das alternativas | `servidor-mcp/tests/test_regras.py` |
| `consultar_disponibilidade` | Processo real: resultado e mensagens | `servidor-mcp/tests/test_consultar.py` |

**Dependencies:** SI-01.2 — servidor e leitura dos dados

**Acceptance criteria:**

- `consultar_disponibilidade` de `sala-garagem` em 03/11/2026 das 14:00 às 15:00 retorna `livre` `false` e `res-0001` em `conflitos`
- Sala inexistente retorna `isError` com `Sala inexistente: <id informado>`
- Início ou fim fora de 08:00 a 20:00 no horário `-03:00` retorna `isError` com a mensagem de janela, mesmo quando o pedido usa outro offset
- Intervalo de 3 horas dentro da janela retorna `isError` com a mensagem de duração, e o de exatamente 2 horas é aceito
- `fim` menor ou igual a `inicio` retorna `isError` com a mensagem de intervalo inválido
- Um intervalo que começa quando outra reserva termina retorna `livre` `true`
- Data que não é ISO 8601 com offset retorna `isError`, sem erro interno do servidor

---

### SI-01.4 — Reservar sala em intervalo livre

**Description:** Entrega o caminho feliz da reserva, ainda sem MRTR.

**Technical actions:**

1. Registrar a tool `reservar_sala` em `servidor.py` com o modelo de saída de oito campos do API Contracts
2. Reaproveitar as validações de `regras.py` antes de gravar no repositório em memória
3. Preencher `politica` com a versão da primeira linha de `dados/politica-de-uso.md`

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `reservar_sala` | Processo real: criação, visibilidade e erros | `servidor-mcp/tests/test_reservar.py` |

**Dependencies:** SI-01.3 — regras e repositório

**Acceptance criteria:**

- `reservar_sala` em intervalo livre retorna `resultType` `complete`, `reservado` `true`, `politica` `2026-11-01` e `motivo` `null`
- A primeira reserva depois de subir o servidor recebe o id `res-0003`
- Reserva criada — aparece em `conflitos` de `consultar_disponibilidade` no mesmo processo
- Os quatro erros de sala e de política retornam as mesmas mensagens de `consultar_disponibilidade`, e nenhuma reserva é criada
- `tools/list` retorna exatamente `listar_salas`, `consultar_disponibilidade` e `reservar_sala`, todas com `inputSchema` de `type` `object` e com `outputSchema`

---

### SI-01.5 — Pausar a reserva em conflito com input_required

**Description:** Primeira metade do MRTR: o servidor termina a resposta pedindo a escolha e sela o pedido.

**Technical actions:**

1. Ler `REQUEST_STATE_SECRET` em `__main__.py` e recusar a subida se faltar ou tiver menos de 32 bytes, com instrução de como gerar (per `a-ponte/TD-04`)
2. Configurar `RequestStateSecurity(keys=[...], ttl=900)` em `criar_servidor`, com o TTL como parâmetro da função, sem variável de ambiente (per `a-ponte/TD-04`, `a-ponte/TD-06`)
3. No conflito, devolver `InputRequiredResult` com a elicitation em form mode e `sala`, `inicio`, `fim`, `responsavel` e `alternativas` no estado (per `a-ponte/TD-03`)
4. Antes de pausar, checar a elicitation em form mode nas capabilities do request e responder `-32021` com `data.requiredCapabilities` quando faltar (per `a-ponte/TD-03`)
5. Sem alternativas, devolver o erro de execução correspondente, sem elicitation

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| Pausa de `reservar_sala` | Processo real: forma da elicitation, ordem e capability | `servidor-mcp/tests/test_pausa.py` |
| Chave de integridade | Processo real: subida com chave ausente e curta | `servidor-mcp/tests/test_segredo.py` |

**Dependencies:** SI-01.4 — reserva em intervalo livre

**Acceptance criteria:**

- `reservar_sala` de `sala-garagem` em 03/11/2026 das 14:00 às 15:00 retorna `input_required`, uma entrada em `inputRequests`, `mode` `form` e `enum` `["sala-fusca", "sala-mirante"]`
- A resposta traz `requestState`, e nenhuma reserva é criada
- O mesmo pedido sem elicitation, ou só com elicitation em URL mode, retorna `400` com `-32021` e `data.requiredCapabilities` com `elicitation.form`
- Conflito em que nenhuma sala atende à regra retorna `isError` com `Sem alternativas disponiveis no intervalo`
- O processo sem `REQUEST_STATE_SECRET`, ou com menos de 32 bytes, termina com código diferente de 0 e explica como gerar a chave, sem mostrar o valor recebido

---

### SI-01.6 — Concluir a reserva no retry

**Description:** Segunda metade do MRTR: o pedido é reconstruído só pelo estado selado.

**Technical actions:**

1. No retry, ler `requestState` e `inputResponses` do contexto e reconstruir o pedido pelo estado, sem usar os argumentos reenviados (per `a-ponte/TD-03`)
2. `accept` com sala do conjunto selado e ainda livre cria a reserva nela, sem recalcular o conflito da sala original
3. `decline` e `cancel` concluem com `reservado` `false` e `motivo` `recusado`
4. Se a sala escolhida foi ocupada durante a pausa, recalcular as alternativas e pausar de novo, ou devolver `Sem alternativas disponiveis no intervalo` (per `a-ponte/TD-03`)
5. Recusar com `-32602` a escolha fora do conjunto selado e o retry sem a resposta esperada

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| Retry de `reservar_sala` | Processo real: aceite, recusa, sala ocupada e escolha inválida | `servidor-mcp/tests/test_retry.py` |
| Integridade do `requestState` | Processo real: adulteração, argumentos trocados e TTL curto só no teste | `servidor-mcp/tests/test_integridade.py` |
| Restart entre pausa e retry | Processo real: conflito de `dados/` e conflito só em memória | `servidor-mcp/tests/test_restart.py` |

**Dependencies:** SI-01.5 — pausa e estado selado

**Acceptance criteria:**

- Retry com `accept` retorna `complete` com a reserva na sala escolhida
- Retry depois de reiniciar o servidor com a mesma chave reserva a sala escolhida, inclusive quando o conflito original só existia em memória
- `requestState` com um caractere trocado retorna `-32602`
- `requestState` expirado retorna `-32602`
- Retry com outros argumentos nunca cria reserva com os valores trocados
- Retry com `decline` ou `cancel` retorna `complete`, sem `isError`, com `reservado` `false` e `motivo` `recusado`
- Retry cuja sala foi ocupada durante a pausa retorna novo `input_required` sem essa sala, ou `Sem alternativas disponiveis no intervalo`
- Retry com sala fora do `enum` retorna `-32602`, sem criar reserva

---

### SI-01.7 — Construir o agente como host MCP

**Description:** Entrega o lado cliente do MCP sozinho, sem A2A, enxergando o `input_required` cru.

**Technical actions:**

1. Criar `agente_de_salas/host_mcp.py` — um único `Client` vivo por processo, com elicitation em form mode declarada e callback que falha se for chamado (per `a-ponte/TD-01`)
2. Implementar a abertura: `tools/list`, `resources/read` de `politica://uso` com extração da versão, e `tools/call` só se a tool foi descoberta
3. Chamar com `allow_input_required=True` e devolver um resultado próprio: concluída, recusada, pausada ou erro, com o texto da tool sem alteração
4. Implementar o retry com os argumentos originais, a mesma chave de `inputRequests` e o `requestState` ecoado sem ser interpretado
5. Propagar o trace-id em `_meta.traceparent` de todos os requests, com span-id novo

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `host_mcp.py` | Processo real do servidor MCP: ordem das chamadas, ids, trace-id, pausa crua e retry | `agente/tests/test_host_mcp.py` |
| `traceparent` | Unidade: mesmo trace-id, span novo e valor malformado ignorado | `agente/tests/test_traceparent.py` |

**Dependencies:** SI-01.6 — servidor MCP completo

**Acceptance criteria:**

- O log do servidor mostra `tools/list` antes do primeiro `tools/call`
- Uma reserva que passou pela pausa causa dois `tools/call` com ids diferentes no log, mesmo com restart do servidor entre eles
- Todos os requests de um pedido aparecem no log com o trace-id recebido
- Um conflito chega ao chamador como pausa, com as alternativas na ordem do `enum`, sem resposta automática
- Servidor MCP fora do ar causa um erro tratado, sem derrubar o agente
- Todo request MCP do agente, inclusive `tools/list` e `resources/read`, declara `{"elicitation": {"form": {}}}` em `io.modelcontextprotocol/clientCapabilities`

---

### SI-01.8 — Modelar Tasks, estados e leitura do pedido

**Description:** Entrega a parte do A2A que não depende de rede, com o estado pausado separado da visão pública.

**Technical actions:**

1. Criar `agente_de_salas/tarefas.py` — `RegistroDeTask`, transições do Data Model e armazenamento em memória com trava por Task (per `a-ponte/TD-05`)
2. Montar a visão pública campo a campo, só com `id`, `contextId`, `status`, `history` e `artifacts` (per `a-ponte/TD-05`)
3. Criar `agente_de_salas/pedido.py` — separa os campos de `reservar ...` e de `escolha=...`, sem validar regra de sala

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| `tarefas.py` | Unidade: transições válidas, estados definitivos, histórico e visão pública | `agente/tests/test_tarefas.py` |
| `pedido.py` | Unidade: formato fixo, campo ausente, repetido e texto livre | `agente/tests/test_pedido.py` |

**Dependencies:** SI-01.1 — projeto do agente

**Acceptance criteria:**

- Uma Task em `TASK_STATE_COMPLETED`, `TASK_STATE_CANCELED` ou `TASK_STATE_FAILED` recusa qualquer nova transição
- A visão pública de uma Task pausada não contém o `requestState`, a chave de `inputRequests` nem os argumentos
- O histórico guarda as mensagens na ordem de chegada, incluindo a do status final
- Um pedido no formato fixo é separado em `sala`, `inicio`, `fim` e `responsavel`, e qualquer outro texto é reconhecido como fora do formato

---

### SI-01.9 — Publicar o Agent Card e atender SendMessage e GetTask

**Description:** Expõe o agente como servidor A2A no caminho sem pausa.

**Technical actions:**

1. Criar `agente_de_salas/card.py` — card na forma do exemplo 07, com a URL do endpoint conforme `AGENTE_PORT`
2. Criar `agente_de_salas/a2a.py` — endpoint JSON-RPC em Starlette com `SendMessage`, `GetTask` e os códigos do Error Catalog (per `a-ponte/TD-02`)
3. Abrir Task nova, chamar o host MCP e concluir com o artifact `reserva`, ou falhar com o texto da tool na mensagem do status e no histórico
4. Terminar em `TASK_STATE_FAILED` o pedido fora do formato, sem chamar `reservar_sala` (per `a-ponte/TD-02`)
5. Criar `agente_de_salas/__main__.py` — `lifespan` com o `Client` único, em `127.0.0.1` e `AGENTE_PORT`, padrão `7300`

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| Agent Card | Processo real: forma comparada com o exemplo 07 | `agente/tests/test_card.py` |
| `SendMessage` e `GetTask` | Processos reais: conclusão, falha e formato | `agente/tests/test_a2a.py` |
| Erros JSON-RPC do A2A | Processos reais: cada linha do Error Catalog | `agente/tests/test_a2a_erros.py` |

**Dependencies:** SI-01.7 — host MCP; SI-01.8 — Tasks e leitura do pedido

**Acceptance criteria:**

- `GET /.well-known/agent-card.json` retorna `200` com `protocolBinding` `JSONRPC`, `protocolVersion` `1.0`, a URL de `/a2a` e a skill `reservar-sala`
- `SendMessage` com sala livre retorna `result.task` em `TASK_STATE_COMPLETED`, com um artifact `reserva` de seis campos e `politica` `2026-11-01`
- `GetTask` retorna em `result.task` os mesmos `id`, `contextId`, estado, histórico e artifact
- `SendMessage` com `sala=sala-inexistente` termina em `TASK_STATE_FAILED`, com `Sala inexistente: sala-inexistente` no status e no histórico
- `SendMessage` com texto fora do formato termina em `TASK_STATE_FAILED` e não causa `tools/call` no log do servidor MCP
- `SendMessage` para Task terminal retorna `-32004`, e para `taskId` desconhecido retorna `-32001`
- Chamada sem `A2A-Version` ou com `1.0` é atendida, e com outra versão retorna `-32009`
- Servidor MCP fora do ar termina a Task em `TASK_STATE_FAILED`, sem detalhe interno na mensagem

---

### SI-01.10 — Costurar a ponte entre as duas pausas

**Description:** É o núcleo do desafio: o `input_required` vira `TASK_STATE_INPUT_REQUIRED`, e a escolha do cliente retoma o pedido.

**Technical actions:**

1. Criar `agente_de_salas/ponte.py` — converte o resultado do host MCP em transição da Task e guarda a pausa no registro interno (per `a-ponte/TD-05`)
2. Responder à pausa exatamente com `alternativas: <ids>`, na ordem do `enum`
3. Tratar a continuação sob a trava da Task: escolha válida e `escolha=recusar` fazem o retry, qualquer outro texto repete a lista sem chamar o MCP
4. Tratar uma segunda pausa do servidor pelo mesmo caminho, trocando o `requestState` guardado
5. Usar o `traceparent` da continuação, ou o da abertura quando ela vier sem o header

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| Pausa, escolha, recusa e escolha inválida | Processos reais | `agente/tests/test_ponte.py` |
| Isolamento entre Tasks e sigilo do `requestState` | Processos reais: duas pausas simultâneas e varredura das respostas | `agente/tests/test_isolamento.py` |

**Dependencies:** SI-01.9 — endpoint A2A

**Acceptance criteria:**

- `SendMessage` pedindo `sala-garagem` em 03/11/2026 das 14:00 às 15:00 retorna `TASK_STATE_INPUT_REQUIRED` com a mensagem exata `alternativas: sala-fusca, sala-mirante`
- `escolha=sala-mirante` termina em `TASK_STATE_COMPLETED`, com o artifact apontando para `sala-mirante`
- `escolha=recusar` termina em `TASK_STATE_CANCELED`, sem artifact e sem reserva criada
- Escolha fora do `enum` mantém `TASK_STATE_INPUT_REQUIRED`, repete a mesma linha e não causa `tools/call`
- Duas Tasks pausadas ao mesmo tempo terminam cada uma com a sua reserva
- Nenhuma resposta A2A contém o `requestState` emitido pelo servidor MCP
- Duas continuações simultâneas da mesma Task criam uma única reserva, e a segunda recebe `-32004`
- Sala escolhida ocupada durante a pausa mantém `TASK_STATE_INPUT_REQUIRED` com a nova lista

---

### SI-01.11 — Aprovar no validador e cobrir o fluxo do avaliador

**Description:** Prova a entrega como o avaliador a verá, inclusive no que o validador não confere.

**Technical actions:**

1. Criar `agente/tests/test_validador.py` — sobe os dois processos do zero e executa `validador/validar.py`, exigindo código de saída 0
2. Criar `agente/tests/test_fluxo_avaliador.py` — repete os passos 5 a 13 do fluxo do avaliador com os corpos de `exemplos/wire/`
3. Criar `agente/tests/test_restricoes.py` — confere que o agente não importa o servidor, que não há SDK de LLM nas dependências e que `dados/`, `validador/` e `exemplos/` não mudaram em relação ao commit inicial
4. Corrigir na origem qualquer desvio encontrado, sem ajustar o validador

**Tests:**

| Artifact | Layer | Test file |
|----------|-------|-----------|
| Validador | Processos reais recém-iniciados | `agente/tests/test_validador.py` |
| Passos 5 a 13 do avaliador | Processos reais, com restart e leitura do stderr | `agente/tests/test_fluxo_avaliador.py` |
| Restrições do enunciado | Unidade: leitura de arquivos e do git | `agente/tests/test_restricoes.py` |

**Dependencies:** SI-01.10 — ponte completa

**Acceptance criteria:**

- `python3 validador/validar.py` com os dois processos recém-iniciados mostra 36 aprovadas e termina com código 0
- O trace-id impresso pelo validador aparece no stderr do servidor MCP
- O mesmo pedido enviado duas vezes, a partir do mesmo estado, retorna a mesma mensagem
- A pausa continua concluindo na sala escolhida quando o servidor MCP reinicia antes da escolha

---

### SI-01.12 — Escrever o README e conferir em clone limpo

**Description:** Substitui o README do starter pela documentação da entrega, com comandos comprovados.

**Technical actions:**

1. Escrever `README.md` com as seções Como rodar, Onde a ponte acontece, Decisões técnicas e Saída do validador
2. Em Como rodar, incluir os pré-requisitos, a geração e a exportação de `REQUEST_STATE_SECRET` sem nenhum valor usado, e os comandos dos dois processos, dos testes e do validador
3. Em Onde a ponte acontece, apontar arquivo e função da pausa e do retorno do `requestState`
4. Em Decisões técnicas, registrar proteção, validade, local das Tasks, Python 3.12, o desvio do `A2A-Version` ausente e as escolhas nossas do plano (per `a-ponte/TD-01`, `a-ponte/TD-02`, `a-ponte/TD-04`, `a-ponte/TD-05`)
5. Seguir só o README em um clone limpo e colar a saída completa do validador

**Tests:** _(empty — documentação, conferida em clone limpo)_

**Dependencies:** SI-01.11 — validador aprovado

**Acceptance criteria:**

- Em um clone limpo, os comandos do README sobem os dois processos e o validador termina com 36 aprovadas e código 0
- O README tem as quatro seções exigidas e a saída completa da última execução do validador
- Nenhum valor de `REQUEST_STATE_SECRET` aparece no repositório nem no histórico do git
- O arquivo e a função citados em Onde a ponte acontece existem na versão entregue

---

## Technical Specifications

_Fonte:_ `docs/ENUNCIADO.md` prevalece sobre este plano, e `exemplos/wire/` é a forma de referência das mensagens. O que o enunciado não define está marcado como **escolha nossa**.

### Data Model

Tudo fica em memória. Não há banco nem gravação em disco.

#### Reserva (`servidor-mcp`)

| Field | Type | Constraints |
|-------|------|-------------|
| id | string | `res-NNNN`, sequencial a partir da maior já existente em `dados/reservas.json` |
| sala | string | id presente em `dados/salas.json` |
| inicio | string | ISO 8601, devolvido como recebido |
| fim | string | ISO 8601, devolvido como recebido |
| responsavel | string | texto recebido no pedido |

**Relations:** cada `Reserva` pertence a uma sala.
**Regras de cálculo:**
- Comparações usam o instante real. A janela de 08:00 a 20:00 é avaliada no horário de São Paulo (`-03:00`), qualquer que seja o offset recebido.
- Sobreposição: `inicio_a < fim_b` e `inicio_b < fim_a`. Reservas encostadas, uma terminando às 15:00 e outra começando às 15:00, não conflitam.
- Terminar exatamente às 20:00, começar exatamente às 08:00 e durar exatamente 2 horas são permitidos.
- Alternativas: "salas livres naquele intervalo com capacidade igual ou maior que a da sala pedida, no máximo três, ordenadas por capacidade crescente e, em empate, por `id` em ordem alfabética".

#### Estado selado no `requestState` (`servidor-mcp`)

| Field | Type | Constraints |
|-------|------|-------------|
| sala | string | sala pedida originalmente |
| inicio | string | valor original |
| fim | string | valor original |
| responsavel | string | valor original |
| alternativas | string[] | ids na ordem oferecida no `enum` |

**Proteção:** `RequestStateSecurity` do SDK, com chave de `REQUEST_STATE_SECRET` e TTL de 15 minutos (per `a-ponte/TD-04`). O servidor não guarda nada entre a pausa e o retry.

#### RegistroDeTask (`agente`, interno)

| Field | Type | Constraints |
|-------|------|-------------|
| id | string | gerado pelo agente, único |
| contextId | string | gerado pelo agente para cada Task nova |
| state | string | um dos estados abaixo |
| message | Message ou nulo | mensagem do status corrente |
| history | Message[] | mensagens do cliente e do agente, em ordem, incluindo a do status final |
| artifacts | Artifact[] | vazio, ou um item de `name` igual a `reserva` |
| pausa | Pausa ou nulo | **interno**, nunca serializado |
| politica | string | **interno**, versão lida de `politica://uso` |
| traceparent | string ou nulo | **interno**, o recebido na abertura da Task |
| trava | lock | **interno**, uma continuação por vez |

**Pausa:** `requestState`, chave recebida em `inputRequests`, alternativas na ordem do `enum` e argumentos originais.
**Visão pública:** montada campo a campo só com `id`, `contextId`, `status`, `history` e `artifacts` (per `a-ponte/TD-05`).

**Transições de estado da Task**

| De | Para | Quando |
|----|------|--------|
| (nova) | `TASK_STATE_SUBMITTED` | `SendMessage` sem `taskId` |
| `TASK_STATE_SUBMITTED` | `TASK_STATE_WORKING` | o agente começa a processar o pedido |
| `TASK_STATE_WORKING` | `TASK_STATE_COMPLETED` | reserva criada |
| `TASK_STATE_WORKING` | `TASK_STATE_INPUT_REQUIRED` | o servidor MCP respondeu `input_required` |
| `TASK_STATE_WORKING` | `TASK_STATE_FAILED` | erro de execução da tool, texto fora do formato ou falha ao falar com o servidor MCP |
| `TASK_STATE_WORKING` | `TASK_STATE_CANCELED` | resposta ao `decline` |
| `TASK_STATE_INPUT_REQUIRED` | `TASK_STATE_WORKING` | `escolha=<id do enum>` ou `escolha=recusar` |
| `TASK_STATE_INPUT_REQUIRED` | `TASK_STATE_INPUT_REQUIRED` | escolha fora do `enum`, sem chamada MCP |

`TASK_STATE_COMPLETED`, `TASK_STATE_CANCELED` e `TASK_STATE_FAILED` são definitivos.

### API Contracts

#### POST /mcp (SI-01.2 a SI-01.6)

Servidor MCP em `http://127.0.0.1:7301/mcp`, Streamable HTTP sem sessão, com resposta JSON. Exemplos: `exemplos/wire/01` a `06` e `11`.

**Request headers:**
- Content-Type: application/json
- Accept: application/json, text/event-stream
- MCP-Protocol-Version: 2026-07-28
- Mcp-Method: igual a `method` do corpo
- Mcp-Name: em `tools/call` o nome da tool, em `resources/read` a URI

**Request body:**
- jsonrpc, id, method, params
- params._meta["io.modelcontextprotocol/protocolVersion"]: string, required
- params._meta["io.modelcontextprotocol/clientCapabilities"]: object, required
- params._meta.traceparent: string, optional

**Response 200, `tools/list`:** as três tools, todas com `inputSchema` de `type` `object` e com `outputSchema`. O servidor declara as capabilities `tools` e `resources`.

**Response 200, `tools/call`:** `resultType` `complete`, com `structuredContent` e o mesmo JSON em bloco de texto.

| Tool | Arguments | structuredContent |
|------|-----------|-------------------|
| `listar_salas` | nenhum | `salas`: lista de `id`, `nome`, `capacidade`, `recursos` |
| `consultar_disponibilidade` | `sala`, `inicio`, `fim` | `sala`, `livre`, `conflitos`: lista de `id`, `inicio`, `fim`, `responsavel` |
| `reservar_sala` | `sala`, `inicio`, `fim`, `responsavel` | `reserva`, `reservado`, `sala`, `inicio`, `fim`, `responsavel`, `politica`, `motivo` |

- Reserva criada: `reservado` `true` e `motivo` `null`.
- Recusa (`action` `decline` ou `cancel`): `reservado` `false`, `motivo` `recusado`, demais campos `null`, sem `isError`.

**Response 200, `reservar_sala` com conflito:** `resultType` `input_required`, `requestState` e uma única entrada em `inputRequests`, de `method` `elicitation/create`, `mode` `form` e `message` `A sala pedida esta ocupada nesse intervalo. Escolha uma alternativa.`. O `requestedSchema` é plano, com `sala` do tipo string, `enum` com as alternativas em ordem e `required` `["sala"]`.

**Retry de `reservar_sala`:** id novo, mesmos `arguments`, `inputResponses` com a mesma chave e `requestState` sem modificação. O servidor reconstrói o pedido pelo estado selado:
1. `decline` ou `cancel`: conclui sem reservar.
2. `accept` com sala do conjunto selado e ainda livre: cria a reserva nela.
3. `accept` com a sala ocupada durante a pausa: recalcula e responde outro `input_required`, ou `Sem alternativas disponiveis no intervalo` (**escolha nossa**, per `a-ponte/TD-03`).

**Response 200, `resources/read` de `politica://uso`:** conteúdo de `dados/politica-de-uso.md` sem alteração, com `mimeType` `text/markdown`.

**Error responses:** ver Error Catalog.

**Log no stderr:** uma linha por request recebido, inclusive os recusados, com método, id e `traceparent` quando ele vier no `_meta`. O `requestState` e a chave nunca são registrados.

---

#### GET /.well-known/agent-card.json (SI-01.9)

Agente em `http://127.0.0.1:7300`. Forma de `exemplos/wire/07-a2a-agent-card.json`.

**Response 200:**
- name, description, provider, version
- supportedInterfaces: um item com `url` do endpoint `/a2a`, `protocolBinding` `JSONRPC` e `protocolVersion` `1.0`
- capabilities: `streaming`, `pushNotifications` e `extendedAgentCard`, todos `false`
- defaultInputModes e defaultOutputModes: `["text/plain"]`
- skills: um item com `id` `reservar-sala`

---

#### POST /a2a — SendMessage (SI-01.9, SI-01.10)

Exemplos: `exemplos/wire/08` e `10`.

**Request headers:**
- Content-Type: application/json
- traceparent: optional
- A2A-Version: optional — ausente é tratado como `1.0`, porque o validador e os exemplos não o enviam. A spec manda interpretar versão vazia como `0.3`, e o README declara esse desvio

**Request body:**
- params.message.messageId: string, required
- params.message.role: string, required — `ROLE_USER`
- params.message.parts: list, required — o texto do pedido em `text`
- params.message.taskId: string, optional — presente só na continuação

**Textos aceitos:**
- Abertura: `reservar sala=<id> inicio=<iso8601> fim=<iso8601> responsavel=<nome>`
- Continuação: `escolha=<id da sala>` ou `escolha=recusar`

**Response 200:** `result.task`, com a Task na visão pública. A resposta sai quando a Task termina ou pausa.

| Situação | Estado | Mensagem do status |
|----------|--------|--------------------|
| Reserva criada | `TASK_STATE_COMPLETED` | `Reserva <id> confirmada na <sala>.` |
| Conflito | `TASK_STATE_INPUT_REQUIRED` | exatamente `alternativas: <ids separados por virgula e espaco>` |
| Escolha fora do `enum` | `TASK_STATE_INPUT_REQUIRED` | a mesma linha, sem nada a mais |
| `escolha=recusar` | `TASK_STATE_CANCELED` | `Reserva recusada.` (**escolha nossa**) |
| Erro de execução da tool | `TASK_STATE_FAILED` | o texto da tool, sem alteração |
| Texto de abertura fora do formato | `TASK_STATE_FAILED` | `Pedido fora do formato: use reservar sala=<id> inicio=<iso8601> fim=<iso8601> responsavel=<nome>` (**escolha nossa**) |
| Erro de protocolo ou falha de conexão com o servidor MCP | `TASK_STATE_FAILED` | mensagem genérica, sem `requestState` (**escolha nossa**) |

**Artifact `reserva`:** só em `TASK_STATE_COMPLETED`, com `artifactId`, `name` e um JSON em `parts[0].text` contendo `reserva`, `sala`, `inicio`, `fim`, `responsavel` e `politica`. O valor de `politica` é a versão lida do resource.

**Error responses:** ver Error Catalog.

---

#### POST /a2a — GetTask (SI-01.9)

Exemplo: `exemplos/wire/09-a2a-get-task-input-required.json`.

**Request body:**
- params.id: string, required

**Response 200:** `result.task`, com a mesma visão pública de `SendMessage`.

**Error responses:** ver Error Catalog.

---

#### Chamadas MCP do agente (SI-01.7)

- Um único `Client` MCP vivo por processo, para que o id do retry seja sempre diferente do id inicial (per `a-ponte/TD-01`).
- Task nova: `tools/list`, `resources/read` de `politica://uso` e `tools/call` de `reservar_sala`, nessa ordem. Se a tool não vier na descoberta, a Task falha.
- Continuação aceita ou recusada: um `tools/call` com os argumentos originais, `inputResponses` e `requestState`.
- Todo request declara `{"elicitation": {"form": {}}}` e leva os headers espelhados.
- O `_meta.traceparent` leva o trace-id recebido no header da mensagem A2A, com span-id novo. Se a continuação vier sem o header, vale o da abertura da Task. Sem nenhum dos dois, o campo não é enviado.

---

#### Configuração por variável de ambiente (SI-01.2, SI-01.5, SI-01.9)

| Variável | Processo | Padrão |
|----------|----------|--------|
| `REQUEST_STATE_SECRET` | servidor MCP | sem padrão: o servidor não sobe se faltar ou tiver menos de 32 bytes, e a mensagem ensina a gerar, sem mostrar o valor |
| `MCP_PORT` | servidor MCP | `7301` |
| `AGENTE_PORT` | agente | `7300` |
| `MCP_URL` | agente | `http://127.0.0.1:7301/mcp` |

#### Validation Rules — pedido de reserva

Aplicadas pelo servidor MCP em `consultar_disponibilidade` e `reservar_sala`, na ordem em que o enunciado lista as mensagens. O agente só separa o texto em campos e não valida regra de sala.

1. `sala` existe em `dados/salas.json`
2. `inicio` e `fim` dentro da janela
3. duração de no máximo 2 horas
4. `fim` posterior a `inicio`
5. só em `reservar_sala`: conflito e alternativas

### Error Catalog

Os dois processos usam o formato de erro do JSON-RPC: `{"jsonrpc": "2.0", "id": ..., "error": {"code", "message", "data"}}`, com `data` opcional.

**Erros de execução das tools:** HTTP 200, `resultType` `complete` e `isError` `true`. O texto é copiado do enunciado. O prefixo que o SDK acrescenta, como `Error executing tool <nome>:`, é aceito.

| Mensagem | Trigger |
|----------|---------|
| `Sala inexistente: <id informado>` | sala que não existe em `dados/salas.json` |
| `Fora da janela de uso: a politica permite reservas entre 08:00 e 20:00` | início ou fim fora da janela |
| `Duracao acima do limite: a politica permite no maximo 2 horas` | intervalo com mais de duas horas |
| `Intervalo invalido: fim deve ser posterior a inicio` | `fim` menor ou igual a `inicio` |
| `Sem alternativas disponiveis no intervalo` | conflito em que nenhuma sala atende à regra de alternativas |
| mensagem de validação do SDK | data que não é ISO 8601 com offset (**escolha nossa**, o enunciado não define) |

**Erros de protocolo do servidor MCP**

| code | HTTP | Trigger |
|------|------|---------|
| -32602 | 400 | `_meta` sem `io.modelcontextprotocol/protocolVersion` ou sem `io.modelcontextprotocol/clientCapabilities` |
| -32020 | 400 | header espelhado que não bate com o corpo |
| -32021 | 400 | conflito com alternativas, vindo de cliente sem elicitation em form mode, com `data.requiredCapabilities` igual a `{"elicitation": {"form": {}}}` |
| -32602 | o do SDK | `requestState` adulterado, expirado ou apresentado com outros argumentos |
| -32602 | o do SDK | escolha fora das alternativas seladas, ou retry sem a resposta esperada (**escolha nossa**) |
| -32602 | o do SDK | `resources/read` de URI inexistente |
| -32602 ou `isError` | o do SDK | tool inexistente |

**Erros do endpoint A2A:** HTTP 200 (**escolha nossa**, a spec consultada não fixa o status no binding JSON-RPC).

| code | Nome na spec | Trigger |
|------|--------------|---------|
| -32700 | JSONParseError | corpo que não é JSON |
| -32600 | InvalidRequestError | JSON que não é um request JSON-RPC 2.0 |
| -32601 | MethodNotFoundError | método diferente de `SendMessage` e `GetTask` |
| -32602 | InvalidParamsError | `message` sem campo obrigatório ou sem texto, `id` ausente em `GetTask`, ou `contextId` diferente do da Task |
| -32603 | InternalError | falha inesperada, sem detalhe interno na mensagem |
| -32001 | TaskNotFoundError | `taskId` ou `id` desconhecido |
| -32004 | UnsupportedOperationError | `SendMessage` para Task em estado terminal |
| -32009 | VersionNotSupportedError | `A2A-Version` presente e diferente de `1.0` |

---

## Dependency Map

SI-01.1 (root)
├── SI-01.2 — depends on SI-01.1 (projeto e dependências)
│   └── SI-01.3 — depends on SI-01.2 (servidor e dados carregados)
│       └── SI-01.4 — depends on SI-01.3 (regras antes da reserva)
│           └── SI-01.5 — depends on SI-01.4 (reserva antes da pausa)
│               └── SI-01.6 — depends on SI-01.5 (estado selado antes do retry)
│                   └── SI-01.7 — depends on SI-01.6 (servidor completo antes do host MCP)
│                       └── SI-01.9 — depends on SI-01.7 + SI-01.8 (host MCP e Tasks antes do endpoint)
│                           └── SI-01.10 — depends on SI-01.9 (caminho sem pausa antes da ponte)
│                               └── SI-01.11 — depends on SI-01.10 (ponte antes do validador)
│                                   └── SI-01.12 — depends on SI-01.11 (validador aprovado antes do README)
└── SI-01.8 — depends on SI-01.1 (projeto do agente)

---

## Deliverables

- [ ] SI-01.1 — Preparar os dois projetos Python
- [ ] SI-01.2 — Subir o servidor MCP com listar_salas e a política
- [ ] SI-01.3 — Aplicar a política em consultar_disponibilidade
- [ ] SI-01.4 — Reservar sala em intervalo livre
- [ ] SI-01.5 — Pausar a reserva em conflito com input_required
- [ ] SI-01.6 — Concluir a reserva no retry
- [ ] SI-01.7 — Construir o agente como host MCP
- [ ] SI-01.8 — Modelar Tasks, estados e leitura do pedido
- [ ] SI-01.9 — Publicar o Agent Card e atender SendMessage e GetTask
- [ ] SI-01.10 — Costurar a ponte entre as duas pausas
- [ ] SI-01.11 — Aprovar no validador e cobrir o fluxo do avaliador
- [ ] SI-01.12 — Escrever o README e conferir em clone limpo

**Full test suites:**

- [ ] Testes do servidor MCP passam (`uv run --directory servidor-mcp pytest`)
- [ ] Testes do agente e de ponta a ponta passam (`uv run --directory agente pytest`)
- [ ] Validador passa com os dois processos recém-iniciados (`python3 validador/validar.py --agente http://localhost:7300 --mcp http://localhost:7301`)
