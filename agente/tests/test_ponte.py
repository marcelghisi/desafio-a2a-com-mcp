import json
from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from conftest import AgenteReal, ServidorMCP

PAUSA = "alternativas: sala-fusca, sala-mirante"


def pedir(sala: str) -> str:
    return (
        f"reservar sala={sala} inicio=2026-11-03T14:00:00-03:00 fim=2026-11-03T15:00:00-03:00 responsavel=Marty"
    )


def tarefa_de(resposta: dict[str, Any]) -> dict[str, Any]:
    return resposta["result"]["task"]


def situacao(tarefa: dict[str, Any]) -> tuple[str, str]:
    return tarefa["status"]["state"], tarefa["status"]["message"]["parts"][0]["text"]


def reserva_de(tarefa: dict[str, Any]) -> dict[str, Any]:
    [artifact] = tarefa["artifacts"]
    return json.loads(artifact["parts"][0]["text"])


def chamadas(servidor: ServidorMCP) -> list[dict[str, Any]]:
    return [item for item in servidor.requests_no_log() if item["method"] == "tools/call"]


@pytest.fixture
def pausada(agente: AgenteReal) -> dict[str, Any]:
    tarefa = tarefa_de(agente.enviar(pedir("sala-garagem")))
    assert situacao(tarefa) == ("TASK_STATE_INPUT_REQUIRED", PAUSA)
    return tarefa


def test_conflito_pausa_a_task_com_a_linha_exata(agente: AgenteReal, pausada: dict[str, Any]):
    assert pausada["status"]["message"]["parts"] == [{"text": PAUSA}]
    assert pausada["artifacts"] == []
    assert tarefa_de(agente.rpc("GetTask", {"id": pausada["id"]})) == pausada


def test_escolha_conclui_na_sala_escolhida(agente: AgenteReal, servidor_mcp: ServidorMCP, pausada: dict[str, Any]):
    tarefa = tarefa_de(agente.enviar("escolha=sala-mirante", task_id=pausada["id"]))

    assert situacao(tarefa) == ("TASK_STATE_COMPLETED", "Reserva res-0003 confirmada na sala-mirante.")
    assert (tarefa["id"], tarefa["contextId"]) == (pausada["id"], pausada["contextId"])
    assert reserva_de(tarefa) == {
        "reserva": "res-0003",
        "sala": "sala-mirante",
        "inicio": "2026-11-03T14:00:00-03:00",
        "fim": "2026-11-03T15:00:00-03:00",
        "responsavel": "Marty",
        "politica": "2026-11-01",
    }
    assert [item["parts"][0]["text"] for item in tarefa["history"]] == [
        pedir("sala-garagem"),
        PAUSA,
        "escolha=sala-mirante",
        "Reserva res-0003 confirmada na sala-mirante.",
    ]
    inicial, retry = chamadas(servidor_mcp)
    assert inicial["id"] != retry["id"]


def test_recusa_cancela_sem_reservar(agente: AgenteReal, pausada: dict[str, Any]):
    tarefa = tarefa_de(agente.enviar("escolha=recusar", task_id=pausada["id"]))

    assert situacao(tarefa) == ("TASK_STATE_CANCELED", "Reserva recusada.")
    assert tarefa["artifacts"] == []
    assert agente.enviar("escolha=sala-mirante", task_id=pausada["id"])["error"]["code"] == -32004
    # why: o próximo id livre mostra que a recusa não criou reserva.
    assert reserva_de(tarefa_de(agente.enviar(pedir("sala-mirante"))))["reserva"] == "res-0003"


@pytest.mark.parametrize("texto", ["escolha=sala-aquario", "escolha=sala-garagem", "escolha=", "sala-mirante"])
def test_escolha_invalida_repete_a_lista_sem_chamar_o_mcp(
    agente: AgenteReal, servidor_mcp: ServidorMCP, pausada: dict[str, Any], texto: str
):
    antes = servidor_mcp.requests_no_log()

    tarefa = tarefa_de(agente.enviar(texto, task_id=pausada["id"]))

    assert situacao(tarefa) == ("TASK_STATE_INPUT_REQUIRED", PAUSA)
    assert servidor_mcp.requests_no_log() == antes
    concluida = tarefa_de(agente.enviar("escolha=sala-fusca", task_id=pausada["id"]))
    assert reserva_de(concluida)["sala"] == "sala-fusca"


def test_sala_ocupada_durante_a_pausa_gera_nova_lista(agente: AgenteReal, pausada: dict[str, Any]):
    assert reserva_de(tarefa_de(agente.enviar(pedir("sala-mirante"))))["reserva"] == "res-0003"

    repausada = tarefa_de(agente.enviar("escolha=sala-mirante", task_id=pausada["id"]))
    assert situacao(repausada) == ("TASK_STATE_INPUT_REQUIRED", "alternativas: sala-fusca")

    tarefa = tarefa_de(agente.enviar("escolha=sala-fusca", task_id=pausada["id"]))
    assert reserva_de(tarefa)["sala"] == "sala-fusca"


def test_continuacoes_simultaneas_criam_uma_so_reserva(agente: AgenteReal, pausada: dict[str, Any]):
    with ThreadPoolExecutor(2) as executor:
        envios = [
            executor.submit(agente.enviar, f"escolha={sala}", task_id=pausada["id"])
            for sala in ("sala-fusca", "sala-mirante")
        ]
        respostas = [envio.result() for envio in envios]

    [concluida] = [resposta for resposta in respostas if "result" in resposta]
    [recusada] = [resposta for resposta in respostas if "error" in resposta]
    assert reserva_de(tarefa_de(concluida))["reserva"] == "res-0003"
    assert recusada["error"]["code"] == -32004
    assert tarefa_de(agente.rpc("GetTask", {"id": pausada["id"]})) == tarefa_de(concluida)
    assert reserva_de(tarefa_de(agente.enviar(pedir("sala-porao"))))["reserva"] == "res-0004"


@pytest.mark.parametrize("na_continuacao, esperado", [(None, "a" * 32), ("malformado", "a" * 32), ("b" * 32, "b" * 32)])
def test_trace_da_continuacao(
    agente: AgenteReal, servidor_mcp: ServidorMCP, na_continuacao: str | None, esperado: str
):
    def header(trace: str) -> dict[str, str]:
        return {"traceparent": f"00-{trace}-00f067aa0ba902b7-01"}

    tarefa = tarefa_de(agente.enviar(pedir("sala-garagem"), headers=header("a" * 32)))
    agente.enviar(
        "escolha=sala-mirante", task_id=tarefa["id"], headers=header(na_continuacao) if na_continuacao else None
    )

    assert chamadas(servidor_mcp)[-1]["traceparent"].split("-")[1] == esperado
