import json
from typing import Any

import pytest
from conftest import AgenteReal

MENSAGEM = {"messageId": "msg-1", "role": "ROLE_USER", "parts": [{"text": "oi"}]}


def sem(campo: str) -> dict[str, Any]:
    return {chave: valor for chave, valor in MENSAGEM.items() if chave != campo}


def codigo(resposta: dict[str, Any]) -> int:
    assert resposta["jsonrpc"] == "2.0"
    assert "result" not in resposta
    assert resposta["error"]["message"]
    return resposta["error"]["code"]


def test_corpo_que_nao_e_json(agente: AgenteReal):
    resposta = agente.postar(b"isto nao e json")

    assert codigo(resposta) == -32700
    assert resposta["id"] is None


@pytest.mark.parametrize(
    "pedido",
    [
        [],
        "texto",
        {"jsonrpc": "2.0", "method": "GetTask", "params": {"id": "x"}},
        {"jsonrpc": "2.0", "id": True, "method": "GetTask"},
        {"id": 1, "method": "GetTask"},
        {"jsonrpc": "2.0", "id": 1},
    ],
)
def test_json_que_nao_e_request(agente: AgenteReal, pedido: Any):
    assert codigo(agente.postar(json.dumps(pedido).encode())) == -32600


def test_metodo_inexistente(agente: AgenteReal):
    assert codigo(agente.rpc("CancelTask", {"id": "x"})) == -32601


@pytest.mark.parametrize(
    "metodo, params",
    [
        ("SendMessage", {}),
        ("SendMessage", []),
        ("SendMessage", {"message": sem("messageId")}),
        ("SendMessage", {"message": sem("role")}),
        ("SendMessage", {"message": {**MENSAGEM, "role": "ROLE_AGENT"}}),
        ("SendMessage", {"message": sem("parts")}),
        ("SendMessage", {"message": {**MENSAGEM, "parts": []}}),
        ("SendMessage", {"message": {**MENSAGEM, "parts": [{"data": {}}]}}),
        ("SendMessage", {"message": {**MENSAGEM, "taskId": 5}}),
        ("SendMessage", {"message": {**MENSAGEM, "contextId": "ctx-do-cliente"}}),
        ("GetTask", {}),
        ("GetTask", {"id": 5}),
    ],
)
def test_params_invalidos(agente: AgenteReal, metodo: str, params: Any):
    assert codigo(agente.rpc(metodo, params)) == -32602


def test_task_desconhecida(agente: AgenteReal):
    assert codigo(agente.rpc("GetTask", {"id": "task-x"})) == -32001
    assert codigo(agente.enviar("oi", task_id="task-x")) == -32001


def test_task_terminal_recusa_mensagem_e_nao_muda(agente: AgenteReal):
    tarefa = agente.enviar("oi")["result"]["task"]
    assert tarefa["status"]["state"] == "TASK_STATE_FAILED"

    assert codigo(agente.enviar("oi de novo", task_id=tarefa["id"])) == -32004
    assert codigo(agente.enviar("oi", task_id=tarefa["id"], contextId="ctx-outro")) == -32602
    assert agente.rpc("GetTask", {"id": tarefa["id"]})["result"]["task"] == tarefa


@pytest.mark.parametrize("versao", ["0.3", "2.0"])
def test_versao_nao_suportada(agente: AgenteReal, versao: str):
    assert codigo(agente.enviar("oi", headers={"A2A-Version": versao})) == -32009


def test_caractere_invalido_no_texto_nao_derruba_a_resposta(agente: AgenteReal):
    tarefa = agente.enviar("oi \ud800")["result"]["task"]

    assert tarefa["status"]["state"] == "TASK_STATE_FAILED"
