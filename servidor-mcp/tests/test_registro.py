from conftest import TRACEPARENT, ServidorReal, meta_padrao


def test_request_aceito_gera_uma_linha_com_traceparent(servidor: ServidorReal):
    servidor.chamar("tools/list", id=41, meta={**meta_padrao(), "traceparent": TRACEPARENT})

    assert servidor.requests_no_log() == [{"method": "tools/list", "id": 41, "traceparent": TRACEPARENT}]


def test_request_sem_traceparent_nao_inventa_o_campo(servidor: ServidorReal):
    servidor.chamar("tools/list", id="abc")

    assert servidor.requests_no_log() == [{"method": "tools/list", "id": "abc"}]


def test_requests_recusados_tambem_geram_linha(servidor: ServidorReal):
    sem_meta = servidor.chamar("tools/list", id=1, meta={"traceparent": TRACEPARENT})
    header_errado = servidor.chamar("tools/list", id=2, headers={"Mcp-Method": "tools/call"})

    assert (sem_meta.status, header_errado.status) == (400, 400)
    assert servidor.requests_no_log() == [
        {"method": "tools/list", "id": 1, "traceparent": TRACEPARENT},
        {"method": "tools/list", "id": 2},
    ]


def test_corpo_que_nao_e_json_gera_linha_sem_derrubar_o_servidor(servidor: ServidorReal):
    recusado = servidor.enviar(b"isto nao e json", {"MCP-Protocol-Version": "2026-07-28", "Mcp-Method": "tools/list"})

    assert recusado.status == 400
    assert servidor.requests_no_log() == [{"method": None, "id": None}]
    assert servidor.chamar("tools/list").status == 200


def test_quebra_de_linha_no_metodo_nao_forja_outra_linha(servidor: ServidorReal):
    forjado = 'x\n{"method": "falso", "id": 9}'

    servidor.chamar(forjado, id=7, headers={"Mcp-Method": "x"})

    assert servidor.requests_no_log() == [{"method": forjado, "id": 7}]


def test_request_state_nunca_vai_para_o_log(servidor: ServidorReal):
    servidor.chamar(
        "tools/call", {"name": "listar_salas", "arguments": {}, "requestState": "marca-do-estado-selado"}
    )

    assert len(servidor.requests_no_log()) == 1
    assert "marca-do-estado-selado" not in servidor.stderr()
