import asyncio
import json
import logging
from collections.abc import AsyncIterator, Callable, Iterable
from dataclasses import dataclass
from typing import Any, Protocol

from ness_api.actions.network import is_local_address
from ness_api.actions.permission import (
    Autonomy,
    find_addresses,
    is_known_address,
    is_trusted_site,
    needs_permission,
)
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
# Mexer em mais arquivos que isso em uma resposta pede permissão no Equilibrado.
MANY_CHANGES = 10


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
        has_private: bool = False,
        addresses: Iterable[str] = (),
        sites: Iterable[str] = (),
        programs: set[str] | None = None,
    ) -> None:
        """`has_private`: a conversa já tem conteúdo de um arquivo ou de um site.
        `addresses`: os que vieram de resultados anteriores. `sites`: os que vieram de
        pesquisas. `programs`: os que a pessoa deixou controlar nesta conversa; os
        novos entram nele."""
        self.brain = brain
        self.actions = actions if actions is not None else ACTIONS
        self.confirmations = confirmations
        self.max_steps = max_steps
        self.autonomy = autonomy
        self.has_private = has_private
        self.addresses = set(addresses)
        self.sites = set(sites)
        # Arquivos em que a resposta já mexeu desde a última permissão. Sem somar, um
        # por vez passaria do limite sem perguntar.
        self._changes = 0
        self._programs = programs if programs is not None else set()

    async def handle(self, messages: list[dict[str, Any]]) -> AsyncIterator[CoreEvent]:
        history = list(messages)
        user_text = "\n".join(
            str(message["content"]) for message in messages if message["role"] == "user"
        )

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
                async for event in self._run_action(call, outcome, user_text):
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
        self, call: ActionCall, outcome: _Outcome, user_text: str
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

        # Um risco que depende dos parâmetros nunca é "blocked": a ação os recusa.
        if action.risk == "blocked":
            reply("This action is blocked and cannot be executed.", ok=False)
            yield finished(ok=False, denied=True)
            return

        # Antes da permissão: ninguém precisa aprovar um pedido que não funciona.
        try:
            parameters = action.parse(call.parameters)
            risk = action.risk_of(parameters)
        except ValueError as error:
            reply(str(error), ok=False)
            yield finished(ok=False, error=str(error))
            return

        may_leak = is_local = False
        if action.address is not None:
            url = str(parameters[action.address])
            if not is_known_address(url, user_text):
                # Um site também pode ter um link para o roteador.
                is_local = is_local_address(url)
                may_leak = (
                    self.has_private
                    and url.rstrip("/") not in self.addresses
                    and not (
                        self.autonomy == "autonomous"
                        and is_trusted_site(url, user_text, self.sites)
                    )
                )
        program = action.program(parameters) if action.program else None
        changes = action.changes(parameters) if action.changes else 0
        many_files = None
        if risk == "low" and changes and self._changes + changes > MANY_CHANGES:
            if not needs_permission(risk, self.autonomy):
                many_files = self._changes + changes
            risk = "medium"
        whole_conversation = (
            program is not None and risk == "medium" and self.autonomy == "balanced"
        )
        asks = needs_permission(risk, self.autonomy) and not (
            whole_conversation and program in self._programs
        )
        if may_leak or is_local or asks:
            approved = False
            if self.confirmations is not None:
                with self.confirmations.request() as (confirmation_id, answer):
                    yield NeedsConfirmation(
                        confirmation_id,
                        call.name,
                        call.parameters,
                        may_leak,
                        is_local,
                        many_files,
                        risk == "high",
                        program,
                        whole_conversation,
                    )
                    approved = await answer
            if not approved:
                reply("The user denied this action. Do not try it again.", ok=False)
                yield finished(ok=False, denied=True)
                return
            self._changes = 0
            if whole_conversation and program is not None:
                self._programs.add(program)
        else:
            self._changes += changes

        assert action.executor is not None  # garantido por location == "backend"
        self.has_private = self.has_private or action.reads_private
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
        addresses: list[str] = []
        if action.gives_addresses and result.status:
            addresses = find_addresses(outcome.content)
            self.addresses.update(addresses)
        self.sites.update(result.sites)
        yield finished(
            ok=result.status,
            addresses=addresses,
            sites=list(result.sites),
            continues=result.continues,
        )
