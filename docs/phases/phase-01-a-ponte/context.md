---
kind: phase
name: phase-01-a-ponte
sources_mtime:
  docs/project-plan.md: "2026-12-27T01:45:49+0100"
  docs/decisions/technical-decisions-a-ponte.md: "2026-12-27T02:06:45+0100"
---

# phase-01-a-ponte — Context

## Scope

**Phase name:** A Ponte

**Capabilities** (literal, `docs/project-plan.md`):

- Servidor MCP em Streamable HTTP na porta 7301, sem sessão, com validação do `_meta` obrigatório e log de método, id e `traceparent` no stderr
- Tools `listar_salas`, `consultar_disponibilidade` e `reservar_sala` com `structuredContent`, e resource `politica://uso`
- Regras da política de uso e erros de execução com as mensagens exatas do enunciado
- Ciclo de MRTR em `reservar_sala`: conflito pausa o pedido e oferece as salas alternativas, cliente sem elicitation em form mode recebe `-32021`, e o retry confirma ou recusa a reserva
- `requestState` com integridade e expiração, válido após restart do servidor, com chave vinda de `REQUEST_STATE_SECRET`
- Agente como host MCP: descoberta por `tools/list`, leitura da política, headers espelhados e propagação do trace-id
- Agente como servidor A2A v1.0 na porta 7300: Agent Card, `SendMessage`, `GetTask` e ciclo de estados da Task, com recusa de mensagem para Task em estado terminal e mensagem exata do erro da tool no histórico
- Ponte entre a pausa do MCP e a pausa da Task A2A, com estado pausado isolado por Task, retomada com novo id de JSON-RPC, escolha fora do `enum` mantendo a pausa e `escolha=recusar` terminando em `TASK_STATE_CANCELED`
- Execução reproduzível a partir de um clone limpo, com versões fixadas, validador aprovado e README nas quatro seções exigidas

**Out of scope:** autenticação e autorização, streaming, SSE e push notification, refinamento de Task, `referenceTaskIds` e continuidade entre Tasks, card estendido e assinatura do card, prompts, subscriptions e progress do MCP, container, compose, deploy e gateway, spans e atributos de OpenTelemetry (a propagação do `traceparent` e o registro em log são exigidos), persistência das reservas em disco, corrida entre reservas simultâneas e interface gráfica. As pastas `dados/`, `validador/` e `exemplos/` não podem ser alteradas.

**Deliverables:** validador com 36 de 36 verificações aprovadas, reserva concluída após restart do servidor MCP, trace-id propagado no log e README com os comandos conferidos em clone limpo.

**Affected subprojects:**

- `servidor-mcp` — no specific note
- `agente` — no specific note

**Deferred subprojects:** _None._

**Sequencing notes:** "Entrega única, na ordem: servidor MCP, ciclo de MRTR, cliente MCP, servidor A2A e ponte." / "O texto completo continua em [ENUNCIADO.md](../../ENUNCIADO.md), que prevalece."

**Neighbors (for boundary detection only):**

- **Phase 00:** _No phase 00 defined._
- **Phase 02:** _No phase 02 defined._

## Decisions Index

| Ref | Source | Scope | Topic | Status | Decision | Libraries |
|-----|--------|-------|-------|--------|----------|-----------|
| a-ponte/TD-01 | phase | Backend | Linguagem e SDK MCP | decided | A — Python 3.12 com `mcp` 2.4.1 nos dois processos | mcp |
| a-ponte/TD-02 | phase | Backend | Camada A2A | decided | B — camada própria sobre Starlette | starlette, uvicorn |
| a-ponte/TD-03 | phase | Backend | Estilo do MRTR no servidor | decided | B — `InputRequiredResult` manual com pedido e alternativas selados | — |
| a-ponte/TD-04 | phase | Backend | Proteção, expiração e chave do requestState | decided | A — `RequestStateSecurity` do SDK com TTL de 15 minutos | — |
| a-ponte/TD-05 | phase | Backend | Onde guardar as Tasks e o estado pausado | decided | B — registro interno único por Task, em memória | — |
| a-ponte/TD-06 | phase | Backend | Estratégia de testes automatizados além do validador | decided | B — duas camadas, unidade para regras e processos reais para protocolo | pytest |

_Source files:_

- a-ponte — `docs/decisions/technical-decisions-a-ponte.md` (scope_type: phase, related_phases: [1])

## Capability Coverage

| Capability (from project-plan.md) | Covered by |
|-----------------------------------|------------|
| Servidor MCP em Streamable HTTP na porta 7301, sem sessão, com validação do `_meta` obrigatório e log de método, id e `traceparent` no stderr | a-ponte/TD-01 |
| Tools `listar_salas`, `consultar_disponibilidade` e `reservar_sala` com `structuredContent`, e resource `politica://uso` | a-ponte/TD-01 |
| Regras da política de uso e erros de execução com as mensagens exatas do enunciado | a-ponte/TD-06 |
| Ciclo de MRTR em `reservar_sala`: conflito pausa o pedido e oferece as salas alternativas, cliente sem elicitation em form mode recebe `-32021`, e o retry confirma ou recusa a reserva | a-ponte/TD-03, a-ponte/TD-06 |
| `requestState` com integridade e expiração, válido após restart do servidor, com chave vinda de `REQUEST_STATE_SECRET` | a-ponte/TD-04, a-ponte/TD-06 |
| Agente como host MCP: descoberta por `tools/list`, leitura da política, headers espelhados e propagação do trace-id | a-ponte/TD-01, a-ponte/TD-06 |
| Agente como servidor A2A v1.0 na porta 7300: Agent Card, `SendMessage`, `GetTask` e ciclo de estados da Task, com recusa de mensagem para Task em estado terminal e mensagem exata do erro da tool no histórico | a-ponte/TD-02 |
| Ponte entre a pausa do MCP e a pausa da Task A2A, com estado pausado isolado por Task, retomada com novo id de JSON-RPC, escolha fora do `enum` mantendo a pausa e `escolha=recusar` terminando em `TASK_STATE_CANCELED` | a-ponte/TD-05, a-ponte/TD-06 |
| Execução reproduzível a partir de um clone limpo, com versões fixadas, validador aprovado e README nas quatro seções exigidas | a-ponte/TD-01, a-ponte/TD-06 |

## Decisions Detail

### a-ponte/TD-01

**Recommendation:** Python 3.12 com `mcp` 2.4.1 fixado, porque é a única stack com o fluxo completo já testado e a que protege mais o `requestState` por padrão. Perde-se a checagem automática de capability no retorno manual (ver TD-03). O agente deve manter um único `Client` vivo durante o processo: com um cliente novo por `SendMessage`, a contagem recomeça e o retry sai com o mesmo id do request inicial, o que o validador não detecta, mas o passo 6 do avaliador sim. Com o cliente único, os ids foram 1 e 2, mesmo com restart do servidor entre eles (testado).
**Libraries:** mcp

### a-ponte/TD-02

**Recommendation:** camada própria sobre Starlette, porque segue os exemplos de wire sem adaptar um SDK que o enunciado não exige, e o escopo se limita a `SendMessage`, `GetTask` e o card. O preço é assumir os erros e as transições de estado, que precisam de teste. A regra de não contornar uma limitação "reescrevendo o protocolo" trata de "uma limitação real no SDK", e não proíbe esta opção. Se a prioridade for menos código de protocolo e um caminho já testado, a Option A é a melhor escolha: nela, o agente publica um status `WORKING` com o texto da tool antes do `FAILED`, para a mensagem entrar no `history` (testado). Regra confirmada para o caso que o enunciado não define (**escolha nossa**, AMB-1): um `SendMessage` sem `taskId` com texto fora do formato fixo abre a Task e termina em `TASK_STATE_FAILED`, com uma mensagem sobre o formato visível no histórico, sem chamar `reservar_sala`.
**Libraries:** starlette, uvicorn

### a-ponte/TD-03

**Recommendation:** retorno manual com `sala`, `inicio`, `fim`, `responsavel` e `alternativas` selados, porque o resolver automático reservou a sala errada após o restart, e o enunciado pede que o servidor "reconstrói o pedido original a partir do próprio `requestState` e conclui a operação". O custo é uma checagem de capability de poucas linhas. Se a sala escolhida tiver sido ocupada durante a pausa, caso que o enunciado não define, a regra confirmada (**escolha nossa**) é recalcular as alternativas e pausar de novo, ou devolver `Sem alternativas disponiveis no intervalo` se não restar nenhuma. Assim nenhuma mensagem fora do enunciado é criada, e o agente trata a nova pausa pelo mesmo caminho da primeira.
**Libraries:** —

### a-ponte/TD-04

**Recommendation:** proteção do SDK com TTL explícito de 15 minutos, porque cobre todas as exigências sem criptografia própria e dá folga ao avaliador nos passos 11 e 12. Os 15 minutos são **escolha nossa** dentro da faixa. Também é **escolha nossa** o servidor se recusar a subir sem `REQUEST_STATE_SECRET`, com uma mensagem que ensine a gerar a chave, para nunca cair na chave efêmera do SDK.
**Libraries:** —

### a-ponte/TD-05

**Recommendation:** registro único por Task em memória, porque acompanha a camada própria recomendada na TD-02 e muda estado e pausa juntos. A visão pública deve ser montada campo a campo, e um teste deve confirmar que o `requestState` não aparece em nenhuma resposta A2A. O registro precisa de uma trava por Task contra duas continuações simultâneas. Um restart do agente perde as Tasks, o que o README deve declarar. Se a TD-02 ficar com o SDK, a Option A passa a ser a melhor.
**Libraries:** —

### a-ponte/TD-06

**Recommendation:** `pytest` em duas camadas, porque os defeitos encontrados nos protótipos só aparecem com processos reais, e as bordas da política não precisam deles. O teste de estado expirado deve controlar o relógio ou o TTL só no teste, para a configuração normal nunca sair da faixa de 5 a 30 minutos. O validador roda como verificação final, com os processos recém-iniciados.
**Libraries:** pytest

## Inherited Decisions Detail

_No inherited TD details._

## Inherited Conventions

_None. Phase 01 is the first phase._

## Inherited Deferred Capabilities

_No inherited deferred capabilities._

## Non-UI / Deferred Capabilities

_None._

## Testing Requirements

### servidor-mcp

_No testing guide available — layer requirements deferred to implementation._

### agente

_No testing guide available — layer requirements deferred to implementation._
