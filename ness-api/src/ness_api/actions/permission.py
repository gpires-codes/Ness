"""Quando uma ação precisa da permissão do usuário."""

from typing import Literal, get_args

# Do mais cauteloso ao mais livre. A pessoa escolhe nas Configurações.
Autonomy = Literal["ask", "balanced", "autonomous"]

# none: só mexe na própria Ness, como criar um lembrete.
# low: só lê, ou é fácil de desfazer.
# medium: dá para desfazer, mas com trabalho.
# high: não tem volta, ou alcança outras pessoas.
# blocked: nunca é executada.
Risk = Literal["none", "low", "medium", "high", "blocked"]

_ASKS: dict[Autonomy, tuple[Risk, ...]] = {
    "ask": ("low", "medium", "high"),
    "balanced": ("medium", "high"),
    "autonomous": ("high",),
}


def needs_permission(risk: Risk, autonomy: Autonomy) -> bool:
    return risk in _ASKS[autonomy]


def parse_autonomy(value: object) -> Autonomy:
    """Na dúvida, pergunta: um valor desconhecido não pode liberar nada."""
    return next((level for level in get_args(Autonomy) if level == value), "ask")
