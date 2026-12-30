import asyncio
import json
from urllib.request import Request

from .base import MAX_RESULTS, Found, Result, Source, ask


async def search(query: str, key: str) -> Found:
    # "basic" gasta um crédito; "advanced", dois.
    body = {"query": query, "search_depth": "basic", "max_results": MAX_RESULTS}
    request = Request(
        "https://api.tavily.com/search",
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    return await asyncio.to_thread(ask, "Tavily", request, _read)


def _read(answer: dict) -> list[Result]:
    return [
        Result(Source(item.get("title") or "", item["url"]), item.get("content") or "")
        for item in answer["results"]
    ]
