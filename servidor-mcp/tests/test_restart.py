import secrets
from pathlib import Path

from apoio import DE_GARAGEM, aceitar, opcoes, pausar, reservar, responder
from conftest import subir_servidor

DE_PORAO = {**DE_GARAGEM, "sala": "sala-porao"}


def test_retry_depois_do_restart_com_conflito_dos_dados(tmp_path: Path):
    segredo = secrets.token_hex(32)
    with subir_servidor(tmp_path, segredo) as antes:
        pausa = pausar(antes, DE_GARAGEM)

    with subir_servidor(tmp_path, segredo) as depois:
        resultado = responder(depois, DE_GARAGEM, pausa, aceitar("sala-fusca")).corpo["result"]

    assert resultado["structuredContent"]["reservado"] is True
    assert resultado["structuredContent"]["sala"] == "sala-fusca"


def test_retry_depois_do_restart_com_conflito_so_em_memoria(tmp_path: Path):
    segredo = secrets.token_hex(32)
    with subir_servidor(tmp_path, segredo) as antes:
        reservar(antes, DE_PORAO)
        pausa = pausar(antes, DE_PORAO)
        assert opcoes(pausa) == ["sala-fusca", "sala-mirante"]

    # invariant: a reserva que causou o conflito se perdeu, e mesmo assim vale a sala escolhida.
    with subir_servidor(tmp_path, segredo) as depois:
        resultado = responder(depois, DE_PORAO, pausa, aceitar("sala-mirante")).corpo["result"]

    assert resultado["structuredContent"]["sala"] == "sala-mirante"
    assert resultado["structuredContent"]["reserva"] == "res-0003"


def test_estado_de_outra_chave_e_recusado(tmp_path: Path):
    with subir_servidor(tmp_path, secrets.token_hex(32)) as antes:
        pausa = pausar(antes, DE_GARAGEM)

    with subir_servidor(tmp_path, secrets.token_hex(32)) as depois:
        resposta = responder(depois, DE_GARAGEM, pausa, aceitar("sala-fusca"))

    assert resposta.corpo["error"]["code"] == -32602
