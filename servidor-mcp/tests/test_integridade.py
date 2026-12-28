import secrets
import time
from pathlib import Path

import pytest
from apoio import DE_GARAGEM, aceitar, pausar, proximo_id, responder
from conftest import ServidorReal, subir_servidor


@pytest.mark.parametrize("posicao", [0, 0.5, 1])
def test_um_caractere_trocado_invalida_o_estado(servidor: ServidorReal, posicao: float):
    pausa = pausar(servidor, DE_GARAGEM)
    estado = pausa["requestState"]
    indice = int(posicao * (len(estado) - 1))
    adulterado = estado[:indice] + ("A" if estado[indice] != "A" else "B") + estado[indice + 1 :]

    resposta = responder(servidor, DE_GARAGEM, pausa, aceitar("sala-fusca"), estado=adulterado)

    assert resposta.corpo["error"]["code"] == -32602
    assert proximo_id(servidor) == "res-0003"


@pytest.mark.parametrize(
    "troca",
    [
        {"sala": "sala-porao"},
        {"inicio": "2026-11-03T14:30:00-03:00"},
        {"fim": "2026-11-03T15:30:00-03:00"},
        {"responsavel": "Biff"},
    ],
)
def test_argumentos_trocados_nao_tomam_efeito(servidor: ServidorReal, troca: dict[str, str]):
    pausa = pausar(servidor, DE_GARAGEM)

    resposta = responder(servidor, {**DE_GARAGEM, **troca}, pausa, aceitar("sala-fusca"))

    assert resposta.corpo["error"]["code"] == -32602
    assert proximo_id(servidor) == "res-0003"


def test_estado_expira(tmp_path: Path):
    curto = ("-c", "from central_de_salas.__main__ import main; main(ttl_do_estado=2)")
    with subir_servidor(tmp_path, secrets.token_hex(32), curto) as servidor:
        pausa = pausar(servidor, DE_GARAGEM)
        no_prazo = responder(servidor, DE_GARAGEM, pausa, {"action": "decline"})
        time.sleep(3.5)
        vencido = responder(servidor, DE_GARAGEM, pausa, {"action": "decline"})

    assert no_prazo.corpo["result"]["structuredContent"]["reservado"] is False
    assert vencido.corpo["error"]["code"] == -32602


def test_validade_padrao_fica_entre_5_e_30_minutos():
    from central_de_salas.servidor import TTL_DO_ESTADO

    assert 5 * 60 <= TTL_DO_ESTADO <= 30 * 60
