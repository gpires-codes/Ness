import asyncio
import json
from urllib.error import HTTPError
from urllib.request import Request

from ness_api.actions.network import open_url

from .base import Found, SearchError, Source, unique

URL = "https://api.tavily.com/search"
MAX_RESULTS = 5
MAX_RESPONSE = 5 * 1024 * 1024
_PROBLEMS = {
    401: "The Tavily key is not valid. Tell the user to check it in Settings > "
    "Internet search.",
    429: "Tavily received too many searches at once. Try again in a minute.",
}
# A pessoa decide se quer pagar: a Ness não passa sozinha para outro serviço.
_NO_CREDITS = (
    "The Tavily searches of this month ran out, and nothing was searched. Tell the "
    "user: they come back next month, and OpenAI or Anthropic, which are paid, can be "
    "chosen in Settings > Internet search."
)


async def search(query: str, key: str) -> Found:
    return await asyncio.to_thread(_search, query, key)


def _search(query: str, key: str) -> Found:
    # "basic" gasta um crédito; "advanced", dois.
    body = {"query": query, "search_depth": "basic", "max_results": MAX_RESULTS}
    request = Request(
        URL,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with open_url(request) as response:
            results = json.loads(response.read(MAX_RESPONSE))["results"]
        found = [
            (Source(item.get("title") or "", item["url"]), item.get("content") or "")
            for item in results
        ]
    except HTTPError as error:
        if error.code in (432, 433):
            raise SearchError(_NO_CREDITS) from error
        problem = _PROBLEMS.get(error.code, f"Tavily failed (error {error.code}).")
        raise SearchError(problem) from error
    except OSError as error:
        raise SearchError("Tavily could not be reached.") from error
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise SearchError("Tavily sent an answer that could not be read.") from error
    if not found:
        return Found("Nothing was found.")
    text = "\n\n".join(f"[{source.url}]\n{content}" for source, content in found)
    return Found(text, unique([source for source, _ in found]))
