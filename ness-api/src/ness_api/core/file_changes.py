"""O que a Ness mudou nos arquivos, para poder desfazer."""

import logging
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field, TypeAdapter

from ness_api.core.storage import set_aside, write_atomic

logger = logging.getLogger(__name__)

MAX_CHANGES = 50


class Step(BaseModel):
    kind: Literal["created", "moved", "trashed"]
    # Onde o item estava, ou a pasta criada.
    original: Path
    # Onde ele ficou. Sem isso, só a pessoa consegue tirá-lo da Lixeira.
    now: Path | None = None


class Change(BaseModel):
    """Tudo o que uma ação fez, na ordem."""

    steps: list[Step]
    at: AwareDatetime = Field(default_factory=lambda: datetime.now(UTC))


_change_list = TypeAdapter(list[Change])


class FileChanges:
    def __init__(self) -> None:
        self._items: list[Change] = []
        self._path: Path | None = None
        self._file_is_safe = True

    def load(self, path: Path | None) -> None:
        """Lê as mudanças salvas. Sem `path`, elas ficam só na memória.

        Nunca falha: um arquivo ruim não pode impedir a Ness de abrir.
        """
        self._path, self._items, self._file_is_safe = path, [], True
        if path is None:
            return
        try:
            self._items = _change_list.validate_json(path.read_bytes())
        except FileNotFoundError:
            pass
        except OSError, ValueError:
            logger.exception("Could not read the file changes")
            self._file_is_safe = set_aside(path, datetime.now(UTC))

    def __len__(self) -> int:
        return len(self._items)

    def add(self, steps: list[Step]) -> None:
        if steps:
            self._items = [*self._items, Change(steps=steps)][-MAX_CHANGES:]
            self._save()

    def last(self) -> Change | None:
        return self._items[-1] if self._items else None

    def replace_last(self, steps: list[Step]) -> None:
        """Deixa só o que falta desfazer da última; sem nada, ela sai da lista."""
        *others, last = self._items
        self._items = (
            [*others, last.model_copy(update={"steps": steps})] if steps else others
        )
        self._save()

    def _save(self) -> None:
        if self._path is None or not self._file_is_safe:
            return
        try:
            write_atomic(self._path, _change_list.dump_json(self._items))
        except OSError:
            # A mudança já foi feita: dizer que ela falhou seria mentira.
            logger.exception("Could not save the file changes")


file_changes = FileChanges()
