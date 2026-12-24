import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import uuid4


class Confirmations:
    """Pedidos de confirmação que esperam uma resposta do usuário."""

    def __init__(self) -> None:
        self._pending: dict[str, asyncio.Future[bool]] = {}

    @contextmanager
    def request(self) -> Iterator[tuple[str, asyncio.Future[bool]]]:
        """O pedido só vale dentro do `with`: cancelar a conversa o descarta."""
        confirmation_id = str(uuid4())
        answer = asyncio.get_running_loop().create_future()
        self._pending[confirmation_id] = answer
        try:
            yield confirmation_id, answer
        finally:
            del self._pending[confirmation_id]

    def answer(self, confirmation_id: str, approved: bool) -> bool:
        """Devolve False se o pedido não existe mais ou já foi respondido."""
        pending = self._pending.get(confirmation_id)
        if pending is None or pending.done():
            return False
        pending.set_result(approved)
        return True
