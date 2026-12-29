from collections.abc import AsyncIterator

from anthropic import (
    APIError,
    AsyncAnthropic,
    AuthenticationError,
    BadRequestError,
    RateLimitError,
)
from ness_api.actions.registry import list_for_anthropic
from ness_api.core.exceptions import (
    BrainProviderError,
    InsufficientCreditsError,
    InvalidApiKeyError,
)

from .base import (
    ActionCall,
    Brain,
    BrainStreamEvent,
    BrainResponse,
    TextDelta,
    ToolCalls,
)
from .prompt import system_prompt


# Inclui o raciocínio do modelo; um limite baixo cortaria a resposta no meio.
MAX_TOKENS = 8192


def _to_anthropic(messages: list[dict]) -> list[dict]:
    converted: list[dict] = []
    results: list[dict] | None = None
    for message in messages:
        role, content = message.get("role"), message.get("content", "")
        if role == "action":
            # Os resultados de uma mesma resposta vão juntos em uma só mensagem.
            if results is None:
                results = []
                converted.append({"role": "user", "content": results})
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": message["id"],
                    "content": content,
                    "is_error": not message["ok"],
                }
            )
            continue
        results = None
        if "actions" in message:
            # A Anthropic recusa um bloco de texto vazio.
            text = [{"type": "text", "text": content}] if content.strip() else []
            calls = [
                {
                    "type": "tool_use",
                    "id": call.id,
                    "name": call.name,
                    "input": call.parameters,
                }
                for call in message["actions"]
            ]
            converted.append({"role": "assistant", "content": [*text, *calls]})
        elif role in ["system", "computer"]:
            converted.append({"role": "user", "content": f"[SYSTEM]: {content}"})
        else:
            converted.append({"role": role, "content": content})
    return converted


class AnthropicBrain(Brain):
    def __init__(self, api_key: str, model: str = "claude-sonnet-5"):
        self.client = AsyncAnthropic(api_key=api_key)
        self.model = model
        # Uma vez só: ver o mesmo em `openai_brain.py`.
        self.system = system_prompt()

    async def get_response(self, messages: list[dict]) -> BrainResponse:
        tools = list_for_anthropic()

        kwargs = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "system": self.system,
            "messages": _to_anthropic(messages),
        }

        if tools:
            kwargs["tools"] = tools

        try:
            resp = await self.client.messages.create(**kwargs)
        except AuthenticationError:
            raise InvalidApiKeyError(
                "A chave de API da Anthropic é inválida ou expirou."
            )
        except BadRequestError as e:
            if "credit" in str(e).lower() or "balance" in str(e).lower():
                raise InsufficientCreditsError(
                    "Saldo insuficiente na conta da Anthropic."
                )
            raise BrainProviderError(f"Erro na requisição para a Anthropic: {e}")
        except RateLimitError:
            raise InsufficientCreditsError(
                "Limite de requisições ou créditos atingido na Anthropic."
            )
        except APIError as e:
            raise BrainProviderError(f"Erro inesperado na Anthropic: {e}")

        texto = ""
        actions = []

        for bloco in resp.content:
            if bloco.type == "text":
                texto += bloco.text
            elif bloco.type == "tool_use":
                actions.append(
                    ActionCall(name=bloco.name, parameters=bloco.input, id=bloco.id)
                )

        return BrainResponse(text=texto, actions=actions)

    async def stream_response(
        self, messages: list[dict]
    ) -> AsyncIterator[BrainStreamEvent]:
        tools = list_for_anthropic()

        kwargs = {
            "model": self.model,
            "max_tokens": MAX_TOKENS,
            "system": self.system,
            "messages": _to_anthropic(messages),
        }
        if tools:
            kwargs["tools"] = tools

        try:
            async with self.client.messages.stream(**kwargs) as stream:
                async for event in stream:
                    if (
                        event.type == "content_block_delta"
                        and event.delta.type == "text_delta"
                    ):
                        yield TextDelta(event.delta.text)

                response = await stream.get_final_message()
                # Em qualquer outra parada, a chamada pode ter vindo pela metade.
                if response.stop_reason == "tool_use":
                    yield ToolCalls(
                        actions=[
                            ActionCall(
                                name=block.name, parameters=block.input, id=block.id
                            )
                            for block in response.content
                            if block.type == "tool_use"
                        ],
                        message={"role": "assistant", "content": response.content},
                    )
        except AuthenticationError:
            raise InvalidApiKeyError(
                "A chave de API da Anthropic é inválida ou expirou."
            )
        except BadRequestError as error:
            if "credit" in str(error).lower() or "balance" in str(error).lower():
                raise InsufficientCreditsError(
                    "Saldo insuficiente na conta da Anthropic."
                ) from error
            raise BrainProviderError(
                f"Erro na requisição para a Anthropic: {error}"
            ) from error
        except RateLimitError as error:
            raise InsufficientCreditsError(
                "Limite de requisições ou créditos atingido na Anthropic."
            ) from error
        except APIError as error:
            raise BrainProviderError(
                f"Erro inesperado na Anthropic: {error}"
            ) from error
