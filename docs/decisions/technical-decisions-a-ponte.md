---
scope_type: phase
related_phases: [1]
status: decided
date: 2026-12-26
scope_description: "Linguagem e SDKs, camada A2A, estilo do MRTR, proteção do requestState, estado das Tasks e testes da fase 01"
---

# Technical Decisions — A Ponte

_Subprojects in scope:_

- `servidor-mcp/` — servidor MCP, regras de reserva e ciclo de MRTR. Coberto por TD-01, TD-03, TD-04 e TD-06.
- `agente/` — host MCP por dentro e servidor A2A por fora. Coberto por TD-01, TD-02, TD-05 e TD-06.

Não há frontend na fase.

_Fonte:_ só `docs/ENUNCIADO.md` define requisitos, e ele aponta `exemplos/wire/` como "a forma exata que o validador envia e espera". Trechos entre aspas são citações dele. O que ele não define está marcado como **escolha nossa**.

_Evidência:_ onde o texto diz **testado**, o comportamento foi executado em 2026-12-26 em protótipos descartáveis fora do repositório, com `mcp` 2.4.1, `a2a-sdk` 1.4.1, `@modelcontextprotocol/server` 2.6.0, `@modelcontextprotocol/node` 2.1.3 e `@a2a-js/sdk` 1.3.0. O protótipo Python completo passou nas 36 verificações do validador. Em TypeScript foram testados o MRTR do servidor e o header do A2A, não o fluxo completo.

---

## TD-01: Linguagem e SDK MCP

**Scope:** Backend

**Capability:** Transversal — covers:
- Servidor MCP em Streamable HTTP na porta 7301, sem sessão, com validação do `_meta` obrigatório e log de método, id e `traceparent` no stderr
- Tools `listar_salas`, `consultar_disponibilidade` e `reservar_sala` com `structuredContent`, e resource `politica://uso`
- Agente como host MCP: descoberta por `tools/list`, leitura da política, headers espelhados e propagação do trace-id
- Execução reproduzível a partir de um clone limpo, com versões fixadas, validador aprovado e README nas quatro seções exigidas

**Context:** O enunciado aceita Python ou TypeScript: "A escolha da linguagem é sua e não influencia a nota". A escolha define o SDK dos dois processos e condiciona todas as outras decisões. As versões ficam travadas no manifesto.

**Options:**

### Option A: Python com `mcp` 2.4.1
- Os dois processos em Python, com `uv` e lockfile. O servidor usa `MCPServer`, e o agente usa `Client` com `allow_input_required=True`.
- **Pros:** o fluxo completo foi testado, com 36 de 36. O `requestState` já vem cifrado e vinculado aos argumentos, então um retry com argumentos trocados recebe `-32602` (testado). O validador também é Python.
- **Cons:** o `mcp` 2.4.1 exige Python 3.11 ou mais novo, acima do 3.10 citado no enunciado. O README precisa dizer isso. A API de middleware usada no log é marcada como provisória pelo SDK.

### Option B: TypeScript com `@modelcontextprotocol/server` e `/client` 2.6.0
- Os dois processos em Node 20 ou superior, ESM. O servidor usa `createMcpHandler` e devolve `inputRequired(...)`.
- **Pros:** retry após restart, estado expirado e falta de capability funcionaram (testado). O SDK checa a capability sozinho, mesmo no retorno manual.
- **Cons:** o `requestState` não tem proteção padrão e não é vinculado aos argumentos, então o código precisa configurar o codec e usar só os valores selados. São mais pacotes para montar (`server`, `client`, `node`, `zod`), e o fluxo completo não foi testado.

**Recommendation:** Option A — Python 3.12 com `mcp` 2.4.1 fixado, porque é a única stack com o fluxo completo já testado e a que protege mais o `requestState` por padrão. Perde-se a checagem automática de capability no retorno manual (ver TD-03). O agente deve manter um único `Client` vivo durante o processo: com um cliente novo por `SendMessage`, a contagem recomeça e o retry sai com o mesmo id do request inicial, o que o validador não detecta, mas o passo 6 do avaliador sim. Com o cliente único, os ids foram 1 e 2, mesmo com restart do servidor entre eles (testado).

**Decision:** A — Python 3.12 com `mcp` 2.4.1 nos dois processos
**Libraries:** mcp

---

## TD-02: Camada A2A

**Scope:** Backend

**Capability:** Agente como servidor A2A v1.0 na porta 7300: Agent Card, `SendMessage`, `GetTask` e ciclo de estados da Task, com recusa de mensagem para Task em estado terminal e mensagem exata do erro da tool no histórico

**Context:** Depende de TD-01. A spec v1.0 manda interpretar versão vazia como 0.3 (§3.6.2), e os dois SDKs aplicam isso também ao header ausente. O validador e os exemplos de wire não enviam `A2A-Version`. Sem ajuste, o `a2a-sdk` falhou em 11 das 36 verificações (testado). O enunciado exige "SDK oficial do MCP na v2", mas para o A2A pede só "A2A v1.0. Binding JSON-RPC 2.0 sobre HTTP". SDK ou camada própria são permitidos.

**Options:**

### Option A: SDK oficial, assumindo 1.0 quando o header falta
- Usa `a2a-sdk` 1.4.1 com um `ServerCallContextBuilder` próprio, ponto de extensão público, que preenche `A2A-Version: 1.0` só quando o header não veio. Uma versão explícita continua sendo validada.
- **Pros:** passou nas 36 verificações (testado). Formato do card, erros, estados e recusa de Task terminal vêm do SDK.
- **Cons:** desvia da regra da spec para versão vazia, o que precisa constar no README. O SDK não põe a última mensagem de status no `history`, e o critério de sala inexistente pede a mensagem no histórico. O `GetTask` devolve a Task direta, e não dentro de `task` como no exemplo 09, embora o validador aceite as duas formas.

### Option B: Camada própria sobre Starlette
- Um endpoint JSON-RPC com `SendMessage` e `GetTask`, o card estático e uma máquina de estados pequena.
- **Pros:** reproduz os exemplos de wire à risca, inclusive o `history` e o `GetTask`. Poucas dependências, e toda a ponte fica visível em um só lugar.
- **Cons:** erros, validação e transições da v1.0 passam a ser responsabilidade nossa. Não foi testada. Aceitar a chamada sem `A2A-Version` também desvia da regra da spec para versão vazia, e o README precisa dizer isso.

### Option C: SDK oficial com compatibilidade 0.3 ligada
- Usa `enable_v0_3_compat=True` para aceitar chamadas sem o header.
- **Pros:** é uma opção pronta do SDK, sem classe própria.
- **Cons:** pela leitura do código, o adaptador só atende os métodos com nome da 0.3. `SendMessage` seguiria para o caminho 1.0 e seria recusado do mesmo jeito (não testado).

**Recommendation:** Option B — camada própria sobre Starlette, porque segue os exemplos de wire sem adaptar um SDK que o enunciado não exige, e o escopo se limita a `SendMessage`, `GetTask` e o card. O preço é assumir os erros e as transições de estado, que precisam de teste. A regra de não contornar uma limitação "reescrevendo o protocolo" trata de "uma limitação real no SDK", e não proíbe esta opção. Se a prioridade for menos código de protocolo e um caminho já testado, a Option A é a melhor escolha: nela, o agente publica um status `WORKING` com o texto da tool antes do `FAILED`, para a mensagem entrar no `history` (testado). Regra confirmada para o caso que o enunciado não define (**escolha nossa**, AMB-1): um `SendMessage` sem `taskId` com texto fora do formato fixo abre a Task e termina em `TASK_STATE_FAILED`, com uma mensagem sobre o formato visível no histórico, sem chamar `reservar_sala`.

**Decision:** B — camada própria sobre Starlette
**Libraries:** starlette, uvicorn

---

## TD-03: Estilo do MRTR no servidor

**Scope:** Backend

**Capability:** Ciclo de MRTR em `reservar_sala`: conflito pausa o pedido e oferece as salas alternativas, cliente sem elicitation em form mode recebe `-32021`, e o retry confirma ou recusa a reserva

**Context:** Depende de TD-01. O servidor não guarda nada entre a pausa e o retry, e as reservas em memória somem no restart. A dúvida é se o retry recalcula o conflito ou confia no que foi selado. O validador não distingue os estilos: ambos passaram com 36 de 36 (testado).

| Cenário testado (Python) | Resolver automático | Manual selado |
|---|---|---|
| Restart, conflito vindo de `dados/` | reserva a sala escolhida | reserva a sala escolhida |
| Restart, conflito que só existia em memória, `escolha=sala-mirante` | **reserva `sala-porao`, a sala original** | reserva `sala-mirante` |
| Outra alternativa é ocupada durante a pausa | pergunta de novo com `input_required` | conclui na sala escolhida |
| Cliente sem elicitation em form mode | `-32021`, HTTP 400 | `-32021`, HTTP 400, com checagem nossa |
| Escolha fora do `enum` | `isError` | `-32602`, por escolha nossa |

**Options:**

### Option A: Resolver automático (`Resolve` e `Elicit`)
- A tool declara a escolha como dependência. O SDK gera a pausa, checa a capability e roda o resolver de novo no retry.
- **Pros:** menos código e checagem de capability pronta. É o estilo que aparece nos exemplos de wire.
- **Cons:** pode ignorar a escolha do usuário depois de um restart, sem erro nenhum. O agente também precisa tratar uma segunda pausa na mesma Task.

### Option B: `InputRequiredResult` manual com pedido e alternativas selados
- No conflito, a tool devolve a elicitation e põe no `requestState` o pedido original e as alternativas. No retry, lê tudo do estado, valida a escolha e confere só se a sala escolhida continua livre.
- **Pros:** a escolha do usuário vale mesmo após restart. O estado carrega tudo que o servidor precisa, como o enunciado pede, e o fluxo fica explícito para o avaliador.
- **Cons:** a checagem de capability com `-32021` e a validação da escolha ficam por nossa conta. O enunciado não define a resposta quando a sala escolhida foi ocupada durante a pausa, então ela é escolha nossa.

**Recommendation:** Option B — retorno manual com `sala`, `inicio`, `fim`, `responsavel` e `alternativas` selados, porque o resolver automático reservou a sala errada após o restart, e o enunciado pede que o servidor "reconstrói o pedido original a partir do próprio `requestState` e conclui a operação". O custo é uma checagem de capability de poucas linhas. Se a sala escolhida tiver sido ocupada durante a pausa, caso que o enunciado não define, a regra confirmada (**escolha nossa**) é recalcular as alternativas e pausar de novo, ou devolver `Sem alternativas disponiveis no intervalo` se não restar nenhuma. Assim nenhuma mensagem fora do enunciado é criada, e o agente trata a nova pausa pelo mesmo caminho da primeira.

**Decision:** B — `InputRequiredResult` manual com pedido e alternativas selados

---

## TD-04: Proteção, expiração e chave do requestState

**Scope:** Backend

**Capability:** `requestState` com integridade e expiração, válido após restart do servidor, com chave vinda de `REQUEST_STATE_SECRET`

**Context:** Depende de TD-01 e TD-03. O enunciado exige proteção "com HMAC ou AEAD", "uma expiração entre 5 e 30 minutos", chave com "no mínimo 32 bytes de aleatoriedade" vinda de `REQUEST_STATE_SECRET` e `-32602` para estado adulterado ou expirado. Sem chave explícita, o SDK Python gera uma por processo e o retry após restart falha com `-32602` (testado).

**Options:**

### Option A: `RequestStateSecurity` do SDK, com TTL de 15 minutos
- Cifra com AES-256-GCM usando a chave da variável de ambiente. O SDK confere integridade, validade, tool, argumentos e nome do servidor antes de chamar a tool.
- **Pros:** adulteração, expiração e troca de argumentos recebem `-32602` sem código nosso (testado). O conteúdo fica ilegível para o cliente. Recusa chave com menos de 32 bytes e aceita rotação.
- **Cons:** o estado não pode ser lido na depuração. Mudar o nome do servidor invalida os estados emitidos.

### Option B: `RequestStateSecurity` com codec HMAC próprio
- Um codec nosso assina com HMAC-SHA256, e o SDK continua conferindo validade e vínculo com o request.
- **Pros:** o conteúdo fica legível, o que ajuda a depurar e a demonstrar.
- **Cons:** criptografia escrita por nós sem ganho de requisito, já que assinar basta e o SDK faz mais do que isso.

### Option C: Option A com o TTL padrão de 10 minutos
- A mesma proteção, sem declarar o TTL.
- **Pros:** menos configuração, e 10 minutos está na faixa exigida.
- **Cons:** a validade passa a depender do padrão do SDK e deixa menos folga para o teste manual de restart.

**Recommendation:** Option A — proteção do SDK com TTL explícito de 15 minutos, porque cobre todas as exigências sem criptografia própria e dá folga ao avaliador nos passos 11 e 12. Os 15 minutos são **escolha nossa** dentro da faixa. Também é **escolha nossa** o servidor se recusar a subir sem `REQUEST_STATE_SECRET`, com uma mensagem que ensine a gerar a chave, para nunca cair na chave efêmera do SDK.

**Decision:** A — `RequestStateSecurity` do SDK com TTL de 15 minutos

---

## TD-05: Onde guardar as Tasks e o estado pausado

**Scope:** Backend

**Capability:** Ponte entre a pausa do MCP e a pausa da Task A2A, com estado pausado isolado por Task, retomada com novo id de JSON-RPC, escolha fora do `enum` mantendo a pausa e `escolha=recusar` terminando em `TASK_STATE_CANCELED`

**Context:** Depende de TD-02. Para retomar, o agente precisa do `requestState`, da chave do `inputRequests`, das alternativas e dos argumentos originais, tudo ligado ao id da Task. O `requestState` não pode aparecer em nenhuma resposta A2A. O enunciado pede que ele fique "guardado no agente associado àquela Task" e não seja exposto "no card, no artifact nem em nenhuma mensagem devolvida ao cliente A2A". O retry precisa sobreviver ao restart do servidor MCP, não ao do agente.

**Options:**

### Option A: Tasks no `InMemoryTaskStore` e pausas em um mapa separado
- O SDK guarda a Task pública. Um mapa interno, por id da Task, guarda o registro da pausa e o remove quando a Task termina.
- **Pros:** o `requestState` nunca entra no objeto serializado para o cliente. Duas pausas simultâneas ficaram isoladas (testado pela verificação 33).
- **Cons:** são dois lugares para manter coerentes, e um restart do agente perde as Tasks. O mapa precisa de uma trava por Task contra duas continuações simultâneas.

### Option B: Um registro interno único por Task
- Um armazenamento nosso guarda a Task e a pausa juntas, e uma função gera a visão pública.
- **Pros:** uma só fonte de verdade, com transição de estado e pausa mudando juntas.
- **Cons:** com o SDK da TD-02, exige escrever um `TaskStore` próprio. O sigilo depende de a função pública filtrar certo. Só compensa com a camada A2A própria.

### Option C: Persistência em SQLite
- Tasks e pausas ficam em um arquivo local.
- **Pros:** as Tasks pausadas sobrevivem ao restart do agente.
- **Cons:** o enunciado não pede isso e avisa: "Se a sua entrega tem um ORM, um banco e uma camada de serviços, você trabalhou no lugar errado". Também grava o `requestState` em disco.

**Recommendation:** Option B — registro único por Task em memória, porque acompanha a camada própria recomendada na TD-02 e muda estado e pausa juntos. A visão pública deve ser montada campo a campo, e um teste deve confirmar que o `requestState` não aparece em nenhuma resposta A2A. O registro precisa de uma trava por Task contra duas continuações simultâneas. Um restart do agente perde as Tasks, o que o README deve declarar. Se a TD-02 ficar com o SDK, a Option A passa a ser a melhor.

**Decision:** B — registro interno único por Task, em memória

---

## TD-06: Estratégia de testes automatizados além do validador

**Scope:** Backend

**Capability:** Transversal — covers:
- Regras da política de uso e erros de execução com as mensagens exatas do enunciado
- Ciclo de MRTR em `reservar_sala`: conflito pausa o pedido e oferece as salas alternativas, cliente sem elicitation em form mode recebe `-32021`, e o retry confirma ou recusa a reserva
- `requestState` com integridade e expiração, válido após restart do servidor, com chave vinda de `REQUEST_STATE_SECRET`
- Agente como host MCP: descoberta por `tools/list`, leitura da política, headers espelhados e propagação do trace-id
- Ponte entre a pausa do MCP e a pausa da Task A2A, com estado pausado isolado por Task, retomada com novo id de JSON-RPC, escolha fora do `enum` mantendo a pausa e `escolha=recusar` terminando em `TASK_STATE_CANCELED`
- Execução reproduzível a partir de um clone limpo, com versões fixadas, validador aprovado e README nas quatro seções exigidas

**Context:** Depende de TD-01. O enunciado não exige testes automatizados: ele cobra o validador, os critérios de aceite e o fluxo manual do avaliador. Esta decisão inteira é **escolha nossa**, para cobrir o que o validador não vê. O validador não cobre restart, estado expirado, trace-id no log, `tools/list` antes do primeiro `tools/call`, nem id do retry diferente do inicial. Os protótipos mostraram que ele aprova tanto a sala errada após restart quanto o id repetido.

**Options:**

### Option A: Só testes de ponta a ponta com processos reais
- `pytest` sobe os dois processos em portas livres e fala HTTP com eles.
- **Pros:** cobre todas as lacunas como o avaliador as vê, inclusive restart e log.
- **Cons:** mais lento, e uma falha em regra de política é mais difícil de localizar.

### Option B: Duas camadas, unidade para regras e processos reais para protocolo
- Testes rápidos cobrem janela, duração, intervalo, sobreposição e ordem das alternativas. Um conjunto pequeno com processos reais cobre as lacunas do validador.
- **Pros:** retorno rápido nas regras e prova real onde há risco. As bordas, como terminar exatamente às 20:00, ficam baratas de testar.
- **Cons:** duas formas de teste para manter, e as regras precisam ficar em funções separadas da tool.

### Option C: Testes em memória, com o servidor no mesmo processo
- O cliente MCP se conecta direto ao objeto servidor, sem HTTP.
- **Pros:** muito rápido e sem gerenciar portas.
- **Cons:** não prova restart, status HTTP, headers nem stderr, que são justamente as lacunas do validador.

**Recommendation:** Option B — `pytest` em duas camadas, porque os defeitos encontrados nos protótipos só aparecem com processos reais, e as bordas da política não precisam deles. O teste de estado expirado deve controlar o relógio ou o TTL só no teste, para a configuração normal nunca sair da faixa de 5 a 30 minutos. O validador roda como verificação final, com os processos recém-iniciados.

**Decision:** B — duas camadas, unidade para regras e processos reais para protocolo
**Libraries:** pytest

---

## Decisions Summary

| ID | Scope | Decision | Recommendation | Choice |
|----|-------|----------|---------------|--------|
| TD-01 | Backend | Linguagem e SDK MCP | A: Python 3.12 com `mcp` 2.4.1 | A — Python 3.12 com `mcp` 2.4.1 nos dois processos |
| TD-02 | Backend | Camada A2A | B: camada própria sobre Starlette | B — camada própria sobre Starlette |
| TD-03 | Backend | Estilo do MRTR no servidor | B: `InputRequiredResult` manual com estado selado | B — `InputRequiredResult` manual com pedido e alternativas selados |
| TD-04 | Backend | Proteção, expiração e chave do requestState | A: proteção do SDK, TTL de 15 minutos | A — `RequestStateSecurity` do SDK com TTL de 15 minutos |
| TD-05 | Backend | Tasks e estado pausado | B: registro único por Task, em memória | B — registro interno único por Task, em memória |
| TD-06 | Backend | Testes além do validador (extra) | B: unidade para regras, processos reais para protocolo | B — duas camadas, unidade para regras e processos reais para protocolo |
