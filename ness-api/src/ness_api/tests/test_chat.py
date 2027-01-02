import asyncio
import json
import threading

import pytest
from fastapi import HTTPException

from ness_api.actions import registry
from ness_api.actions.registry import Action, ActionResult
from ness_api.brain.base import ActionCall, TextDelta, ToolCalls
from ness_api.core.exceptions import InvalidApiKeyError
from ness_api.routes import chat, links
from ness_api.search import factory


def make_request(**overrides):
    values = {
        "threadId": "thread-1",
        "runId": "run-1",
        "messages": [{"role": "user", "content": "Oi"}],
        "forwardedProps": {"model": "openai:gpt-6-luna"},
    }
    values.update(overrides)
    return chat.ChatRequest(**values)


def collect_body(response) -> str:
    async def collect():
        chunks = [chunk async for chunk in response.body_iterator]
        return "".join(
            chunk.decode() if isinstance(chunk, bytes) else chunk for chunk in chunks
        )

    return asyncio.run(collect())


def test_model_catalog_is_filtered_by_capability(monkeypatch):
    monkeypatch.setattr(
        chat,
        "list_models",
        lambda capability: [
            type(
                "Model",
                (),
                {
                    "id": "local:whisper",
                    "label": "Whisper",
                    "provider": "local",
                    "capabilities": ("stt",),
                },
            )()
        ]
        if capability == "stt"
        else [],
    )

    assert chat.get_chat_models("stt") == [
        {
            "id": "local:whisper",
            "label": "Whisper",
            "provider": "local",
            "capabilities": ("stt",),
        }
    ]
    assert chat.get_chat_models("tts") == []


def use_brain(monkeypatch, *responses):
    """Cada resposta é a lista de eventos de uma chamada ao modelo."""
    pending = list(responses)

    class FakeBrain:
        async def stream_response(self, _messages):
            for event in pending.pop(0):
                yield event

    monkeypatch.setattr(chat, "list_brains", lambda: ["openai:gpt-6-luna"])
    monkeypatch.setattr(chat, "create_brain", lambda _model: FakeBrain())


def open_page_action(risk="high"):
    async def executor(url):
        return ActionResult(type="requires_response", status=True, content=url)

    return Action(executor=executor, name="open_page", description="x", risk=risk)


def ask_to_open_page():
    call = ActionCall("open_page", {"url": "https://ness.app"}, "call-1")
    message = {"role": "assistant", "content": ""}
    return [TextDelta("Vou abrir"), ToolCalls([call], message)]


def stream_answering(approved: bool, **overrides) -> list[dict]:
    """Lê a resposta e responde ao pedido de confirmação, como o front faz."""

    async def collect():
        response = await chat.stream_chat(make_request(**overrides))
        events = []
        async for chunk in response.body_iterator:
            for line in chunk.strip().split("\n\n"):
                events.append(json.loads(line.removeprefix("data: ")))
            if events[-1].get("name") == "ness.confirmation":
                await chat.answer_confirmation(
                    events[-1]["value"]["id"],
                    chat.ConfirmationAnswer(approved=approved),
                )
        return events

    return asyncio.run(collect())


@pytest.mark.parametrize(("approved", "outcome"), [(True, "done"), (False, "denied")])
def test_chat_waits_for_the_confirmation_of_an_action(monkeypatch, approved, outcome):
    monkeypatch.setattr(registry, "ACTIONS", {})
    monkeypatch.setattr(
        "ness_api.core.orchestrator.ACTIONS", {"open_page": open_page_action()}
    )
    use_brain(monkeypatch, ask_to_open_page(), [TextDelta("Certo")])

    events = stream_answering(approved)

    assert [event["type"] for event in events] == [
        "RUN_STARTED",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "CUSTOM",
        *(["CUSTOM"] if approved else []),
        "TOOL_CALL_START",
        "TOOL_CALL_ARGS",
        "TOOL_CALL_END",
        "TOOL_CALL_RESULT",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "RUN_FINISHED",
    ]
    confirmation = events[4]
    assert confirmation["name"] == "ness.confirmation"
    assert confirmation["value"]["name"] == "open_page"
    assert confirmation["value"]["parameters"] == {"url": "https://ness.app"}
    assert confirmation["value"]["mayLeak"] is False
    assert confirmation["value"]["highRisk"] is True
    result = next(e for e in events if e["type"] == "TOOL_CALL_RESULT")
    assert json.loads(result["content"]) == (
        {"outcome": "done", "result": "https://ness.app"}
        if approved
        else {"outcome": "denied"}
    )
    running = [e["value"] for e in events if e.get("name") == "ness.action"]
    assert running == (
        [
            {
                "name": "open_page",
                "parameters": {"url": "https://ness.app"},
                "progress": None,
            }
        ]
        if approved
        else []
    )


@pytest.mark.parametrize(
    ("autonomy", "asks"),
    [("balanced", False), ("autonomous", False), ("ask", True), ("tudo", True), (None, True)],
)
def test_the_autonomy_of_the_request_decides_if_it_asks(monkeypatch, autonomy, asks):
    monkeypatch.setattr(
        "ness_api.core.orchestrator.ACTIONS", {"open_page": open_page_action("low")}
    )
    use_brain(monkeypatch, ask_to_open_page(), [TextDelta("Certo")])
    props = {"model": "openai:gpt-6-luna", "autonomy": autonomy}

    events = stream_answering(True, forwardedProps=props)

    assert any(e.get("name") == "ness.confirmation" for e in events) is asks


def test_a_long_result_is_shortened_for_the_conversation(monkeypatch):
    async def executor(url):
        return ActionResult(type="requires_response", status=True, content="é" * 5000)

    action = Action(executor=executor, name="open_page", description="x", risk="none")
    monkeypatch.setattr("ness_api.core.orchestrator.ACTIONS", {"open_page": action})
    use_brain(monkeypatch, ask_to_open_page(), [TextDelta("Certo")])

    result = next(
        e for e in stream_answering(True) if e["type"] == "TOOL_CALL_RESULT"
    )

    text = json.loads(result["content"])["result"]
    assert text.startswith("é" * 1000 + "… [cut")
    assert len(text) < 1100


def test_the_search_service_of_the_request_reaches_the_actions(monkeypatch):
    seen = []

    async def executor(url):
        seen.append(factory._choice.get())

    action = Action(executor=executor, name="open_page", description="x", risk="none")
    monkeypatch.setattr("ness_api.core.orchestrator.ACTIONS", {"open_page": action})
    use_brain(monkeypatch, ask_to_open_page())
    stream_answering(
        True, forwardedProps={"model": "openai:gpt-6-luna", "search": "tavily"}
    )
    assert seen == [("tavily", "openai")]


def test_the_conversation_remembers_every_address(monkeypatch):
    """O texto é cortado, e um endereço do fim pediria permissão depois."""

    async def executor(url):
        content = "é" * 5000 + " https://b.com/y"
        return ActionResult(type="requires_response", status=True, content=content)

    action = Action(
        executor=executor,
        name="open_page",
        description="x",
        risk="none",
        gives_addresses=True,
    )
    monkeypatch.setattr("ness_api.core.orchestrator.ACTIONS", {"open_page": action})
    use_brain(monkeypatch, ask_to_open_page(), [TextDelta("Certo")])
    result = next(
        e for e in stream_answering(True) if e["type"] == "TOOL_CALL_RESULT"
    )

    messages = [
        chat.ChatMessage(role="tool", content=result["content"], toolCallId="1"),
        chat.ChatMessage(role="tool", content="outra coisa", toolCallId="2"),
        chat.ChatMessage(role="assistant", content="https://mau.com"),
    ]
    assert chat._known_addresses(messages) == ({"https://b.com/y"}, set())


def test_only_a_search_gives_sites():
    messages = make_request(
        messages=[
            {"role": "assistant", "toolCalls": [past_call("c1")]},
            past_result("c1", outcome="done", addresses=["https://a.com/x"]),
            {"role": "assistant", "toolCalls": [past_call("c2")]},
            past_result("c2", outcome="done", sites=["b.com"]),
            {"role": "user", "content": "Oi"},
        ]
    ).messages
    assert chat._known_addresses(messages) == ({"https://a.com/x"}, {"b.com"})


def test_each_conversation_has_its_own_allowed_programs(monkeypatch):
    monkeypatch.setattr(chat, "_programs", {})
    monkeypatch.setattr(chat, "MAX_CONVERSATIONS_WITH_PROGRAMS", 2)
    chat._allowed_programs("a").add("Word")
    assert chat._allowed_programs("b") == set()
    assert chat._allowed_programs("a") == {"Word"}
    chat._allowed_programs("c")  # sai a que não é usada há mais tempo
    assert list(chat._programs) == ["a", "c"]


def test_a_link_of_the_conversation_opens_only_websites(monkeypatch):
    opened = []
    monkeypatch.setattr(links.webbrowser, "open", opened.append)
    asyncio.run(links.open_link(links.Link(url="https://a.com/x")))
    with pytest.raises(HTTPException):
        asyncio.run(links.open_link(links.Link(url="file:///C:/a.exe")))
    assert opened == ["https://a.com/x"]


def test_answering_an_unknown_confirmation_is_not_found():
    with pytest.raises(HTTPException) as error:
        asyncio.run(
            chat.answer_confirmation("nada", chat.ConfirmationAnswer(approved=True))
        )

    assert error.value.status_code == 404


def test_chat_reports_missing_provider_key(monkeypatch):
    monkeypatch.setattr(chat, "list_brains", lambda: ["openai:gpt-6-luna"])

    def missing_key(_model):
        raise ValueError("provider key missing")

    monkeypatch.setattr(chat, "create_brain", missing_key)

    with pytest.raises(HTTPException) as error:
        asyncio.run(chat.stream_chat(make_request()))

    assert error.value.status_code == 409
    assert "OpenAI" in error.value.detail


def test_loading_the_provider_does_not_stop_the_api(monkeypatch):
    use_brain(monkeypatch, [TextDelta("Oi")])
    create = chat.create_brain
    release = threading.Event()

    def slow_create(model):
        assert release.wait(5), "the API was blocked"
        return create(model)

    monkeypatch.setattr(chat, "create_brain", slow_create)

    async def scenario():
        reply = asyncio.create_task(chat.stream_chat(make_request()))
        await asyncio.sleep(0)  # a resposta começa
        await asyncio.sleep(0.01)
        release.set()  # só chega aqui se o laço continuar livre
        return await reply

    assert "Oi" in collect_body(asyncio.run(scenario()))


def test_streaming_provider_error_is_an_ag_ui_run_error(monkeypatch):
    class FakeBrain:
        async def stream_response(self, _messages):
            raise InvalidApiKeyError("A chave é inválida.")
            yield

    monkeypatch.setattr(chat, "list_brains", lambda: ["openai:gpt-6-luna"])
    monkeypatch.setattr(chat, "create_brain", lambda _model: FakeBrain())

    response = asyncio.run(chat.stream_chat(make_request()))
    body = collect_body(response)

    assert '"type": "RUN_ERROR"' in body
    assert '"code": "invalid_api_key"' in body
    assert '"runId": "run-1"' in body
    assert '"type": "RUN_FINISHED"' not in body


def test_chat_rejects_non_user_final_message():
    with pytest.raises(ValueError, match="last chat message must be from the user"):
        make_request(messages=[{"role": "assistant", "content": "Resposta"}])


def test_long_conversation_is_trimmed_to_start_with_a_user_message():
    messages = [
        {"role": "user" if index % 2 == 0 else "assistant", "content": "x" * 9000}
        for index in range(151)
    ]

    history = chat._recent_history(make_request(messages=messages).messages)

    assert len(history) == 49
    assert history[0]["role"] == "user"
    assert history[-1]["role"] == "user"


def test_history_skips_messages_without_text():
    request = make_request(
        messages=[
            {"role": "user", "content": "Oi"},
            {"role": "assistant", "content": None},
            {"role": "assistant", "content": ""},
            {"role": "tool", "content": '{"outcome": "done"}'},
            {"role": "user", "content": "Ainda aí?"},
        ]
    )

    assert [m["content"] for m in chat._recent_history(request.messages)] == [
        "Oi",
        "Ainda aí?",
    ]


def past_call(id: str, name: str = "open_website", arguments: str = "{}") -> dict:
    return {"id": id, "function": {"name": name, "arguments": arguments}}


def past_result(id: str, **content) -> dict:
    return {"role": "tool", "toolCallId": id, "content": json.dumps(content)}


def test_history_keeps_the_past_actions_and_their_results():
    """No formato em que a tela envia: uma ação sem texto é uma mensagem à parte."""
    request = make_request(
        messages=[
            {"role": "user", "content": "Abre o site"},
            {
                "role": "assistant",
                "content": "Vou abrir",
                "toolCalls": [past_call("c1", arguments='{"url": "https://ness.app"}')],
            },
            past_result("c1", outcome="done", result="The website was opened."),
            {"role": "assistant", "toolCalls": [past_call("c2", "download_file")]},
            past_result("c2", outcome="denied"),
            {"role": "assistant", "content": "Abri"},
            {"role": "user", "content": "E agora?"},
        ]
    )

    assert chat._recent_history(request.messages) == [
        {"role": "user", "content": "Abre o site"},
        {
            "role": "assistant",
            "content": "Vou abrir",
            "actions": [
                ActionCall("open_website", {"url": "https://ness.app"}, "past_0")
            ],
        },
        {
            "role": "action",
            "id": "past_0",
            "content": "The website was opened.",
            "ok": True,
        },
        {
            "role": "assistant",
            "content": "",
            "actions": [ActionCall("download_file", {}, "past_1")],
        },
        {
            "role": "action",
            "id": "past_1",
            "content": "The user denied this action then. It may be tried if asked again.",
            "ok": False,
        },
        {"role": "assistant", "content": "Abri"},
        {"role": "user", "content": "E agora?"},
    ]


def test_a_result_that_continues_in_the_background_is_started(monkeypatch):
    async def start():
        return ActionResult("requires_response", True, "Started.", continues=True)

    monkeypatch.setattr(
        "ness_api.core.orchestrator.ACTIONS",
        {"start": registry.Action(executor=start, risk="none")},
    )
    call = ActionCall("start", {}, "1")
    request = ToolCalls([call], {"role": "assistant", "content": ""})
    use_brain(monkeypatch, [request], [TextDelta("Certo")])

    events = stream_answering(True)
    result = next(e for e in events if e["type"] == "TOOL_CALL_RESULT")
    assert json.loads(result["content"]) == {"outcome": "started", "result": "Started."}

    history = make_request(
        messages=[
            {"role": "user", "content": "Oi"},
            {"role": "assistant", "toolCalls": [past_call("c1")]},
            past_result("c1", outcome="started", result="Started."),
            {"role": "user", "content": "E agora?"},
        ]
    )
    result = chat._recent_history(history.messages)[2]
    assert (result["content"], result["ok"]) == ("Started.", True)


def test_history_accepts_the_results_saved_before_they_had_a_text():
    request = make_request(
        messages=[
            {"role": "user", "content": "Oi"},
            {"role": "assistant", "toolCalls": [past_call("c1")]},
            past_result("c1", outcome="failed"),
            {"role": "user", "content": "E agora?"},
        ]
    )

    result = chat._recent_history(request.messages)[2]
    assert (result["content"], result["ok"]) == ("Outcome: failed.", False)


@pytest.mark.parametrize(
    "messages",
    [
        [{"role": "assistant", "content": "Vou", "toolCalls": [past_call("c1")]}],
        [
            {
                "role": "assistant",
                "content": "Vou",
                "toolCalls": [past_call("c1", arguments='{"url": "htt')],
            },
            past_result("c1", outcome="done"),
        ],
        [
            {"role": "assistant", "content": "Vou", "toolCalls": [past_call("c1")]},
            {"role": "tool", "toolCallId": "c1", "content": "quebrado"},
        ],
    ],
    ids=["interrupted", "cut arguments", "unreadable result"],
)
def test_history_drops_an_action_that_the_provider_would_refuse(messages):
    ends = {"role": "user", "content": "Oi"}
    request = make_request(messages=[ends, *messages, ends])

    assert chat._recent_history(request.messages) == [
        ends,
        {"role": "assistant", "content": "Vou"},
        ends,
    ]


def test_history_does_not_mix_actions_with_the_same_id():
    call = {"role": "assistant", "toolCalls": [past_call("1")]}
    request = make_request(
        messages=[
            {"role": "user", "content": "Oi"},
            call,
            past_result("1", outcome="done", result="Aberto."),
            call,
            past_result("1", outcome="failed", result="Sem internet."),
            {"role": "user", "content": "E agora?"},
        ]
    )

    history = chat._recent_history(request.messages)

    results = [m for m in history if m["role"] == "action"]
    assert [(m["id"], m["content"], m["ok"]) for m in results] == [
        ("past_0", "Aberto.", True),
        ("past_1", "Sem internet.", False),
    ]


def test_a_file_read_long_ago_is_remembered(monkeypatch):
    read = Action(
        executor=None, location="frontend", name="read_it", reads_private=True
    )
    monkeypatch.setattr(chat, "ACTIONS", {"read_it": read})
    chatter = [{"role": "user", "content": "Oi"}] * 200
    old = {"role": "assistant", "toolCalls": [past_call("c1", "read_it")]}
    other = {"role": "assistant", "toolCalls": [past_call("c1", "outra")]}

    assert chat._has_private(make_request(messages=[old, *chatter]).messages)
    assert not chat._has_private(make_request(messages=[other, *chatter]).messages)


def test_history_has_a_limit_of_past_actions():
    messages = [{"role": "user", "content": "Oi"}]
    for index in range(45):
        messages.append({"role": "assistant", "toolCalls": [past_call(f"c{index}")]})
        messages.append(past_result(f"c{index}", outcome="done", result=str(index)))
    messages.append({"role": "user", "content": "E agora?"})

    history = chat._recent_history(make_request(messages=messages).messages)

    results = [m["content"] for m in history if m["role"] == "action"]
    assert results == [str(index) for index in range(25, 45)]
    assert [m["content"] for m in history if m["role"] == "user"] == ["Oi", "E agora?"]


def test_chat_rejects_unregistered_model(monkeypatch):
    monkeypatch.setattr(chat, "list_brains", lambda: ["openai:gpt-6-luna"])

    with pytest.raises(HTTPException) as error:
        asyncio.run(
            chat.stream_chat(
                make_request(forwardedProps={"model": "https://attacker.example"})
            )
        )

    assert error.value.status_code == 422
