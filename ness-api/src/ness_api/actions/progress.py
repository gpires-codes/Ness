"""Progresso das ações, sem que elas precisem saber quem está ouvindo."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_listener: ContextVar[Callable[[float], None] | None] = ContextVar(
    "progress_listener", default=None
)


def report_progress(fraction: float) -> None:
    """Chamada pela ação, de 0 a 1. Funciona também dentro de `asyncio.to_thread`."""
    listener = _listener.get()
    if listener is not None:
        listener(min(max(fraction, 0.0), 1.0))


@contextmanager
def progress_listener(listener: Callable[[float], None]) -> Iterator[None]:
    """Vale para as tarefas criadas dentro do `with`, que copiam o contexto."""
    token = _listener.set(listener)
    try:
        yield
    finally:
        _listener.reset(token)
