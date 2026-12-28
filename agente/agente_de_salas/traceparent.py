"""Propagação do trace-id recebido, no formato W3C Trace Context."""

import re
import secrets

FORMATO = re.compile(r"(?!ff)[0-9a-f]{2}-(?P<trace>[0-9a-f]{32})-(?P<span>[0-9a-f]{16})-(?P<flags>[0-9a-f]{2})")


def derivar(recebido: str | None) -> str | None:
    """Mantém o trace-id e gera um span-id novo. Valor malformado é ignorado, como manda a W3C."""
    partes = FORMATO.fullmatch(recebido or "")
    if partes is None or not partes["trace"].strip("0") or not partes["span"].strip("0"):
        return None
    return f"00-{partes['trace']}-{secrets.token_hex(8)}-{partes['flags']}"
