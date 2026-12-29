import json
from collections.abc import AsyncIterator

from ness_api.actions.registry import list_for_openai
from ness_api.core.exceptions import (
    BrainProviderError,
    InsufficientCreditsError,
    InvalidApiKeyError,
)
from openai import APIError, AsyncOpenAI, AuthenticationError, RateLimitError

from .base import (
    ActionCall,
    Brain,
    BrainResponse,
    BrainStreamEvent,
    TextDelta,
    ToolCalls,
)
from .prompt import system_prompt


# O Chat Completions só aceita ações no GPT-6 Luna sem raciocínio. Com ele, seria
# preciso usar a Responses API.
REASONING_EFFORT = "none"


def _to_openai(messages: list[dict]) -> list[dict]:
    converted: list[dict] = []
    for message in messages:
        if message.get("role") == "action":
            message = {
                "role": "tool",
                "tool_call_id": message["id"],
                "content": message["content"],
            }
        elif "actions" in message:
            message = {
                "role": "assistant",
                "content": message["content"] or None,
                "tool_calls": [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.name,
                            "arguments": json.dumps(call.parameters),
                        },
                    }
                    for call in message["actions"]
                ],
            }
        converted.append(message)
    return converted


class OpenAIBrain(Brain):
    def __init__(self, api_key: str, model: str = "gpt-6-luna"):
        self.client = AsyncOpenAI(api_key=api_key)
        self.model = model
        # Uma vez só: a hora mudaria o começo da conversa a cada ação da resposta,
        # e o provedor cobraria tudo de novo em vez de usar o cache.
        self.system = system_prompt()

    async def get_response(self, messages: list[dict]) -> BrainResponse:
        kwargs = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": self.system,
                },
                *_to_openai(messages),
            ],
        }
        # A OpenAI rejeita `tools` vazio e `tool_choice` sem `tools`.
        if tools := list_for_openai():
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
            kwargs["reasoning_effort"] = REASONING_EFFORT

        try:
            resp = await self.client.chat.completions.create(**kwargs)
        except AuthenticationError:
            raise InvalidApiKeyError("A chave de API da OpenAI é inválida.")
        except RateLimitError as e:
            # Na OpenAI, falta de saldo/crédito geralmente cai em RateLimitError (Quota Exceeded)
            if "quota" in str(e).lower() or "billing" in str(e).lower():
                raise InsufficientCreditsError(
                    "Saldo ou cota esgotada na sua conta OpenAI."
                )
            raise BrainProviderError(f"Limite de requisições excedido na OpenAI: {e}")
        except APIError as e:
            raise BrainProviderError(f"Erro inesperado na OpenAI: {e}")

        msg = resp.choices[0].message

        actions = [
            ActionCall(
                name=call.function.name,
                parameters=json.loads(call.function.arguments),
                id=call.id,
            )
            for call in (msg.tool_calls or [])
        ]

        return BrainResponse(text=msg.content or "", actions=actions)

    async def stream_response(
        self, messages: list[dict]
    ) -> AsyncIterator[BrainStreamEvent]:
        kwargs = {
            "model": self.model,
            "messages": [
                {
                    "role": "system",
                    "content": self.system,
                },
                *_to_openai(messages),
            ],
            "stream": True,
        }
        if tools := list_for_openai():
            kwargs["tools"] = tools
            kwargs["tool_choice"] = "auto"
            kwargs["reasoning_effort"] = REASONING_EFFORT
        text = ""
        tool_calls: dict[int, dict[str, str]] = {}

        try:
            stream = await self.client.chat.completions.create(**kwargs)
            async with stream:
                async for chunk in stream:
                    for choice in chunk.choices:
                        delta = choice.delta
                        if delta.content:
                            text += delta.content
                            yield TextDelta(delta.content)
                        for tool_call in delta.tool_calls or []:
                            item = tool_calls.setdefault(
                                tool_call.index,
                                {"id": "", "name": "", "arguments": ""},
                            )
                            if tool_call.id:
                                item["id"] = tool_call.id
                            if tool_call.function.name:
                                item["name"] += tool_call.function.name
                            if tool_call.function.arguments:
                                item["arguments"] += tool_call.function.arguments

            actions = []
            for item in tool_calls.values():
                try:
                    parameters = json.loads(item["arguments"] or "{}")
                except json.JSONDecodeError as error:
                    raise BrainProviderError(
                        "A OpenAI retornou argumentos inválidos para uma ferramenta."
                    ) from error
                if not item["name"] or not isinstance(parameters, dict):
                    raise BrainProviderError(
                        "A OpenAI retornou uma chamada de ferramenta inválida."
                    )
                actions.append(
                    ActionCall(name=item["name"], parameters=parameters, id=item["id"])
                )
            if actions:
                yield ToolCalls(
                    actions=actions,
                    message={
                        "role": "assistant",
                        "content": text or None,
                        "tool_calls": [
                            {
                                "id": item["id"],
                                "type": "function",
                                "function": {
                                    "name": item["name"],
                                    "arguments": item["arguments"] or "{}",
                                },
                            }
                            for item in tool_calls.values()
                        ],
                    },
                )
        except AuthenticationError:
            raise InvalidApiKeyError("A chave de API da OpenAI é inválida.")
        except RateLimitError as error:
            if "quota" in str(error).lower() or "billing" in str(error).lower():
                raise InsufficientCreditsError(
                    "Saldo ou cota esgotada na sua conta OpenAI."
                ) from error
            raise BrainProviderError(
                f"Limite de requisições excedido na OpenAI: {error}"
            ) from error
        except APIError as error:
            raise BrainProviderError(f"Erro inesperado na OpenAI: {error}") from error
