import json
from pathlib import Path

import pytest
from conftest import AgenteReal, ServidorMCP, porta_livre, subir_agente

LIVRE = "reservar sala=sala-aquario inicio=2026-11-03T14:00:00-03:00 fim=2026-11-03T15:00:00-03:00 responsavel=Doc Brown"


def test_sala_livre_conclui_com_o_artifact(agente: AgenteReal):
    tarefa = agente.enviar(LIVRE)["result"]["task"]

    assert tarefa["status"]["state"] == "TASK_STATE_COMPLETED"
    assert tarefa["status"]["message"]["parts"] == [{"text": "Reserva res-0003 confirmada na sala-aquario."}]
    assert [item["role"] for item in tarefa["history"]] == ["ROLE_USER", "ROLE_AGENT"]
    assert tarefa["history"][0]["parts"] == [{"text": LIVRE}]
    [artifact] = tarefa["artifacts"]
    assert artifact["name"] == "reserva"
    assert json.loads(artifact["parts"][0]["text"]) == {
        "reserva": "res-0003",
        "sala": "sala-aquario",
        "inicio": "2026-11-03T14:00:00-03:00",
        "fim": "2026-11-03T15:00:00-03:00",
        "responsavel": "Doc Brown",
        "politica": "2026-11-01",
    }


def test_get_task_devolve_a_mesma_task(agente: AgenteReal):
    enviada = agente.enviar(LIVRE)["result"]

    assert agente.rpc("GetTask", {"id": enviada["task"]["id"]})["result"] == enviada


def test_cada_pedido_abre_uma_task_com_contexto_proprio(agente: AgenteReal):
    a, b = (agente.enviar("oi")["result"]["task"] for _ in range(2))

    assert len({a["id"], b["id"], a["contextId"], b["contextId"]}) == 4


def test_sala_inexistente_falha_com_a_mensagem_da_tool(agente: AgenteReal):
    tarefa = agente.enviar(LIVRE.replace("sala-aquario", "sala-inexistente"))["result"]["task"]

    assert tarefa["status"]["state"] == "TASK_STATE_FAILED"
    assert tarefa["status"]["message"]["parts"][0]["text"].endswith("Sala inexistente: sala-inexistente")
    assert tarefa["history"][-1] == tarefa["status"]["message"]
    assert tarefa["artifacts"] == []


def test_texto_fora_do_formato_falha_sem_chamar_o_mcp(agente: AgenteReal, servidor_mcp: ServidorMCP):
    tarefa = agente.enviar("quero uma sala amanha")["result"]["task"]

    assert tarefa["status"]["state"] == "TASK_STATE_FAILED"
    assert tarefa["status"]["message"]["parts"] == [
        {
            "text": "Pedido fora do formato: use reservar sala=<id> inicio=<iso8601> fim=<iso8601>"
            " responsavel=<nome>"
        }
    ]
    assert servidor_mcp.requests_no_log() == []


@pytest.mark.parametrize("versao", [{}, {"A2A-Version": "1.0"}])
def test_versao_ausente_ou_1_0_e_atendida(agente: AgenteReal, versao: dict[str, str]):
    assert agente.enviar(LIVRE, headers=versao)["result"]["task"]["status"]["state"] == "TASK_STATE_COMPLETED"


def test_traceparent_do_header_chega_a_todos_os_requests_mcp(agente: AgenteReal, servidor_mcp: ServidorMCP):
    trace = "4bf92f3577b34da6a3ce929d0e0e4736"

    agente.enviar(LIVRE, headers={"traceparent": f"00-{trace}-00f067aa0ba902b7-01"})

    log = servidor_mcp.requests_no_log()
    assert len(log) == 3
    assert all(item["traceparent"].split("-")[1] == trace for item in log)


def test_servidor_mcp_fora_do_ar_termina_em_failed_sem_detalhe(tmp_path: Path):
    porta = porta_livre()
    with subir_agente(tmp_path, f"http://127.0.0.1:{porta}/mcp") as agente:
        tarefa = agente.enviar(LIVRE)["result"]["task"]

    assert tarefa["status"]["state"] == "TASK_STATE_FAILED"
    assert tarefa["status"]["message"]["parts"] == [{"text": "Falha ao falar com o servidor MCP"}]
    assert str(porta) not in json.dumps(tarefa["status"])
