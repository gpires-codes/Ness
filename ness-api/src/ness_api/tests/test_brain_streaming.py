import asyncio
from types import SimpleNamespace

from ness_api.brain.anthropic_brain import AnthropicBrain, _to_anthropic
from ness_api.actions import registry
from ness_api.brain.base import ActionCall, TextDelta, ToolCalls, action_result
from ness_api.brain.openai_brain import OpenAIBrain, _to_openai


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
