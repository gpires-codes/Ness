"""Lembretes e timers: guarda, avisa na hora e conta a quem estiver ouvindo.

Tudo aqui roda na thread do servidor, sem travas: chamar só de código async.
"""

import asyncio
import logging
import os
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import AwareDatetime, BaseModel, ConfigDict, TypeAdapter

logger = logging.getLogger(__name__)

SNOOZE = timedelta(minutes=5)
# Um sono longo erraria a hora se o computador suspendesse ou o relógio mudasse.
MAX_SLEEP_SECONDS = 30


class Reminder(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    text: str
    due_at: AwareDatetime  # sempre em UTC
    state: Literal["pending", "fired"] = "pending"


_reminder_list = TypeAdapter(list[Reminder])


def _utc_now() -> datetime:
    return datetime.now(UTC)


class Reminders:
    def __init__(self, now: Callable[[], datetime] = _utc_now) -> None:
        self.now = now
        self._items: dict[str, Reminder] = {}
        self._path: Path | None = None
        self._file_is_safe = True
        self._listeners: set[asyncio.Event] = set()

    def load(self, path: Path | None) -> None:
        """Lê os lembretes salvos. Sem `path`, eles ficam só na memória.

        Nunca falha: um arquivo ruim não pode impedir a Ness de abrir.
        """
        self._path = path
        self._items = {}
        self._file_is_safe = True
        if path is None:
            return
        try:
            saved = _reminder_list.validate_json(path.read_bytes())
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            logger.exception("Could not read the reminders")
            self._set_aside(path)
            return
        self._items = {reminder.id: reminder for reminder in saved}

    def _set_aside(self, path: Path) -> None:
        copy = path.with_name(f"{path.stem}.corrupt-{self.now():%Y%m%d-%H%M%S}.json")
        try:
            os.replace(path, copy)
        except OSError:
            # O arquivo continua lá: salvar por cima apagaria os lembretes dele.
            logger.exception("Could not set the unreadable reminders aside")
            self._file_is_safe = False

    def all(self) -> list[Reminder]:
        return sorted(self._items.values(), key=lambda reminder: reminder.due_at)

    def create(self, text: str, due_at: datetime) -> Reminder:
        reminder = Reminder(id=str(uuid4()), text=text, due_at=due_at.astimezone(UTC))
        self._change({**self._items, reminder.id: reminder})
        return reminder

    def snooze(self, reminder_id: str) -> bool:
        """Devolve False se o lembrete não existe ou não está avisando."""
        reminder = self._items.get(reminder_id)
        if reminder is None or reminder.state != "fired":
            return False
        later = reminder.model_copy(
            update={"due_at": self.now() + SNOOZE, "state": "pending"}
        )
        self._change({**self._items, reminder_id: later})
        return True

    def remove(self, reminder_id: str) -> bool:
        """Cancela ou dispensa. Devolve False se o lembrete não existe mais."""
        if reminder_id not in self._items:
            return False
        self._change(
            {key: item for key, item in self._items.items() if key != reminder_id}
        )
        return True

    def fire_due(self) -> None:
        now = self.now()
        due = {
            reminder.id: reminder.model_copy(update={"state": "fired"})
            for reminder in self._items.values()
            if reminder.state == "pending" and reminder.due_at <= now
        }
        if not due:
            return
        items = {**self._items, **due}
        try:
            self._change(items)
        except OSError:
            # Avisar importa mais que salvar; na próxima abertura avisa de novo.
            logger.exception("Could not save the reminders")
            self._items = items
            self._notify()

    async def run(self) -> None:
        """Avisa cada lembrete na hora dele, inclusive os que já venceram."""
        with self._listen() as changed:
            while True:
                self.fire_due()
                changed.clear()
                try:
                    await asyncio.wait_for(changed.wait(), self._sleep_seconds())
                except TimeoutError:
                    pass

    def _sleep_seconds(self) -> float:
        now = self.now()
        waits = [
            (reminder.due_at - now).total_seconds()
            for reminder in self._items.values()
            if reminder.state == "pending"
        ]
        return max(0, min([MAX_SLEEP_SECONDS, *waits]))

    async def watch(self) -> AsyncIterator[list[Reminder]]:
        """A lista inteira agora e a cada mudança."""
        with self._listen() as changed:
            while True:
                changed.clear()
                yield self.all()
                await changed.wait()

    @contextmanager
    def _listen(self) -> Iterator[asyncio.Event]:
        changed = asyncio.Event()
        self._listeners.add(changed)
        try:
            yield changed
        finally:
            self._listeners.discard(changed)

    def _notify(self) -> None:
        for changed in self._listeners:
            changed.set()

    def _change(self, items: dict[str, Reminder]) -> None:
        # Salva a cada mudança, e antes de valer: o app encerra a API à força,
        # então não há um "salvar ao sair", e um erro não promete o que se perde.
        self._save(items)
        self._items = items
        self._notify()

    def _save(self, items: dict[str, Reminder]) -> None:
        if self._path is None:
            return
        if not self._file_is_safe:
            raise OSError("The saved reminders could not be read")
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self._path.with_suffix(".tmp")
        with temporary.open("wb") as file:
            file.write(_reminder_list.dump_json(list(items.values()), indent=2))
            file.flush()
            os.fsync(file.fileno())
        os.replace(temporary, self._path)


reminders = Reminders()
