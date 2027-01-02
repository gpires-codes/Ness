"""Downloads que continuam depois da resposta que os começou.

Tudo aqui roda na thread do servidor, sem travas: chamar só de código async.
"""

import logging
from collections.abc import AsyncIterator, Callable
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, TypeAdapter

from ness_api.core.listeners import Listeners
from ness_api.core.storage import write_atomic

logger = logging.getLogger(__name__)

# Os terminados saem quando a pessoa os dispensa; ninguém precisa ver mais que isto.
MAX_FINISHED = 10
# O começo e o fim do nome de um arquivo ainda incompleto.
PARTIAL_PREFIX, PARTIAL_SUFFIX = "ness-", ".part"

_path_list = TypeAdapter(list[Path])


class Download(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    name: str
    state: Literal["running", "done", "failed"] = "running"
    # De 0 a 1, ou None se o site não disse o tamanho.
    progress: float | None = None
    error: str = ""
    # De uma conversa anônima: o nome não pode ir para as notificações do Windows.
    is_private: bool = False


class Downloads:
    def __init__(self) -> None:
        self._items: dict[str, Download] = {}
        self._cancel: dict[str, Callable[[], None]] = {}
        self._listeners = Listeners()
        self._partials: list[Path] = []
        self._path: Path | None = None

    def load(self, path: Path | None) -> None:
        """Apaga o que ficou pela metade quando a Ness fechou. `path` guarda quais são
        esses arquivos; sem ele, ficam só na memória.

        Nunca falha: um arquivo ruim não pode impedir a Ness de abrir.
        """
        self._path, self._partials = path, []
        if path is None:
            return
        try:
            partials = _path_list.validate_json(path.read_bytes())
        except FileNotFoundError:
            return
        except OSError, ValueError:
            logger.exception("Could not read the unfinished downloads")
            return
        for partial in partials:
            # Só o que a própria Ness criou, mesmo que alguém mude a lista.
            if not (
                partial.name.startswith(PARTIAL_PREFIX)
                and partial.name.endswith(PARTIAL_SUFFIX)
            ):
                continue
            try:
                partial.unlink(missing_ok=True)
            except OSError:
                self._partials.append(partial)  # em uso; fica para a próxima vez
        self._save()

    def add_partial(self, partial: Path) -> None:
        self._partials.append(partial)
        self._save()

    def remove_partial(self, partial: Path) -> None:
        if partial in self._partials:
            self._partials.remove(partial)
            self._save()

    def _save(self) -> None:
        if self._path is None:
            return
        try:
            write_atomic(self._path, _path_list.dump_json(self._partials))
        except OSError:
            # Só serve para a limpeza: o download não pode falhar por isso.
            logger.exception("Could not save the unfinished downloads")

    def all(self) -> list[Download]:
        """Do mais antigo para o mais novo."""
        return list(self._items.values())

    def add(
        self,
        name: str,
        progress: float | None,
        cancel: Callable[[], None],
        is_private: bool = False,
    ) -> str:
        download = Download(
            id=str(uuid4()), name=name, progress=progress, is_private=is_private
        )
        self._items[download.id] = download
        self._cancel[download.id] = cancel
        self._listeners.notify()
        return download.id

    def advance(self, download_id: str, progress: float) -> None:
        self._update(download_id, progress=progress)

    def finish(self, download_id: str, name: str) -> None:
        """`name` pode ter mudado, para não substituir outro arquivo."""
        self._end(download_id, state="done", name=name)

    def fail(self, download_id: str, error: str) -> None:
        self._end(download_id, state="failed", error=error)

    def remove(self, download_id: str) -> bool:
        """Cancela ou dispensa. Devolve False se o download não está mais na lista."""
        if self._items.pop(download_id, None) is None:
            return False
        if cancel := self._cancel.pop(download_id, None):
            cancel()
        self._listeners.notify()
        return True

    async def watch(self) -> AsyncIterator[list[Download]]:
        """A lista inteira agora e a cada mudança."""
        with self._listeners.listen() as changed:
            while True:
                changed.clear()
                yield self.all()
                await changed.wait()

    def _update(self, download_id: str, **changes: object) -> None:
        # Um que foi cancelado ainda pode mandar notícias.
        if download := self._items.get(download_id):
            self._items[download_id] = download.model_copy(update=changes)
            self._listeners.notify()

    def _end(self, download_id: str, **changes: object) -> None:
        self._cancel.pop(download_id, None)
        self._update(download_id, progress=None, **changes)
        finished = [item.id for item in self._items.values() if item.state != "running"]
        for old in finished[:-MAX_FINISHED]:
            del self._items[old]


downloads = Downloads()
