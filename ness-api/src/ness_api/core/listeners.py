"""Avisa quem acompanha uma lista que ela mudou."""

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager


class Listeners:
    """Sem travas: usar só na thread do servidor."""

    def __init__(self) -> None:
        self._events: set[asyncio.Event] = set()

    @contextmanager
    def listen(self) -> Iterator[asyncio.Event]:
        changed = asyncio.Event()
        self._events.add(changed)
        try:
            yield changed
        finally:
            self._events.discard(changed)

    def notify(self) -> None:
        for changed in self._events:
            changed.set()
