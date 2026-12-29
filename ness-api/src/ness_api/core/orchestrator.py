import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass
from typing import Any, Protocol

from ness_api.actions.permission import Autonomy, needs_permission
from ness_api.actions.progress import progress_listener
from ness_api.actions.registry import ACTIONS, Action
from ness_api.brain.base import (
    ActionCall,
    BrainStreamEvent,
    TextDelta,
    ToolCalls,
    action_result,
)

from .confirmations import Confirmations
from .events import (
    ActionFinished,
    ActionProgress,
    ActionStarted,
    CoreEvent,
    Failed,
    FrontendAction,
    NeedsConfirmation,
    Say,
)
from .exceptions import BrainException

logger = logging.getLogger(__name__)

# Chamadas ao modelo em uma resposta. Só existe para uma tarefa que nunca acaba não
# gastar sem limite.
MAX_STEPS = 25


class BrainLike(Protocol):
    def stream_response(
        self, messages: list[dict]
    ) -> AsyncIterator[BrainStreamEvent]: ...


@dataclass
class _Outcome:
    """O que o modelo fica sabendo sobre uma ação."""

    content: str = "Done."
    ok: bool = True
    needs_reply: bool = False


def _percent_listener(
    updates: asyncio.Queue[float | None],
) -> Callable[[float], None]:
    """Repassa à fila só o que muda a porcentagem; pode ser chamado de uma thread."""
    loop = asyncio.get_running_loop()
    last = -1

    def listen(fraction: float) -> None:
        nonlocal last
        percent = int(fraction * 100)
        if percent != last:
            last = percent
            loop.call_soon_threadsafe(updates.put_nowait, fraction)

    return listen


class Orchestrator:
    def __init__(
        self,
        brain: BrainLike,
        actions: dict[str, Action] | None = None,
        confirmations: Confirmations | None = None,
        max_steps: int = MAX_STEPS,
        autonomy: Autonomy = "ask",
    ) -> None:
        self.brain = brain
        self.actions = actions if actions is not None else ACTIONS
        self.confirmations = confirmations
        self.max_steps = max_steps
        self.autonomy = autonomy

    async def handle(self, messages: list[dict[str, Any]]) -> AsyncIterator[CoreEvent]:
        history = list(messages)

        for _ in range(self.max_steps):
            request: ToolCalls | None = None
            try:
                async for event in self.brain.stream_response(history):
                    if isinstance(event, TextDelta):
                        yield Say(event.text)
                    else:
                        request = event
            except BrainException as error:
                yield Failed(str(error), error.code)
                return
            except Exception:
                logger.exception("Unexpected error while streaming a response")
                yield Failed(
                    "Ocorreu um erro inesperado ao gerar a resposta.", "internal_error"
                )
                return

            if request is None:
                return

            history.append(request.message)
            needs_reply = False
            for call in request.actions:
                outcome = _Outcome()
                async for event in self._run_action(call, outcome):
                    yield event
                history.append(action_result(call, outcome.content, outcome.ok))
                needs_reply = needs_reply or outcome.needs_reply

            if not needs_reply:
                return

        yield Failed(
            "A Ness parou porque fez muitas ações seguidas. Se quiser, peça para ela "
            "continuar.",
            "step_limit",
        )

    async def _run_action(
        self, call: ActionCall, outcome: _Outcome
    ) -> AsyncIterator[CoreEvent]:
        def finished(ok: bool, **details: Any) -> ActionFinished:
            return ActionFinished(
                call.id,
                call.name,
                call.parameters,
                ok,
                result=outcome.content,
                **details,
            )

        def reply(content: str, ok: bool) -> None:
            outcome.content, outcome.ok, outcome.needs_reply = content, ok, True

        action = self.actions.get(call.name)
        if action is None:
            reply("This action does not exist.", ok=False)
            yield finished(ok=False, error="unknown action")
            return

        if action.location == "frontend":
            outcome.content, outcome.ok = "This action is not available yet.", False
            yield FrontendAction(call.id, call.name, call.parameters)
            return

        if action.risk == "blocked":
            reply("This action is blocked and cannot be executed.", ok=False)
            yield finished(ok=False, denied=True)
            return

        # Antes da permissão: ninguém precisa aprovar um pedido que não funciona.
        try:
            parameters = action.parse(call.parameters)
        except ValueError as error:
            reply(str(error), ok=False)
            yield finished(ok=False, error=str(error))
            return

        if needs_permission(action.risk, self.autonomy):
            approved = False
            if self.confirmations is not None:
                with self.confirmations.request() as (confirmation_id, answer):
                    yield NeedsConfirmation(
                        confirmation_id, call.name, call.parameters
                    )
                    approved = await answer
            if not approved:
                reply("The user denied this action. Do not try it again.", ok=False)
                yield finished(ok=False, denied=True)
                return

        assert action.executor is not None  # garantido por location == "backend"
        yield ActionStarted(call.id, call.name, call.parameters)
        updates: asyncio.Queue[float | None] = asyncio.Queue()
        with progress_listener(_percent_listener(updates)):
            task = asyncio.ensure_future(action.executor(**parameters))
        task.add_done_callback(lambda _: updates.put_nowait(None))
        try:
            while (progress := await updates.get()) is not None:
                yield ActionProgress(call.id, call.name, call.parameters, progress)
            result = task.result()
        except Exception as error:  # noqa: BLE001
            logger.exception("Action %s failed", call.name)
            reply(f"The action failed: {error}", ok=False)
            yield finished(ok=False, error=str(error))
            return
        finally:
            task.cancel()  # a conversa foi cancelada; se já terminou, não faz nada

        if result is None:  # ações tipo end_conversation não devolvem nada
            yield finished(ok=True)
            return

        if result.type == "requires_response":
            content = result.content
            if not isinstance(content, str):
                content = json.dumps(content, ensure_ascii=False)
            reply(content, ok=result.status)
        yield finished(ok=result.status)
