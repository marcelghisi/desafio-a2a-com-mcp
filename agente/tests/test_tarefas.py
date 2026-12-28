import json
from collections.abc import Callable

import pytest

from agente_de_salas.host_mcp import Pausada
from agente_de_salas.tarefas import Estado, RegistroDeTask, Tarefas, TransicaoInvalida

MENSAGEM = {"messageId": "msg-1", "role": "ROLE_USER", "parts": [{"text": "reservar ..."}]}
PAUSA = Pausada("chave-interna", ["sala-fusca"], {"responsavel": "nome-interno"}, "estado-selado")
Acao = Callable[[RegistroDeTask], None]
ENCERRAR: list[Acao] = [
    lambda t: t.concluir("ok", {"reserva": "res-0003"}),
    lambda t: t.cancelar("recusada"),
    lambda t: t.falhar("erro"),
]
TODAS: list[Acao] = [*ENCERRAR, lambda t: t.trabalhar(), lambda t: t.pausar(PAUSA, "alternativas: a")]


def nova() -> RegistroDeTask:
    return Tarefas().abrir(MENSAGEM, "trace-interno")


def trabalhando() -> RegistroDeTask:
    tarefa = nova()
    tarefa.trabalhar()
    return tarefa


def test_task_nova_comeca_em_submitted_com_ids_proprios():
    tarefas = Tarefas()
    a, b = tarefas.abrir(MENSAGEM, None), tarefas.abrir(MENSAGEM, None)

    assert a.estado is Estado.SUBMITTED
    assert len({a.id, b.id, a.context_id, b.context_id}) == 4
    assert tarefas.buscar(a.id) is a
    assert tarefas.buscar("task-outra") is None


@pytest.mark.parametrize("encerrar", ENCERRAR)
@pytest.mark.parametrize("acao", TODAS)
def test_estado_terminal_e_definitivo(encerrar: Acao, acao: Acao):
    tarefa = trabalhando()
    encerrar(tarefa)
    antes = json.dumps(tarefa.publica())

    with pytest.raises(TransicaoInvalida):
        acao(tarefa)

    assert tarefa.terminal
    assert json.dumps(tarefa.publica()) == antes


@pytest.mark.parametrize("encerrar", ENCERRAR)
def test_so_termina_depois_de_trabalhar(encerrar: Acao):
    with pytest.raises(TransicaoInvalida):
        encerrar(nova())


def test_pausa_retoma_e_termina_com_historico_em_ordem():
    tarefa = trabalhando()
    tarefa.pausar(PAUSA, "alternativas: sala-fusca")
    tarefa.receber({**MENSAGEM, "messageId": "msg-2"})
    tarefa.trabalhar()
    assert tarefa.pausa is PAUSA
    tarefa.concluir("Reserva res-0003 confirmada na sala-fusca.", {"reserva": "res-0003"})

    publica = tarefa.publica()
    assert publica["status"]["state"] == "TASK_STATE_COMPLETED"
    assert [item["role"] for item in publica["history"]] == ["ROLE_USER", "ROLE_AGENT", "ROLE_USER", "ROLE_AGENT"]
    assert publica["history"][-1] == publica["status"]["message"]
    assert publica["history"][-1]["taskId"] == tarefa.id
    [artifact] = publica["artifacts"]
    assert artifact["name"] == "reserva"
    assert json.loads(artifact["parts"][0]["text"]) == {"reserva": "res-0003"}
    assert tarefa.pausa is None


def test_visao_publica_da_pausa_nao_tem_dado_interno():
    tarefa = trabalhando()
    tarefa.politica = "politica-interna"
    tarefa.pausar(PAUSA, "alternativas: sala-fusca")

    publica = tarefa.publica()

    assert set(publica) == {"id", "contextId", "status", "history", "artifacts"}
    texto = json.dumps(publica)
    for interno in ("estado-selado", "chave-interna", "nome-interno", "trace-interno", "politica-interna"):
        assert interno not in texto
    assert publica["status"]["message"]["parts"] == [{"text": "alternativas: sala-fusca"}]


def test_visao_publica_nao_muda_depois_de_montada():
    tarefa = trabalhando()
    antes = tarefa.publica()

    tarefa.falhar("erro")

    assert antes["status"] == {"state": "TASK_STATE_WORKING"}
    assert len(antes["history"]) == 1
