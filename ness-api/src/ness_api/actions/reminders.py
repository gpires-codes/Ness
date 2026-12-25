"""Ações de lembretes e timers. Um timer é um lembrete com prazo curto."""

from datetime import date, datetime, timedelta
from typing import Annotated

from pydantic import Field

from ness_api.core.reminders import Reminder, reminders

from .registry import ActionResult

MIN_DELAY = timedelta(seconds=1)


def _refuse(problem: str) -> ActionResult:
    return ActionResult(type="requires_response", status=False, content=problem)


def _local(moment: datetime) -> str:
    return moment.astimezone().isoformat(timespec="seconds")


def _describe(reminder: Reminder) -> dict[str, str]:
    return {
        "id": reminder.id,
        "text": reminder.text,
        "due_at": _local(reminder.due_at),
        "state": reminder.state,
    }


def _parse_local(at: str) -> datetime:
    """ValueError se não for data com hora; sem fuso, vale o do computador."""
    try:
        date.fromisoformat(at)
    except ValueError:
        return datetime.fromisoformat(at).astimezone()
    raise ValueError("the time is missing")  # viraria meia-noite em silêncio


async def create_reminder(
    text: Annotated[
        str, Field(description="O que lembrar, curto e sem a hora: 'Tirar o bolo'")
    ],
    in_seconds: Annotated[
        int | None,
        Field(description="Prazo em segundos a partir de agora: 20 minutos é 1200"),
    ] = None,
    at: Annotated[
        str | None,
        Field(description="Data e hora locais, sem fuso, como 2026-01-31T09:00"),
    ] = None,
) -> ActionResult:
    """Cria um lembrete ou timer, que avisa o usuário na hora marcada.

    Use in_seconds para prazos ("em 20 minutos") ou at para horários ("amanhã às
    9h"), nunca os dois.
    """
    text = text.strip()
    if not text:
        return _refuse("The text is empty. Say what to remind the user about.")
    at = at.strip() if at else None
    if (in_seconds is None) == (not at):
        return _refuse("Send either in_seconds or at, and only one of them.")

    now = reminders.now()
    try:
        if at:
            due_at = _parse_local(at)
        else:
            due_at = now + timedelta(seconds=in_seconds or 0)
        too_soon = due_at < now + MIN_DELAY
        due_text = _local(due_at)
    except (ValueError, OverflowError, OSError):
        # OverflowError e OSError: datas que o sistema não sabe representar.
        return _refuse(
            "Invalid date. Use a real local date and time, like 2026-01-31T09:00."
        )
    if too_soon:
        return _refuse(
            f"The reminder must be in the future, but {due_text} is not: "
            f"it is now {_local(now)}."
        )

    reminder = reminders.create(text, due_at)
    return ActionResult(
        type="requires_response", status=True, content=_describe(reminder)
    )


async def list_reminders() -> ActionResult:
    """Lista os lembretes e timers do usuário, com o id e a hora local de cada um.

    O estado é pending (ainda vai avisar) ou fired (já venceu e está avisando).
    """
    return ActionResult(
        type="requires_response",
        status=True,
        content=[_describe(reminder) for reminder in reminders.all()],
    )


async def cancel_reminder(
    reminder_id: Annotated[str, Field(description="O id devolvido por list_reminders")],
) -> ActionResult:
    """Cancela um lembrete ou timer.

    Chame list_reminders antes para descobrir o id: ids de mensagens anteriores
    não ficam na conversa.
    """
    if not reminders.remove(reminder_id):
        return _refuse("No reminder has this id. Call list_reminders to find it.")
    return ActionResult(
        type="requires_response", status=True, content="The reminder was cancelled."
    )
