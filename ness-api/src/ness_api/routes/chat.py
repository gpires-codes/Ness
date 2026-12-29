import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any, Literal, Self
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, status
from keyring.errors import KeyringError
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.responses import StreamingResponse

from ness_api.brain.factory import (
    Capability,
    create_brain,
    list_brains,
    list_models,
)
from ness_api.core import (
    ActionFinished,
    ActionProgress,
    ActionStarted,
    Confirmations,
    Failed,
    FrontendAction,
    NeedsConfirmation,
    Orchestrator,
    Say,
)

router = APIRouter(prefix="/chat", tags=["Chat"])

MAX_HISTORY_MESSAGES = 50

# Nome do evento que o front reconhece como pedido de confirmação.
CONFIRMATION_EVENT = "ness.confirmation"
# Ação em andamento; acaba no TOOL_CALL_RESULT dela.
RUNNING_ACTION_EVENT = "ness.action"
confirmations = Confirmations()


class ChatMessage(BaseModel):
    model_config = ConfigDict(extra="ignore")

    # O front também envia os resultados das ações, como mensagens "tool".
    role: Literal["user", "assistant", "tool"]
    content: str | None = ""


class ChatRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    thread_id: str = Field(alias="threadId", min_length=1, max_length=128)
    run_id: str = Field(alias="runId", min_length=1, max_length=128)
    messages: list[ChatMessage] = Field(min_length=1)
    forwarded_props: dict[str, Any] = Field(
        default_factory=dict, alias="forwardedProps"
    )

    @model_validator(mode="after")
    def last_message_must_be_from_user(self) -> Self:
        if self.messages[-1].role != "user":
            raise ValueError("The last chat message must be from the user")
        if not (self.messages[-1].content or "").strip():
            raise ValueError("The last chat message cannot be blank")
        return self


def _recent_history(messages: list[ChatMessage]) -> list[dict[str, Any]]:
    """Últimas mensagens com texto, sempre começando por uma do usuário.

    As ações já feitas ficam de fora: a resposta da Ness conta o que aconteceu.
    """
    history = [
        message.model_dump()
        for message in messages
        if message.role != "tool" and message.content and message.content.strip()
    ][-MAX_HISTORY_MESSAGES:]
    while history[0]["role"] != "user":
        history.pop(0)
    return history


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def _action_events(event: ActionFinished | FrontendAction) -> str:
    """A ação entra na conversa já terminada, com o que aconteceu com ela."""
    if isinstance(event, FrontendAction):
        outcome = "unavailable"  # nenhuma interface executa ações ainda
    elif event.denied:
        outcome = "denied"
    else:
        outcome = "done" if event.ok else "failed"

    call = {"toolCallId": event.call_id}
    return "".join(
        [
            _sse({"type": "TOOL_CALL_START", **call, "toolCallName": event.name}),
            _sse(
                {
                    "type": "TOOL_CALL_ARGS",
                    **call,
                    "delta": json.dumps(event.parameters, ensure_ascii=False),
                }
            ),
            _sse({"type": "TOOL_CALL_END", **call}),
            _sse(
                {
                    "type": "TOOL_CALL_RESULT",
                    **call,
                    "messageId": str(uuid4()),
                    "content": json.dumps({"outcome": outcome}),
                }
            ),
        ]
    )


@router.get("/models")
def get_chat_models(
    capability: Capability = Query(default="chat"),
) -> list[dict[str, Any]]:
    return [
        {
            "id": model.id,
            "label": model.label,
            "provider": model.provider,
            "capabilities": model.capabilities,
        }
        for model in list_models(capability)
    ]


@router.post("")
async def stream_chat(request: ChatRequest):
    model_id = request.forwarded_props.get("model", "openai:gpt-4o-mini")
    if not isinstance(model_id, str) or model_id not in list_brains():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="The selected chat model is not supported",
        )

    try:
        # Em outra thread: carregar o provedor leva segundos e pararia o resto da
        # API, como os lembretes.
        brain = await asyncio.to_thread(create_brain, model_id)
    except KeyringError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Não foi possível acessar o cofre de credenciais do sistema.",
        ) from error
    except ValueError as error:
        model = next(model for model in list_models("chat") if model.id == model_id)
        provider = "OpenAI" if model.provider == "openai" else "Anthropic"
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Configure a chave de API da {provider} em Configurações.",
        ) from error

    orchestrator = Orchestrator(brain, confirmations=confirmations)
    messages = _recent_history(request.messages)
    run = {"threadId": request.thread_id, "runId": request.run_id}

    async def events() -> AsyncIterator[str]:
        yield _sse({"type": "RUN_STARTED", **run})
        message_id: str | None = None

        async for event in orchestrator.handle(messages):
            if isinstance(event, Say):
                if message_id is None:
                    message_id = str(uuid4())
                    yield _sse(
                        {
                            "type": "TEXT_MESSAGE_START",
                            "messageId": message_id,
                            "role": "assistant",
                        }
                    )
                yield _sse(
                    {
                        "type": "TEXT_MESSAGE_CONTENT",
                        "messageId": message_id,
                        "delta": event.text,
                    }
                )
                continue

            # O texto depois de uma ação é outra mensagem.
            if message_id is not None:
                yield _sse({"type": "TEXT_MESSAGE_END", "messageId": message_id})
                message_id = None

            if isinstance(event, NeedsConfirmation):
                yield _sse(
                    {
                        "type": "CUSTOM",
                        "name": CONFIRMATION_EVENT,
                        "value": {
                            "id": event.confirmation_id,
                            "name": event.name,
                            "parameters": event.parameters,
                        },
                    }
                )
            elif isinstance(event, ActionStarted | ActionProgress):
                yield _sse(
                    {
                        "type": "CUSTOM",
                        "name": RUNNING_ACTION_EVENT,
                        "value": {
                            "name": event.name,
                            "parameters": event.parameters,
                            "progress": event.progress
                            if isinstance(event, ActionProgress)
                            else None,
                        },
                    }
                )
            elif isinstance(event, ActionFinished | FrontendAction):
                yield _action_events(event)
            elif isinstance(event, Failed):
                yield _sse(
                    {
                        "type": "RUN_ERROR",
                        **run,
                        "code": event.code,
                        "message": event.message,
                    }
                )
                return

        if message_id is not None:
            yield _sse({"type": "TEXT_MESSAGE_END", "messageId": message_id})
        yield _sse({"type": "RUN_FINISHED", **run, "outcome": {"type": "success"}})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


class ConfirmationAnswer(BaseModel):
    approved: bool


@router.post(
    "/confirmations/{confirmation_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def answer_confirmation(confirmation_id: str, answer: ConfirmationAnswer) -> None:
    if not confirmations.answer(confirmation_id, answer.approved):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Este pedido não está mais esperando uma resposta.",
        )
