import asyncio
import ctypes
import html
import sys
from urllib.parse import urlencode
from urllib.request import Request

from .base import MAX_RESULTS, Found, Result, Source, ask

MAX_WORDS = 75


async def search(query: str, key: str) -> Found:
    parameters = {
        "q": " ".join(query.split()[:MAX_WORDS]),
        "count": MAX_RESULTS,
        "extra_snippets": "true",
        "text_decorations": "false",
        # O padrão do Brave são resultados dos EUA, em inglês.
        **(
            {"country": "BR", "search_lang": "pt-br"}
            if _windows_language() == "pt-BR"
            else {"country": "ALL"}
        ),
    }
    request = Request(
        f"https://api.search.brave.com/res/v1/web/search?{urlencode(parameters)}",
        headers={"X-Subscription-Token": key, "Accept": "application/json"},
    )
    return await asyncio.to_thread(ask, "Brave", request, _read)


def _windows_language() -> str:
    if sys.platform != "win32":
        return ""
    name = ctypes.create_unicode_buffer(85)
    ctypes.windll.kernel32.GetUserDefaultLocaleName(name, len(name))
    return name.value


def _read(answer: dict) -> list[Result]:
    # Sem nenhum resultado, o Brave não manda a parte "web".
    results = []
    for item in (answer.get("web") or {}).get("results", []):
        parts = [
            item.get("age"),
            item.get("description"),
            *(item.get("extra_snippets") or []),
        ]
        text = html.unescape("\n".join(part for part in parts if part))
        results.append(
            Result(Source(html.unescape(item.get("title") or ""), item["url"]), text)
        )
    return results
