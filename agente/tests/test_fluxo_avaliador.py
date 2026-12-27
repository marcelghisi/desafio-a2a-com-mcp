"""Passos 5 a 13 do fluxo do avaliador, com os corpos de exemplos/wire/."""

import json
import secrets
import string
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from conftest import AgenteReal, ServidorMCP, porta_livre, subir_agente, subir_servidor_mcp

WIRE = Path(__file__).resolve().parents[2] / "exemplos" / "wire"
TRACE_DO_EXEMPLO = "4bf92f3577b34da6a3ce929d0e0e4736"
ALTERNATIVAS = "alternativas: sala-fusca, sala-mirante"


def exemplo(nome: str) -> dict[str, Any]:
    return json.loads((WIRE / nome).read_text(encoding="utf-8"))["request"]


def postar(url: str, pedido: dict[str, Any]) -> tuple[int, dict[str, Any]]:
    corpo = json.dumps(pedido["body"]).encode()
    request = urllib.request.Request(url, data=corpo, headers=pedido["headers"], method="POST")
    try:
        with urllib.request.urlopen(request, timeout=20) as resposta:
            return resposta.status, json.loads(resposta.read())
    except urllib.error.HTTPError as erro:
        return erro.code, json.loads(erro.read())


def abrir(agente: AgenteReal, sala: str = "sala-garagem") -> dict[str, Any]:
    pedido = exemplo("08-a2a-send-message.json")
    [parte] = pedido["body"]["params"]["message"]["parts"]
    parte["text"] = parte["text"].replace("sala-garagem", sala)
    return tarefa_de(postar(f"{agente.base}/a2a", pedido))


def continuar(agente: AgenteReal, task_id: str, texto: str) -> dict[str, Any]:
    pedido = exemplo("10-a2a-send-message-continuacao.json")
    mensagem = pedido["body"]["params"]["message"]
    mensagem["taskId"] = task_id
    mensagem["parts"] = [{"text": texto}]
    return tarefa_de(postar(f"{agente.base}/a2a", pedido))


def consultar(agente: AgenteReal, task_id: str) -> dict[str, Any]:
    pedido = exemplo("09-a2a-get-task-input-required.json")
    pedido["body"]["params"]["id"] = task_id
    return tarefa_de(postar(f"{agente.base}/a2a", pedido))


def tarefa_de(resposta: tuple[int, dict[str, Any]]) -> dict[str, Any]:
    status, corpo = resposta
    assert status == 200
    return corpo["result"]["task"]


def situacao(tarefa: dict[str, Any]) -> tuple[str, str]:
    return tarefa["status"]["state"], tarefa["status"]["message"]["parts"][0]["text"]


def pausar_no_mcp(servidor: ServidorMCP) -> dict[str, Any]:
    status, corpo = postar(servidor.url, exemplo("03-tools-call-conflito-input-required.json"))
    assert status == 200
    assert corpo["result"]["resultType"] == "input_required"
    return corpo["result"]


def montar_retry(pausa: dict[str, Any], sala: str) -> dict[str, Any]:
    pedido = exemplo("04-tools-call-retry.json")
    [chave] = pausa["inputRequests"]
    params = pedido["body"]["params"]
    params["inputResponses"] = {chave: {"action": "accept", "content": {"sala": sala}}}
    params["requestState"] = pausa["requestState"]
    return pedido


def test_passos_5_a_8_pausa_escolha_e_log(agente: AgenteReal, servidor_mcp: ServidorMCP):
    pausada = abrir(agente)
    assert situacao(pausada) == ("TASK_STATE_INPUT_REQUIRED", ALTERNATIVAS)
    continuar(agente, pausada["id"], "escolha=sala-mirante")

    tarefa = consultar(agente, pausada["id"])
    assert tarefa["status"]["state"] == "TASK_STATE_COMPLETED"
    [artifact] = tarefa["artifacts"]
    reserva = json.loads(artifact["parts"][0]["text"])
    assert artifact["name"] == "reserva"
    assert (reserva["sala"], reserva["politica"]) == ("sala-mirante", "2026-11-01")

    log = servidor_mcp.requests_no_log()
    assert [item["method"] for item in log] == ["tools/list", "resources/read", "tools/call", "tools/call"]
    assert log[2]["id"] != log[3]["id"]
    assert {item["traceparent"].split("-")[1] for item in log} == {TRACE_DO_EXEMPLO}


def test_passo_9_recusa(agente: AgenteReal):
    pausada = abrir(agente)

    continuar(agente, pausada["id"], "escolha=recusar")

    assert consultar(agente, pausada["id"])["status"]["state"] == "TASK_STATE_CANCELED"


def test_passo_10_sala_inexistente(agente: AgenteReal):
    tarefa = abrir(agente, "sala-inexistente")

    assert tarefa["status"]["state"] == "TASK_STATE_FAILED"
    textos = [parte["text"] for mensagem in tarefa["history"] for parte in mensagem["parts"]]
    assert any("Sala inexistente: sala-inexistente" in texto for texto in textos)


def test_passo_11_um_caractere_trocado(servidor_mcp: ServidorMCP):
    pausa = pausar_no_mcp(servidor_mcp)
    estado = pausa["requestState"]
    trocas = {(posicao, "A" if estado[posicao] != "A" else "B") for posicao in (0, len(estado) // 2)}
    # why: em base64, trocar o último caractere pode não mudar os bytes. Por isso, todas as trocas dele.
    ultimo = len(estado) - 1
    trocas |= {(ultimo, c) for c in f"{string.ascii_letters}{string.digits}-_" if c != estado[ultimo]}

    aceitas = []
    for posicao, caractere in sorted(trocas):
        pedido = montar_retry(pausa, "sala-mirante")
        pedido["body"]["params"]["requestState"] = estado[:posicao] + caractere + estado[posicao + 1 :]
        _, corpo = postar(servidor_mcp.url, pedido)
        if corpo.get("error", {}).get("code") != -32602:
            aceitas.append(posicao)

    assert aceitas == []


def test_passo_12_restart_do_mcp_com_retry_direto(tmp_path: Path):
    porta, segredo = porta_livre(), secrets.token_hex(32)
    with subir_servidor_mcp(tmp_path, porta, segredo) as servidor:
        pausa = pausar_no_mcp(servidor)

    with subir_servidor_mcp(tmp_path, porta, segredo) as servidor:
        status, corpo = postar(servidor.url, montar_retry(pausa, "sala-mirante"))

    assert status == 200
    reserva = corpo["result"]["structuredContent"]
    assert (reserva["reservado"], reserva["sala"]) == (True, "sala-mirante")


def test_restart_do_mcp_durante_a_pausa_da_task(tmp_path: Path):
    porta, segredo = porta_livre(), secrets.token_hex(32)
    with subir_agente(tmp_path, f"http://127.0.0.1:{porta}/mcp") as agente:
        with subir_servidor_mcp(tmp_path, porta, segredo):
            pausada = abrir(agente)
        with subir_servidor_mcp(tmp_path, porta, segredo):
            tarefa = continuar(agente, pausada["id"], "escolha=sala-mirante")

    assert situacao(tarefa) == ("TASK_STATE_COMPLETED", "Reserva res-0003 confirmada na sala-mirante.")


def test_passo_13_sem_elicitation(servidor_mcp: ServidorMCP):
    status, corpo = postar(servidor_mcp.url, exemplo("06-erro-32021-sem-elicitation.json"))

    assert (status, corpo["error"]["code"]) == (400, -32021)


def test_mesmo_pedido_duas_vezes_produz_a_mesma_pausa(agente: AgenteReal):
    primeira, segunda = abrir(agente), abrir(agente)

    assert primeira["id"] != segunda["id"]
    assert primeira["status"]["message"]["parts"] == segunda["status"]["message"]["parts"] == [{"text": ALTERNATIVAS}]
