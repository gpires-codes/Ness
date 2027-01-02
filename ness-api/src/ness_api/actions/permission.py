"""Quando uma ação precisa da permissão do usuário."""

import re
from typing import Literal, get_args
from collections.abc import Collection
from urllib.parse import unquote, urlsplit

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


# Citados só pelo nome: outro site poderia ter o mesmo nome com outro final.
_FAMOUS_SITES = (
    "amazon.com",
    "amazon.com.br",
    "facebook.com",
    "github.com",
    "google.com",
    "google.com.br",
    "instagram.com",
    "linkedin.com",
    "mercadolivre.com.br",
    "netflix.com",
    "reddit.com",
    "spotify.com",
    "stackoverflow.com",
    "tiktok.com",
    "twitch.tv",
    "wikipedia.org",
    "youtube.com",
)
_NICKNAMES = {"youtube": ("yt",), "instagram": ("insta",)}
# Neles, qualquer pessoa recebe o que vai no endereço, como em um formulário.
_SHARED_SITES = ("docs.google.com", "script.google.com", "sites.google.com")
# Sem "https://", "notas.zip" e "leia.md" também seriam sites.
_WRITTEN_SITE = re.compile(
    r"(?<![\w.@/-])(?:(?:https?://)(?P<full>[\w.-]+)"
    r"|(?P<short>[\w.-]+\.(?:com|br|org|net|gov|edu|io|app|dev|tv)))(?![\w@-]|\.\w)"
)
_MAX_EXTRA_LENGTH = 200


def site_of(url: str) -> str:
    """O site de um endereço comum, sem o "www.", ou "" se houver algo estranho nele."""
    try:
        address = urlsplit(url)
        has_more = address.username is not None or address.port is not None
    except ValueError:
        return ""
    host = (address.hostname or "").removeprefix("www.")
    # Uma barra invertida faz o navegador ir a um site, e o Python ver outro.
    if has_more or not re.fullmatch(r"[a-z0-9.-]+\.[a-z0-9-]+", host):
        return ""
    return host


def is_trusted_site(url: str, user_text: str, searched: Collection[str]) -> bool:
    """Se dá para abrir qualquer página do site, porque a pessoa o citou ou porque ele
    veio em uma pesquisa (`searched`). Vale só no Autônomo.

    Menos seguro que `is_known_address`: o site pode receber algo que a Ness leu. Por
    isso, um endereço que leva a outro site, ou com espaço para muita coisa, não passa.
    """
    site = site_of(url)
    address = urlsplit(url) if site else None
    if address is None or address.scheme != "https" or site in _SHARED_SITES:
        return False
    extra = f"{address.query}#{address.fragment}"
    if len(address.path) + len(extra) > _MAX_EXTRA_LENGTH:
        return False
    # Codificado duas vezes, ainda leva.
    path, extra = (unquote(unquote(part)) for part in (address.path, extra))
    if "//" in path or "\\" in path + extra:
        return False
    if "//" in extra or re.search(r"[\w-]\.[a-z]{2,}", extra, re.IGNORECASE):
        return False

    if site in searched:
        return True
    text = user_text.casefold()
    written = (
        match["full"] or match["short"] for match in _WRITTEN_SITE.finditer(text)
    )
    if site in {name.removeprefix("www.") for name in written}:
        return True
    for famous in _FAMOUS_SITES:
        if site == famous or site.endswith(f".{famous}"):
            name = famous.split(".")[0]
            # "mercado livre" também vale.
            names = [r"\s?".join(name), *_NICKNAMES.get(name, ())]
            return re.search(rf"\b(?:{'|'.join(names)})\b", text) is not None
    return False


def find_addresses(text: str) -> list[str]:
    """Os endereços de um resultado, sem repetir."""
    found = re.findall(r"""https?://[^\s"'<>\\\])]+""", text)
    return list(dict.fromkeys(url.rstrip(".,;/") for url in found))


def parse_autonomy(value: object) -> Autonomy:
    """Na dúvida, pergunta: um valor desconhecido não pode liberar nada."""
    return next((level for level in get_args(Autonomy) if level == value), "ask")
