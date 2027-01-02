import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any, Literal, Self
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Query, status
from keyring.errors import KeyringError
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from starlette.responses import StreamingResponse

from ness_api.actions import screen_control
from ness_api.actions.download import use_private_downloads
from ness_api.actions.permission import parse_autonomy
from ness_api.actions.registry import ACTIONS
from ness_api.brain.base import ActionCall, action_result, past_actions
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
from ness_api.search import use_search

router = APIRouter(prefix="/chat", tags=["Chat"])

MAX_HISTORY_MESSAGES = 50
# As ações anteriores vão de novo ao modelo em toda mensagem, e isso custa.
MAX_PAST_ACTIONS = 20
MAX_RESULT_LENGTH = 1000
MAX_SAVED_ADDRESSES = 60

# Nome do evento que o front reconhece como pedido de confirmação.
CONFIRMATION_EVENT = "ness.confirmation"
# Ação em andamento; acaba no TOOL_CALL_RESULT dela.
RUNNING_ACTION_EVENT = "ness.action"
confirmations = Confirmations()

MAX_CONVERSATIONS_WITH_PROGRAMS = 50
# Os programas que a pessoa deixou a Ness controlar em cada conversa.
_programs: dict[str, set[str]] = {}


class PastCallFunction(BaseModel):
    name: str
    arguments: str = "{}"


class PastCall(BaseModel):
    id: str
    function: PastCallFunction


class ChatMessage(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    # O front também envia os resultados das ações, como mensagens "tool".
    role: Literal["user", "assistant", "tool"]
    content: str | None = ""
    tool_calls: list[PastCall] = Field(default_factory=list, alias="toolCalls")
    tool_call_id: str | None = Field(default=None, alias="toolCallId")


class ActionOutcome(BaseModel):
    """Conteúdo de uma mensagem "tool": o que a conversa guarda de uma ação."""

    # "started": continua em segundo plano, depois da resposta.
    outcome: Literal["done", "started", "denied", "failed", "unavailable"]
    # Conversas salvas antes de a Ness lembrar das ações não têm este campo.
    result: str = ""
    # À parte: o resultado é cortado, e um deles poderia sumir.
    addresses: list[str] = []
    sites: list[str] = []

    def for_model(self) -> str:
        if self.outcome == "denied":
            # O "não tente de novo" da hora não vale para um novo pedido.
            return "The user denied this action then. It may be tried if asked again."
        return self.result or f"Outcome: {self.outcome}."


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


def _past_actions(
    messages: list[ChatMessage],
) -> dict[int, list[tuple[ActionCall, ActionOutcome]]]:
    """As últimas ações da conversa, pela posição da mensagem que as pediu.

    Uma sem resultado fica de fora: os provedores recusam a conversa inteira por
    causa dela.
    """
    waiting: dict[str | None, tuple[int, ActionCall]] = {}
    finished: list[tuple[int, ActionCall, ActionOutcome]] = []
    for position, message in enumerate(messages):
        for call in message.tool_calls:
            try:
                parameters = json.loads(call.function.arguments or "{}")
            except json.JSONDecodeError:
                continue
            if isinstance(parameters, dict):
                action = ActionCall(call.function.name, parameters)
                waiting[call.id] = position, action
        if message.role == "tool" and message.tool_call_id in waiting:
            try:
                outcome = ActionOutcome.model_validate_json(message.content or "")
            except ValidationError:
                continue
            finished.append((*waiting.pop(message.tool_call_id), outcome))

    actions: dict[int, list[tuple[ActionCall, ActionOutcome]]] = {}
    for number, (position, call, outcome) in enumerate(finished[-MAX_PAST_ACTIONS:]):
        # Um id novo: a conversa pode ter começado em outro provedor, e cada um tem
        # as suas regras para eles.
        call.id = f"past_{number}"
        actions.setdefault(position, []).append((call, outcome))
    return actions


def _recent_history(messages: list[ChatMessage]) -> list[dict[str, Any]]:
    """Últimas mensagens, com as ações feitas nelas e o que cada uma devolveu. Sempre
    começa por uma do usuário."""
    past = _past_actions(messages)
    # Cada grupo é uma mensagem e os resultados dela, que não podem se separar.
    groups: list[list[dict[str, Any]]] = []
    for position, message in enumerate(messages):
        text = message.content or ""
        if actions := past.get(position):
            results = [
                action_result(
                    call, outcome.for_model(), outcome.outcome in ("done", "started")
                )
                for call, outcome in actions
            ]
            calls = [call for call, _ in actions]
            groups.append([past_actions(text, calls), *results])
        elif message.role != "tool" and text.strip():
            groups.append([{"role": message.role, "content": text}])

    groups = groups[-MAX_HISTORY_MESSAGES:]
    while groups[0][0]["role"] != "user":
        groups.pop(0)
    return [message for group in groups for message in group]


def _has_private(messages: list[ChatMessage]) -> bool:
    """Na conversa toda: a Ness pode ter repetido em uma resposta o que leu antes das
    mensagens que ainda vão ao modelo."""
    names = {call.function.name for message in messages for call in message.tool_calls}
    return any(ACTIONS[name].reads_private for name in names & ACTIONS.keys())


def _known_addresses(messages: list[ChatMessage]) -> tuple[set[str], set[str]]:
    """Os endereços que vieram de pesquisas e de páginas lidas em toda a conversa, e os
    sites só das pesquisas."""
    addresses: set[str] = set()
    sites: set[str] = set()
    for message in messages:
        if message.role == "tool":
            try:
                outcome = ActionOutcome.model_validate_json(message.content or "")
            except ValidationError:
                continue
            addresses.update(outcome.addresses)
            sites.update(outcome.sites)
    return addresses, sites


def _allowed_programs(thread_id: str) -> set[str]:
    """Só na memória: ao reabrir a Ness, ela pergunta de novo."""
    programs = _programs.pop(thread_id, set())
    _programs[thread_id] = programs  # no fim: saem as que não são usadas há mais tempo
    while len(_programs) > MAX_CONVERSATIONS_WITH_PROGRAMS:
        del _programs[next(iter(_programs))]
    return programs


def _shorten(text: str) -> str:
    if len(text) <= MAX_RESULT_LENGTH:
        return text
    return f"{text[:MAX_RESULT_LENGTH]}… [cut: call the action again to see the rest]"


def _sse(event: dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def _action_events(event: ActionFinished | FrontendAction) -> str:
    """A ação entra na conversa já terminada, com o que aconteceu com ela."""
    if isinstance(event, FrontendAction):
        # Nenhuma interface executa ações ainda.
        outcome = ActionOutcome(outcome="unavailable")
    elif event.denied:
        outcome = ActionOutcome(outcome="denied")
    else:
        finished = "started" if event.continues else "done"
        outcome = ActionOutcome(
            outcome=finished if event.ok else "failed",
            result=_shorten(event.result),
            addresses=event.addresses[:MAX_SAVED_ADDRESSES],
            sites=event.sites[:MAX_SAVED_ADDRESSES],
        )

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
                    "content": outcome.model_dump_json(exclude_defaults=True),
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
    model_id = request.forwarded_props.get("model", "openai:gpt-6-luna")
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

    addresses, sites = _known_addresses(request.messages)
    orchestrator = Orchestrator(
        brain,
        confirmations=confirmations,
        autonomy=parse_autonomy(request.forwarded_props.get("autonomy")),
        has_private=_has_private(request.messages),
        addresses=addresses,
        sites=sites,
        programs=_allowed_programs(request.thread_id),
    )
    messages = _recent_history(request.messages)
    run = {"threadId": request.thread_id, "runId": request.run_id}

    async def events() -> AsyncIterator[str]:
        # Aqui dentro: vale só para esta resposta e para as ações dela.
        use_search(request.forwarded_props.get("search"), model_id.partition(":")[0])
        # Uma conversa anônima não deixa nada em arquivo.
        is_saved = request.forwarded_props.get("anonymous") is False
        screen_control.start_task(is_saved)
        use_private_downloads(not is_saved)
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
                screen_control.expect_mouse()
                yield _sse(
                    {
                        "type": "CUSTOM",
                        "name": CONFIRMATION_EVENT,
                        "value": {
                            "id": event.confirmation_id,
                            "name": event.name,
                            "parameters": event.parameters,
                            "mayLeak": event.may_leak,
                            "isLocal": event.is_local,
                            "manyFiles": event.many_files,
                            "highRisk": event.high_risk,
                            "program": event.program,
                            "wholeConversation": event.whole_conversation,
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


@router.post("/confirmations/{confirmation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def answer_confirmation(confirmation_id: str, answer: ConfirmationAnswer) -> None:
    if not confirmations.answer(confirmation_id, answer.approved):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Este pedido não está mais esperando uma resposta.",
        )
