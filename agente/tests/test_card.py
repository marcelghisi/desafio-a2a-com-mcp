import json
import urllib.request
from pathlib import Path
from typing import Any

from conftest import AgenteReal

EXEMPLO = Path(__file__).resolve().parents[2] / "exemplos" / "wire" / "07-a2a-agent-card.json"


def forma(valor: Any) -> Any:
    if isinstance(valor, dict):
        return {chave: forma(item) for chave, item in valor.items()}
    if isinstance(valor, list):
        return [forma(item) for item in valor]
    return type(valor).__name__


def test_card_tem_a_forma_do_exemplo(agente: AgenteReal):
    with urllib.request.urlopen(f"{agente.base}/.well-known/agent-card.json", timeout=10) as resposta:
        assert resposta.status == 200
        card = json.loads(resposta.read())

    esperado = json.loads(EXEMPLO.read_text(encoding="utf-8"))["response"]["body"]
    assert forma(card) == forma(esperado)
    assert card["supportedInterfaces"] == [
        {"url": f"{agente.base}/a2a", "protocolBinding": "JSONRPC", "protocolVersion": "1.0"}
    ]
    assert card["capabilities"] == esperado["capabilities"]
    assert card["skills"][0]["id"] == "reservar-sala"
