import json
from pathlib import Path

from conftest import ServidorMCP, gravar, subir_agente


def pedido(sala: str, inicio: str, fim: str, responsavel: str) -> str:
    return (
        f"reservar sala={sala} inicio=2026-11-03T{inicio}:00-03:00 fim=2026-11-03T{fim}:00-03:00"
        f" responsavel={responsavel}"
    )


def test_duas_pausas_simultaneas_sem_troca_nem_vazamento(tmp_path: Path, servidor_mcp: ServidorMCP):
    with gravar(servidor_mcp.url) as gravacao, subir_agente(tmp_path, gravacao.url) as agente:
        respostas = [
            agente.enviar(pedido("sala-garagem", "14:00", "15:00", "Marty")),
            agente.enviar(pedido("sala-fusca", "16:00", "17:00", "Lorraine")),
        ]
        a, b = (resposta["result"]["task"]["id"] for resposta in respostas)
        # why: responder na ordem inversa exporia uma pausa guardada fora da sua Task.
        respostas.append(agente.enviar("escolha=sala-mirante", task_id=b))
        respostas.append(agente.enviar("escolha=sala-mirante", task_id=a))
        respostas.extend(agente.rpc("GetTask", {"id": id}) for id in (a, b))
        log_do_agente = agente.arquivo_stderr.read_text(encoding="utf-8")

    reservas = {
        resposta["result"]["task"]["id"]: json.loads(
            resposta["result"]["task"]["artifacts"][0]["parts"][0]["text"]
        )
        for resposta in respostas[4:]
    }
    assert (reservas[a]["responsavel"], reservas[a]["inicio"]) == ("Marty", "2026-11-03T14:00:00-03:00")
    assert (reservas[b]["responsavel"], reservas[b]["inicio"]) == ("Lorraine", "2026-11-03T16:00:00-03:00")
    assert reservas[a]["reserva"] != reservas[b]["reserva"]

    params = [item["corpo"].get("params", {}) for item in gravacao.requests]
    estados = {item["requestState"] for item in params if "requestState" in item}
    # why: compara fora do assert, para uma falha não imprimir os estados.
    quantidade = len(estados)
    assert quantidade == 2
    publico = json.dumps(respostas) + log_do_agente
    vazou = any(estado in publico or estado[:40] in publico for estado in estados)
    assert not vazou
