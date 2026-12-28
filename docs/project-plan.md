# A Ponte — Planejamento Geral do Projeto

## 1. Visão Geral

Dois processos que conversam por HTTP. Por dentro, um servidor MCP detém as regras de reserva de salas. Por fora, um agente atende clientes A2A e consome esse servidor como host MCP. O núcleo da entrega é traduzir o `input_required` do MCP em uma Task A2A pausada, e retomar o pedido depois da escolha do cliente.

O contrato completo, com mensagens de erro exatas e exemplos, está em [ENUNCIADO.md](ENUNCIADO.md) e em `exemplos/wire/`. Em caso de divergência com este plano, vale o enunciado.

### Stack Tecnológica

- **Linguagem:** Python ou TypeScript, a decidir no research
- **MCP:** SDK oficial, protocolo `2026-07-28`, transporte Streamable HTTP
- **A2A:** protocolo v1.0, binding JSON-RPC
- **Banco de dados, LLM, containers:** nenhum

---

## 2. Arquitetura do Software

```
cliente A2A ──HTTP──▶ agente (7300) ──HTTP──▶ servidor MCP (7301) ──▶ dados/
                      /a2a                    /mcp
                      /.well-known/agent-card.json
```

- O agente não importa código do servidor nem implementa regra de sala.
- Nenhum lado infere versão, capabilities ou contexto de um request anterior.
- O `requestState` é opaco para o agente e nunca aparece em resposta A2A.

### Subprojects

- `servidor-mcp/` — backend: servidor MCP, regras de reserva e ciclo de MRTR
- `agente/` — backend: host MCP por dentro, servidor A2A por fora

Não há frontend.

---

## 3. Fases do Projeto

### Fase 01 — A Ponte

Entrega única, na ordem: servidor MCP, ciclo de MRTR, cliente MCP, servidor A2A e ponte.

- Servidor MCP em Streamable HTTP na porta 7301, sem sessão, com validação do `_meta` obrigatório e log de método, id e `traceparent` no stderr
- Tools `listar_salas`, `consultar_disponibilidade` e `reservar_sala` com `structuredContent`, e resource `politica://uso`
- Regras da política de uso e erros de execução com as mensagens exatas do enunciado
- Ciclo de MRTR em `reservar_sala`: conflito pausa o pedido e oferece as salas alternativas, cliente sem elicitation em form mode recebe `-32021`, e o retry confirma ou recusa a reserva
- `requestState` com integridade e expiração, válido após restart do servidor, com chave vinda de `REQUEST_STATE_SECRET`
- Agente como host MCP: descoberta por `tools/list`, leitura da política, headers espelhados e propagação do trace-id
- Agente como servidor A2A v1.0 na porta 7300: Agent Card, `SendMessage`, `GetTask` e ciclo de estados da Task, com recusa de mensagem para Task em estado terminal e mensagem exata do erro da tool no histórico
- Ponte entre a pausa do MCP e a pausa da Task A2A, com estado pausado isolado por Task, retomada com novo id de JSON-RPC, escolha fora do `enum` mantendo a pausa e `escolha=recusar` terminando em `TASK_STATE_CANCELED`
- Execução reproduzível a partir de um clone limpo, com versões fixadas, validador aprovado e README nas quatro seções exigidas

**Trechos do enunciado que as capacidades resumem.** O texto completo continua em [ENUNCIADO.md](ENUNCIADO.md), que prevalece.

| Ponto | Enunciado | Seção |
|---|---|---|
| Cliente sem elicitation | "O servidor não envia elicitation para cliente que não declarou a capability de elicitation em form mode: nesse caso responde `-32021`" | Requisitos, 2 |
| Escolha inválida | "Uma escolha fora do `enum` mantém a Task em `TASK_STATE_INPUT_REQUIRED` e repete a lista de alternativas" | Requisitos, 5 |
| Recusa | "`escolha=recusar` vira `action` igual a `decline` na elicitation, e a Task termina em `TASK_STATE_CANCELED`" | Requisitos, 5 |
| Task terminal | "Um `SendMessage` referenciando uma Task em estado terminal é recusado com erro" | Requisitos, 4 |
| Erro da tool | "termina a Task em `TASK_STATE_FAILED` com a mensagem exata da tool visível no histórico da Task" | Requisitos, 3 |

**Entregáveis:** validador com 36 de 36 verificações aprovadas, reserva concluída após restart do servidor MCP, trace-id propagado no log e README com os comandos conferidos em clone limpo.

**Subprojetos:** `servidor-mcp`, `agente`

**Fora do escopo:** autenticação e autorização, streaming, SSE e push notification, refinamento de Task, `referenceTaskIds` e continuidade entre Tasks, card estendido e assinatura do card, prompts, subscriptions e progress do MCP, container, compose, deploy e gateway, spans e atributos de OpenTelemetry (a propagação do `traceparent` e o registro em log são exigidos), persistência das reservas em disco, corrida entre reservas simultâneas e interface gráfica. As pastas `dados/`, `validador/` e `exemplos/` não podem ser alteradas.
