import asyncio
import json
from types import SimpleNamespace

import pytest

from ness_api.brain.anthropic_brain import AnthropicBrain, _to_anthropic
from ness_api.actions import registry
from ness_api.brain.base import (
    ActionCall,
    TextDelta,
    ToolCalls,
    action_result,
    past_actions,
)
from ness_api.brain.openai_brain import OpenAIBrain, _to_openai
from ness_api.core.exceptions import BrainProviderError


class FakeAsyncStream:
    def __init__(self, chunks):
        self.chunks = chunks

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None

    def __aiter__(self):
        async def iterate():
            for chunk in self.chunks:
                yield chunk

        return iterate()


def test_openai_stream_emits_text_deltas_and_complete_tool_calls(monkeypatch):
    monkeypatch.setattr(registry, "ACTIONS", {})

    class FakeCompletions:
        async def create(self, **kwargs):
            assert kwargs["stream"] is True
            assert "Data e hora locais" in kwargs["messages"][0]["content"]
            assert "tools" not in kwargs
            assert "tool_choice" not in kwargs
            return FakeAsyncStream(
                [
                    SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                delta=SimpleNamespace(content="Olá", tool_calls=[])
                            )
                        ]
                    ),
                    SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                delta=SimpleNamespace(
                                    content=None,
                                    tool_calls=[
                                        SimpleNamespace(
                                            index=0,
                                            id="call-1",
                                            function=SimpleNamespace(
                                                name="calendar.",
                                                arguments='{"day":',
                                            ),
                                        )
                                    ],
                                )
                            )
                        ]
                    ),
                    SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                delta=SimpleNamespace(
                                    content=None,
                                    tool_calls=[
                                        SimpleNamespace(
                                            index=0,
                                            id=None,
                                            function=SimpleNamespace(
                                                name="read",
                                                arguments='"today"}',
                                            ),
                                        )
                                    ],
                                )
                            )
                        ]
                    ),
                ]
            )

    brain = OpenAIBrain("test-key")
    monkeypatch.setattr(
        brain,
        "client",
        SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions())),
    )

    async def collect():
        return [
            event
            async for event in brain.stream_response(
                [{"role": "user", "content": "Leia minha agenda"}]
            )
        ]

    assert asyncio.run(collect()) == [
        TextDelta("Olá"),
        ToolCalls(
            actions=[ActionCall("calendar.read", {"day": "today"}, "call-1")],
            message={
                "role": "assistant",
                "content": "Olá",
                "tool_calls": [
                    {
                        "id": "call-1",
                        "type": "function",
                        "function": {
                            "name": "calendar.read",
                            "arguments": '{"day":"today"}',
                        },
                    }
                ],
            },
        ),
    ]


def anthropic_events(monkeypatch, stop_reason, content):
    class FakeMessageStream(FakeAsyncStream):
        async def get_final_message(self):
            return SimpleNamespace(stop_reason=stop_reason, content=content)

    class FakeMessages:
        def stream(self, **kwargs):
            assert kwargs["model"] == "claude-sonnet-5"
            assert "Data e hora locais" in kwargs["system"]
            return FakeMessageStream(
                [
                    SimpleNamespace(
                        type="content_block_delta",
                        delta=SimpleNamespace(type="text_delta", text="Oi"),
                    )
                ]
            )

    brain = AnthropicBrain("test-key")
    monkeypatch.setattr(brain, "client", SimpleNamespace(messages=FakeMessages()))

    async def collect():
        return [
            event
            async for event in brain.stream_response(
                [{"role": "user", "content": "Oi"}]
            )
        ]

    return asyncio.run(collect())


ANTHROPIC_CONTENT = [
    SimpleNamespace(type="thinking", thinking="", signature="abc"),
    SimpleNamespace(type="text", text="Oi"),
    SimpleNamespace(
        type="tool_use", id="call-1", name="calendar_read", input={"day": "today"}
    ),
]


def test_anthropic_stream_keeps_the_whole_message_of_a_tool_call(monkeypatch):
    """Sem os blocos de raciocínio, a API recusa o resultado da ferramenta."""
    events = anthropic_events(monkeypatch, "tool_use", ANTHROPIC_CONTENT)

    assert events == [
        TextDelta("Oi"),
        ToolCalls(
            actions=[ActionCall("calendar_read", {"day": "today"}, "call-1")],
            message={"role": "assistant", "content": ANTHROPIC_CONTENT},
        ),
    ]


def test_anthropic_ignores_a_tool_call_cut_by_the_token_limit(monkeypatch):
    events = anthropic_events(monkeypatch, "max_tokens", ANTHROPIC_CONTENT)

    assert events == [TextDelta("Oi")]


HISTORY = [
    {"role": "user", "content": "Oi"},
    {"role": "assistant", "content": "chamadas"},
    action_result(ActionCall("a", {}, "call-1"), "Done.", ok=True),
    action_result(ActionCall("b", {}, "call-2"), "Denied.", ok=False),
]


def test_anthropic_gets_all_the_results_in_one_message():
    assert _to_anthropic(HISTORY)[2:] == [
        {
            "role": "user",
            "content": [
                {
                    "type": "tool_result",
                    "tool_use_id": "call-1",
                    "content": "Done.",
                    "is_error": False,
                },
                {
                    "type": "tool_result",
                    "tool_use_id": "call-2",
                    "content": "Denied.",
                    "is_error": True,
                },
            ],
        }
    ]


def test_openai_gets_one_message_for_each_result():
    assert _to_openai(HISTORY)[2:] == [
        {"role": "tool", "tool_call_id": "call-1", "content": "Done."},
        {"role": "tool", "tool_call_id": "call-2", "content": "Denied."},
    ]


PAST = past_actions("Vou ver", [ActionCall("a", {"dia": "amanhã"}, "past_0")])


def test_openai_gets_the_past_actions_as_tool_calls():
    [message] = _to_openai([PAST])

    assert (message["role"], message["content"]) == ("assistant", "Vou ver")
    [call] = message["tool_calls"]
    assert (call["id"], call["type"]) == ("past_0", "function")
    assert call["function"]["name"] == "a"
    assert json.loads(call["function"]["arguments"]) == {"dia": "amanhã"}
    assert _to_openai([PAST | {"content": ""}])[0]["content"] is None


def test_anthropic_gets_the_past_actions_as_tool_calls():
    call = {
        "type": "tool_use",
        "id": "past_0",
        "name": "a",
        "input": {"dia": "amanhã"},
    }

    assert _to_anthropic([PAST]) == [
        {"role": "assistant", "content": [{"type": "text", "text": "Vou ver"}, call]}
    ]
    # Um bloco de texto vazio seria recusado.
    assert _to_anthropic([PAST | {"content": " "}])[0]["content"] == [call]


def test_the_instructions_do_not_change_during_a_response(monkeypatch):
    for module in ("openai_brain", "anthropic_brain"):
        clock = iter(["primeira", "segunda"])
        monkeypatch.setattr(
            f"ness_api.brain.{module}.system_prompt", lambda clock=clock: next(clock)
        )
    sent = []

    class FakeCompletions:
        async def create(self, **kwargs):
            sent.append(kwargs["messages"][0]["content"])
            return FakeAsyncStream([])

    brain = OpenAIBrain("test-key")
    brain.client = SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions()))

    async def ask_twice():
        for _ in range(2):
            async for _ in brain.stream_response([{"role": "user", "content": "Oi"}]):
                pass

    asyncio.run(ask_twice())

    assert sent == ["primeira", "primeira"]
    assert AnthropicBrain("test-key").system == "primeira"


def test_anthropic_explains_a_refusal(monkeypatch):
    """Sem isto, a resposta acabaria vazia, sem dizer por quê."""
    with pytest.raises(BrainProviderError, match="recusou"):
        anthropic_events(monkeypatch, "refusal", [])


def test_anthropic_request_saves_where_it_can():
    question = {"role": "user", "content": "Oi"}
    call = ActionCall("calendar_read", {}, "call-1")
    history = [question, past_actions("", [call]), action_result(call, "ok", True)]
    haiku = AnthropicBrain("test-key", "claude-haiku-5-5")

    assert haiku._request([question])["output_config"] == {"effort": "low"}
    assert "cache_control" not in haiku._request([question])
    # No meio de uma tarefa, a chamada seguinte repete esta inteira.
    assert haiku._request(history)["cache_control"] == {"type": "ephemeral"}
    assert "output_config" not in AnthropicBrain("test-key")._request(history)
