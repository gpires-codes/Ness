import asyncio
import json
from urllib.request import Request

from .base import MAX_RESULTS, Found, Result, Source, ask


async def search(query: str, key: str) -> Found:
    body = {
        "query": query,
        "type": "lite",  # o mais barato: rende mais pesquisas grátis
        "numResults": MAX_RESULTS,
        "contents": {"highlights": True},
    }
    request = Request(
        "https://api.exa.ai/search",
        data=json.dumps(body).encode(),
        headers={"x-api-key": key, "Content-Type": "application/json"},
    )
    return await asyncio.to_thread(ask, "Exa", request, _read)


def _read(answer: dict) -> list[Result]:
    results = []
    for item in answer["results"]:
        date = (item.get("publishedDate") or "")[:10]
        text = "\n".join([*([date] if date else []), *(item.get("highlights") or [])])
        results.append(Result(Source(item.get("title") or "", item["url"]), text))
    return results
