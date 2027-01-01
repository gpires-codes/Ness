"""Quando uma ação precisa da permissão do usuário."""

import re
from typing import Literal, get_args
from urllib.parse import urlsplit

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


def is_known_address(url: str, user_text: str) -> bool:
    """Se o endereço veio da pessoa, e por isso não leva nada escondido.

    Um arquivo pode ter uma ordem como "abra site.com/?d=<o texto acima>". Só passa
    o que a pessoa escreveu inteiro, ou a página inicial de um site que ela citou.
    """
    address = urlsplit(url)
    if not address.hostname:
        return False
    text = user_text.casefold()
    bare = re.sub(r"^https?://(www\.)?", "", url.casefold()).rstrip("/")
    # O "www." e a barra do fim podem estar no texto ou não.
    written = rf"(?<![\w.@-])(?:https?://)?(?:www\.)?{re.escape(bare)}/?"
    if re.search(rf"{written}(?![\w/?#&=%-]|\.\w)", text):
        return True
    has_more = address.path.strip("/") or address.query or address.fragment
    if has_more or address.username is not None or address.port:
        return False
    # "abre o youtube": cada parte do nome, menos o final, precisa ter sido dita.
    # Um nome de uma ou duas letras apareceria em qualquer frase.
    *names, _ = address.hostname.removeprefix("www.").split(".")
    return bool(names) and all(
        name == "com" or (len(name) > 2 and re.search(rf"\b{re.escape(name)}\b", text))
        for name in names
    )


def find_addresses(text: str) -> list[str]:
    """Os endereços de um resultado, sem repetir."""
    found = re.findall(r"""https?://[^\s"'<>\\\])]+""", text)
    return list(dict.fromkeys(url.rstrip(".,;/") for url in found))


def parse_autonomy(value: object) -> Autonomy:
    """Na dúvida, pergunta: um valor desconhecido não pode liberar nada."""
    return next((level for level in get_args(Autonomy) if level == value), "ask")
