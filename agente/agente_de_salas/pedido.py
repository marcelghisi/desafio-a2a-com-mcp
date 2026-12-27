"""Leitura dos dois textos de formato fixo. Só separa os campos: regra de sala é do servidor MCP."""

import re

FORMATO_DO_PEDIDO = "reservar sala=<id> inicio=<iso8601> fim=<iso8601> responsavel=<nome>"
RECUSAR = "recusar"

PEDIDO = re.compile(
    r"reservar sala=(?P<sala>\S+) inicio=(?P<inicio>\S+) fim=(?P<fim>\S+)"
    # why: o nome pode ter espaços, mas não pode engolir um campo repetido.
    r" responsavel=(?P<responsavel>(?!.* (?:sala|inicio|fim|responsavel)=)\S.*)"
)
ESCOLHA = re.compile(r"escolha=(?P<valor>\S+)")


def ler_pedido(texto: str) -> dict[str, str] | None:
    campos = PEDIDO.fullmatch(texto.strip())
    return campos.groupdict() if campos else None


def ler_escolha(texto: str) -> str | None:
    escolha = ESCOLHA.fullmatch(texto.strip())
    return escolha["valor"] if escolha else None
