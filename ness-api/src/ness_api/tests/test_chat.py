import asyncio
import json
import threading

import pytest
from fastapi import HTTPException

from ness_api.actions import registry
from ness_api.actions.registry import Action, ActionResult
from ness_api.brain.base import ActionCall, TextDelta, ToolCalls
from ness_api.core.exceptions import InvalidApiKeyError
from ness_api.routes import chat


def make_request(**overrides):
    values = {
        "threadId": "thread-1",
        "runId": "run-1",
        "messages": [{"role": "user", "content": "Oi"}],
        "forwardedProps": {"model": "openai:gpt-4o-mini"},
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

    monkeypatch.setattr(chat, "list_brains", lambda: ["openai:gpt-4o-mini"])
    monkeypatch.setattr(chat, "create_brain", lambda _model: FakeBrain())


def open_page_action():
    async def executor(url):
        return ActionResult(type="requires_response", status=True, content=url)

    return Action(executor=executor, name="open_page", description="x", confirm="ask")


def ask_to_open_page():
    call = ActionCall("open_page", {"url": "https://ness.app"}, "call-1")
    message = {"role": "assistant", "content": ""}
    return [TextDelta("Vou abrir"), ToolCalls([call], message)]


def stream_answering(approved: bool) -> list[dict]:
    """Lê a resposta e responde ao pedido de confirmação, como o front faz."""

    async def collect():
        response = await chat.stream_chat(make_request())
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
    result = next(e for e in events if e["type"] == "TOOL_CALL_RESULT")
    assert json.loads(result["content"]) == {"outcome": outcome}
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


def test_answering_an_unknown_confirmation_is_not_found():
    with pytest.raises(HTTPException) as error:
        asyncio.run(
            chat.answer_confirmation("nada", chat.ConfirmationAnswer(approved=True))
        )

    assert error.value.status_code == 404


def test_chat_reports_missing_provider_key(monkeypatch):
    monkeypatch.setattr(chat, "list_brains", lambda: ["openai:gpt-4o-mini"])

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

    monkeypatch.setattr(chat, "list_brains", lambda: ["openai:gpt-4o-mini"])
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


def test_chat_rejects_unregistered_model(monkeypatch):
    monkeypatch.setattr(chat, "list_brains", lambda: ["openai:gpt-4o-mini"])

    with pytest.raises(HTTPException) as error:
        asyncio.run(
            chat.stream_chat(
                make_request(forwardedProps={"model": "https://attacker.example"})
            )
        )

    assert error.value.status_code == 422
