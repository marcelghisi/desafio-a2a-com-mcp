# phase-01-a-ponte — Progress

**Status:** in_progress
**SIs:** 12/12 completed

### SI-01.1 — Preparar os dois projetos Python
- **Status:** completed
- **Tests:** no tests
- **Observations:**
  - O `.gitignore` já existia no starter; foi ampliado com `.env.*`, `*.pyc` e `.pytest_cache/`.
  - O clone limpo foi simulado com uma cópia dos arquivos versionáveis, porque nada deste passo está commitado.

### SI-01.2 — Subir o servidor MCP com listar_salas e a política
- **Status:** completed
- **Tests:** 16 passing
- **Observations:**
  - O servidor ainda sobe sem `REQUEST_STATE_SECRET`; a exigência da chave entra no SI-01.5, como previsto no plano.
  - O log é uma linha JSON por request. Corpo acima de 1 MiB ou que não é JSON gera a linha com `method` e `id` nulos.

### SI-01.3 — Aplicar a política em consultar_disponibilidade
- **Status:** completed
- **Tests:** 33 passing
- **Observations:**
  - A data é validada antes das regras de sala: com data inválida e sala inexistente no mesmo pedido, sai o erro da data.
  - `Reservas.criar` e `buscar_alternativas` ainda não são usadas por nenhuma tool; entram no SI-01.4 e no SI-01.5.

### SI-01.4 — Reservar sala em intervalo livre
- **Status:** completed
- **Tests:** 8 passing, mais os 8 de `test_consultar.py` rodados de novo
- **Observations:**
  - Conflito devolve o erro provisório `Sala ocupada no intervalo`, que não está no enunciado; o SI-01.5 precisa trocá-lo pela pausa.
  - `reservar_sala` é `async` e sem `await` entre a checagem e a gravação, porque o SDK roda tools síncronas em threads.

### SI-01.5 — Pausar a reserva em conflito com input_required
- **Status:** completed
- **Tests:** 10 passing, mais os 8 de `test_reservar.py` rodados de novo
- **Observations:**
  - O erro provisório do SI-01.4 foi removido.
  - Sem alternativas, o erro de execução sai mesmo para cliente sem elicitation, porque nesse caso não há pergunta a fazer.
  - Até o SI-01.6, um retry com `inputResponses` é tratado como pedido novo e pausa outra vez.

### SI-01.6 — Concluir a reserva no retry
- **Status:** completed
- **Tests:** 24 passing; os outros 67 do `servidor-mcp` também passaram
- **Observations:**
  - O SDK recusa com `-32602` o retry com argumentos diferentes dos selados, antes de chegar à tool.
  - Limitação aceita: o mesmo `requestState` pode ser usado mais de uma vez dentro dos 15 minutos, com escolhas diferentes, e cada uso cria uma reserva. Impedir isso exigiria guardar estado entre a pausa e o retry, o que o enunciado proíbe. Citar no README (SI-01.12).
  - `main()` passou a aceitar o TTL como parâmetro, usado só pelo teste de expiração.

### SI-01.7 — Construir o agente como host MCP
- **Status:** completed
- **Tests:** 22 passing
- **Observations:**
  - `Client(keep_open_on_network_error=True)` é necessário: por padrão, uma falha de rede encerra o cliente do SDK.
  - O cache do cliente foi desligado, para que toda Task nova faça `tools/list` e `resources/read` de fato.
  - Os testes usam o Python de `servidor-mcp/.venv`, então as dependências dos dois projetos precisam estar instaladas.

### SI-01.8 — Modelar Tasks, estados e leitura do pedido
- **Status:** completed
- **Tests:** 44 passing
- **Observations:**
  - O nome em `responsavel` pode ter espaços; campo repetido ou fora de ordem conta como fora do formato (escolha nossa).
  - As Tasks ficam em memória sem limite nem expiração, como decidido em TD-05; somem quando o agente reinicia.

### SI-01.9 — Publicar o Agent Card e atender SendMessage e GetTask
- **Status:** completed
- **Tests:** 35 passing
- **Observations:**
  - Códigos `-32001`, `-32004` e `-32009` conferidos no texto da spec da A2A (seções 5.4 e 9.5).
  - A spec manda ler `A2A-Version` ausente como 0.3; o agente lê como 1.0, porque o validador e os exemplos não enviam o header. Citar no README (SI-01.12).
  - Mensagem sem `taskId` mas com `contextId` é recusada com `-32602`: cada Task abre o seu contexto (escolha nossa).
  - Provisório até o SI-01.10: conflito termina em `TASK_STATE_FAILED`, e mensagem para Task existente recebe sempre `-32004`.

### SI-01.10 — Costurar a ponte entre as duas pausas
- **Status:** completed
- **Tests:** 13 passing
- **Observations:**
  - Falha de conexão ou `requestState` expirado na continuação termina a Task em `TASK_STATE_FAILED`, como no Error Catalog; o cliente refaz o pedido.
  - Pontos para o README (SI-01.12): `_aplicar` em `ponte.py` transforma a pausa do MCP em pausa da Task; `HostMCP._responder` em `host_mcp.py` devolve o `requestState`.

### SI-01.11 — Aprovar no validador e cobrir o fluxo do avaliador
- **Status:** completed
- **Tests:** 13 passing
- **Observations:**
  - Validador oficial: 36 de 36 e código de saída 0, sem nenhuma correção no código dos passos anteriores.
  - O validador precisa de processos recém-iniciados: as reservas de uma execução mudam a seguinte. Citar no README (SI-01.12).

### SI-01.12 — Escrever o README e conferir em clone limpo
- **Status:** completed
- **Tests:** no tests
- **Observations:**
  - Comandos do README seguidos em um clone limpo do repositório local: validador com 36 de 36 e código 0, e as duas suítes completas passando (91 no `servidor-mcp`, 127 no `agente`).
  - Falta repetir a partir do fork no GitHub, depois do push.
