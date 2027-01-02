"""Pesquisa com as bibliotecas de verdade e uma internet de mentira."""

import asyncio
import functools
import io
import json
from email.message import Message
from urllib.error import HTTPError

import anthropic
import httpx2
import openai
import pytest
from keyring.errors import KeyringError

from ness_api.actions import web
from ness_api.search import (
    SearchError,
    Source,
    anthropic_search,
    base,
    brave,
    exa,
    factory,
    openai_search,
    search,
    tavily,
    use_search,
)


@pytest.fixture
def keys(monkeypatch):
    keys = {}
    monkeypatch.setattr(factory, "get_api_key", keys.get)
    return keys


@pytest.fixture
def services(monkeypatch):
    """Só anota qual serviço seria usado, e com que chave."""
    used = []

    def note(name):
        async def fake(_query, key):
            used.append((name, key))

        return fake

    monkeypatch.setattr("ness_api.brain.factory.load_brain", lambda _provider: None)
    monkeypatch.setattr(tavily, "search", note("tavily"))
    monkeypatch.setattr(exa, "search", note("exa"))
    monkeypatch.setattr(brave, "search", note("brave"))
    monkeypatch.setattr(openai_search, "search", note("openai"))
    monkeypatch.setattr(anthropic_search, "search", note("anthropic"))
    return used


def search_with(choice, provider="openai"):
    async def run():
        use_search(choice, provider)
        return await search("dólar hoje")

    return asyncio.run(run())


@pytest.mark.parametrize(
    ("choice", "provider", "configured", "service"),
    [
        ("auto", "openai", ["openai"], "openai"),
        ("auto", "anthropic", ["openai", "anthropic"], "anthropic"),
        ("auto", "openai", ["openai", "tavily"], "tavily"),
        ("openai", "anthropic", ["openai", "anthropic", "tavily"], "openai"),
        ("tavily", "openai", ["openai", "tavily"], "tavily"),
        ("brave", "openai", ["openai", "tavily", "brave"], "brave"),
        ("auto", "openai", ["openai", "brave", "exa"], "exa"),
        ("auto", "openai", ["openai", "brave"], "brave"),
        # Uma configuração que esta versão não conhece.
        ("bing", "openai", ["openai"], "openai"),
        (None, "openai", ["openai"], "openai"),
    ],
)
def test_the_service_that_is_used(
    keys, services, choice, provider, configured, service
):
    keys.update({name: f"key-{name}" for name in configured})
    search_with(choice, provider)
    assert services == [(service, f"key-{service}")]


def test_a_chosen_service_without_a_key_is_not_replaced(keys, services):
    """Trocar sozinha poderia cobrar de quem escolheu o grátis."""
    keys["openai"] = "a"
    with pytest.raises(SearchError, match="no Tavily key"):
        search_with("tavily")
    assert services == []


def test_a_locked_vault_is_explained(monkeypatch):
    def locked(_provider):
        raise KeyringError

    monkeypatch.setattr(factory, "get_api_key", locked)
    with pytest.raises(SearchError, match="vault"):
        search_with("auto")


def test_tavily(monkeypatch):
    sent = {}

    def fake_open(request):
        sent.update(json.loads(request.data), key=request.get_header("Authorization"))
        results = [
            {"title": "Dólar", "url": "https://a.com/1", "content": "R$ 5,10"},
            {"title": None, "url": "https://b.com/2", "content": None},
        ]
        return io.BytesIO(json.dumps({"results": results}).encode())

    monkeypatch.setattr(base, "open_url", fake_open)
    found = asyncio.run(tavily.search("dólar", "tvly-1"))

    assert sent["key"] == "Bearer tvly-1"
    assert sent["query"] == "dólar"
    assert sent["search_depth"] == "basic"  # um crédito só
    assert found.sources == [
        Source("Dólar", "https://a.com/1"),
        Source("b.com", "https://b.com/2"),
    ]
    assert "[https://a.com/1]\nR$ 5,10" in found.text


@pytest.mark.parametrize(
    ("answer", "problem"),
    [
        (401, "not valid"),
        (429, "at once"),
        (432, "ran out"),
        (433, "ran out"),
        (500, "error 500"),
        (b"<html>", "could not be read"),
        (b'{"results": [{}]}', "could not be read"),
        (TimeoutError(), "could not be reached"),
    ],
)
def test_tavily_problems_are_explained(monkeypatch, answer, problem):
    def fake_open(request):
        if isinstance(answer, int):
            raise HTTPError(request.full_url, answer, "", Message(), None)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)

    monkeypatch.setattr(base, "open_url", fake_open)
    with pytest.raises(SearchError, match=problem):
        asyncio.run(tavily.search("dólar", "tvly-1"))


def test_exa(monkeypatch):
    sent = {}

    def fake_open(request):
        sent.update(json.loads(request.data), key=request.get_header("X-api-key"))
        result = {
            "title": "Dólar",
            "url": "https://a.com/1",
            "publishedDate": "2026-12-29T10:00:00.000Z",
            "highlights": ["R$ 5,10", "em alta"],
        }
        return io.BytesIO(json.dumps({"results": [result]}).encode())

    monkeypatch.setattr(base, "open_url", fake_open)
    found = asyncio.run(exa.search("dólar", "e-1"))

    assert (sent["key"], sent["type"]) == ("e-1", "lite")  # o mais barato
    assert found.text == "[https://a.com/1]\n2026-12-29\nR$ 5,10\nem alta"
    assert found.sources == [Source("Dólar", "https://a.com/1")]


@pytest.mark.parametrize(
    ("language", "country"), [("pt-BR", "country=BR"), ("fr-FR", "country=ALL")]
)
def test_brave(monkeypatch, language, country):
    sent = []

    def fake_open(request):
        sent.append((request.full_url, request.get_header("X-subscription-token")))
        result = {
            "title": "D&amp;D",
            "url": "https://a.com/1",
            "age": "2 days ago",
            "description": "R$ 5,10",
            "extra_snippets": ["em alta"],
        }
        return io.BytesIO(json.dumps({"web": {"results": [result]}}).encode())

    monkeypatch.setattr(base, "open_url", fake_open)
    monkeypatch.setattr(brave, "_windows_language", lambda: language)
    found = asyncio.run(brave.search("dólar " * 80, "b-1"))

    [(url, key)] = sent
    assert key == "b-1" and country in url
    assert url.count("d%C3%B3lar") == 75  # mais do que isso, ele recusa
    assert found.text == "[https://a.com/1]\n2 days ago\nR$ 5,10\nem alta"
    assert found.sources == [Source("D&D", "https://a.com/1")]


def test_brave_without_results(monkeypatch):
    monkeypatch.setattr(base, "open_url", lambda _request: io.BytesIO(b"{}"))
    found = asyncio.run(brave.search("dólar", "b-1"))
    assert (found.text, found.sources) == ("Nothing was found.", [])


@pytest.mark.parametrize(
    ("service", "status", "body", "problem"),
    [
        (exa, 401, "INVALID_API_KEY", "Exa key is not valid"),
        (exa, 402, "NO_MORE_CREDITS", "Exa searches of this month ran out"),
        (brave, 422, "SUBSCRIPTION_TOKEN_INVALID", "Brave key is not valid"),
        (brave, 422, "VALIDATION", "error 422"),
        (brave, 429, "RATE_LIMITED", "at once"),
        (brave, 429, "QUOTA_LIMITED", "Brave searches of this month ran out"),
    ],
)
def test_the_problems_of_each_service(monkeypatch, service, status, body, problem):
    def fake_open(request):
        content = io.BytesIO(json.dumps({"error": {"code": body}}).encode())
        raise HTTPError(request.full_url, status, "", Message(), content)

    monkeypatch.setattr(base, "open_url", fake_open)
    with pytest.raises(SearchError, match=problem):
        asyncio.run(service.search("dólar", "1"))


def answer_with(monkeypatch, module, name, client, status, body):
    """Troca só a internet: o pedido e a resposta passam pela biblioteca real."""
    sent = []

    def handle(request):
        sent.append(json.loads(request.content))
        return httpx2.Response(status, json=body)

    transport = httpx2.MockTransport(handle)
    monkeypatch.setattr(
        module,
        name,
        functools.partial(
            client,
            http_client=httpx2.AsyncClient(transport=transport),
            max_retries=0,
        ),
    )
    return sent


def openai_response(*output):
    return {
        "id": "resp_1",
        "object": "response",
        "created_at": 1,
        "model": "gpt-6-luna",
        "status": "completed",
        "output": list(output),
        "parallel_tool_calls": True,
        "tool_choice": "required",
        "tools": [],
    }


OPENAI_CALL = {
    "type": "web_search_call",
    "id": "ws_1",
    "status": "completed",
    "action": {
        "type": "search",
        "queries": ["dólar"],
        "sources": [{"type": "url", "url": "https://c.com/x"}],
    },
}


def openai_message(*annotations):
    return {
        "id": "msg_1",
        "type": "message",
        "status": "completed",
        "role": "assistant",
        "content": [
            {
                "type": "output_text",
                "text": "R$ 5,10 ([a.com](https://a.com/1))",
                "annotations": list(annotations),
            }
        ],
    }


def test_openai(monkeypatch):
    citation = {
        "type": "url_citation",
        "start_index": 8,
        "end_index": 34,
        "url": "https://a.com/1",
        "title": "Dólar",
    }
    body = openai_response(OPENAI_CALL, openai_message(citation, citation))
    [sent] = [
        answer_with(
            monkeypatch, openai_search, "AsyncOpenAI", openai.AsyncOpenAI, 200, body
        )
    ]
    found = asyncio.run(openai_search.search("dólar", "sk-1"))

    assert found.text.startswith("R$ 5,10")
    assert found.sources == [Source("Dólar", "https://a.com/1")]
    [request] = sent
    assert request["model"] == "gpt-6-luna"
    assert request["max_tool_calls"] == 1  # é o que custa
    assert request["reasoning"] == {"effort": "none"}
    assert request["store"] is False


def test_openai_without_citations_shows_what_it_consulted(monkeypatch):
    body = openai_response(OPENAI_CALL, openai_message())
    answer_with(
        monkeypatch, openai_search, "AsyncOpenAI", openai.AsyncOpenAI, 200, body
    )
    found = asyncio.run(openai_search.search("dólar", "sk-1"))
    assert found.sources == [Source("c.com", "https://c.com/x")]


@pytest.mark.parametrize(
    ("status", "body", "problem"),
    [
        (401, {"error": {"message": "x"}}, "not valid"),
        (429, {"error": {"message": "x"}}, "no credit left"),
        (400, {"error": {"message": "bad effort"}}, "bad effort"),
        # Respondeu de cabeça, sem pesquisar.
        (200, openai_response(openai_message()), "did not complete"),
    ],
)
def test_openai_problems_are_explained(monkeypatch, status, body, problem):
    answer_with(
        monkeypatch, openai_search, "AsyncOpenAI", openai.AsyncOpenAI, status, body
    )
    with pytest.raises(SearchError, match=problem):
        asyncio.run(openai_search.search("dólar", "sk-1"))


def anthropic_response(*content):
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
        "content": list(content),
    }


def anthropic_result(content):
    return {
        "type": "web_search_tool_result",
        "tool_use_id": "srvtoolu_1",
        "content": content,
    }


ANTHROPIC_FOUND = anthropic_result(
    [
        {
            "type": "web_search_result",
            "url": "https://a.com/1",
            "title": "Dólar",
            "encrypted_content": "x",
            "page_age": None,
        }
    ]
)


def test_anthropic(monkeypatch):
    body = anthropic_response(
        ANTHROPIC_FOUND,
        {"type": "text", "text": "O dólar está a ", "citations": None},
        {
            "type": "text",
            "text": "R$ 5,10",
            "citations": [
                {
                    "type": "web_search_result_location",
                    "url": "https://b.com/2",
                    "title": "Câmbio",
                    "encrypted_index": "x",
                    "cited_text": "R$ 5,10",
                }
            ],
        },
    )
    sent = answer_with(
        monkeypatch,
        anthropic_search,
        "AsyncAnthropic",
        anthropic.AsyncAnthropic,
        200,
        body,
    )
    found = asyncio.run(anthropic_search.search("dólar", "sk-1"))

    assert found.text == "O dólar está a R$ 5,10"
    assert found.sources == [Source("Câmbio", "https://b.com/2")]
    assert sent[0]["tools"][0]["max_uses"] == 1


@pytest.mark.parametrize(
    ("status", "body", "problem"),
    [
        (401, {"error": {"type": "x", "message": "x"}}, "not valid"),
        (400, {"error": {"type": "x", "message": "not enabled"}}, "not enabled"),
        (
            200,
            anthropic_response(
                anthropic_result(
                    {
                        "type": "web_search_tool_result_error",
                        "error_code": "unavailable",
                    }
                )
            ),
            "unavailable",
        ),
        (200, anthropic_response({"type": "text", "text": "Sei lá"}), "no search"),
    ],
)
def test_anthropic_problems_are_explained(monkeypatch, status, body, problem):
    answer_with(
        monkeypatch,
        anthropic_search,
        "AsyncAnthropic",
        anthropic.AsyncAnthropic,
        status,
        body,
    )
    with pytest.raises(SearchError, match=problem):
        asyncio.run(anthropic_search.search("dólar", "sk-1"))


def test_the_action_gives_the_addresses_first(monkeypatch):
    async def fake(_query):
        return factory.Found("texto", [Source("Dólar", "https://a.com/1")])

    monkeypatch.setattr(web, "search", fake)
    result = asyncio.run(web.search_web("dólar"))
    assert result.status is True
    assert list(result.content)[0] == "sources"
    assert result.content["sources"] == [{"title": "Dólar", "url": "https://a.com/1"}]
    assert result.sites == ("a.com",)

    async def fail(_query):
        raise SearchError("sem créditos")

    monkeypatch.setattr(web, "search", fail)
    result = asyncio.run(web.search_web("dólar"))
    assert (result.status, result.content) == (False, "sem créditos")
