"""Conversas salvas, uma por arquivo.

As mensagens ficam no formato da tela, que só o front conhece: aqui elas são
guardadas como vieram. As rotas rodam em threads, por isso a trava.
"""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict

from ness_api.core.storage import set_aside, write_atomic

logger = logging.getLogger(__name__)

MAX_BYTES = 20 * 1024 * 1024
MAX_TITLE_LENGTH = 80

Message = dict[str, Any]


class ConversationSummary(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: UUID
    title: str  # vazio quando a primeira mensagem não tem texto
    created_at: AwareDatetime  # sempre em UTC
    updated_at: AwareDatetime


class Conversation(ConversationSummary):
    version: Literal[1] = 1  # do formato do arquivo
    messages: list[Message]

    def summary(self) -> ConversationSummary:
        return ConversationSummary(
            id=self.id,
            title=self.title,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )


class ConversationTooLarge(Exception):
    """A conversa passou de `MAX_BYTES`."""


class UnreadableConversation(Exception):
    """O arquivo existe, mas não é uma conversa."""


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _title(messages: list[Message]) -> str:
    """O começo da primeira mensagem do usuário, em uma linha."""
    first = next((item for item in messages if item.get("role") == "user"), {})
    parts = first.get("parts")
    texts = [
        part["content"]
        for part in (parts if isinstance(parts, list) else [])
        if isinstance(part, dict)
        and part.get("type") == "text"
        and isinstance(part.get("content"), str)
    ]
    title = " ".join(" ".join(texts).split())
    if len(title) <= MAX_TITLE_LENGTH:
        return title
    return title[: MAX_TITLE_LENGTH - 1].rstrip() + "…"


class Conversations:
    def __init__(self, now: Callable[[], datetime] = _utc_now) -> None:
        self.now = now
        self._lock = Lock()
        self._folder: Path | None = None
        self._summaries: dict[UUID, ConversationSummary] | None = None
        self._deleted: set[UUID] = set()

    def open(self, folder: Path | None) -> None:
        """Escolhe a pasta. Sem ela, nada é salvo."""
        with self._lock:
            self._folder = folder
            self._summaries = None
            self._deleted = set()

    def all(self) -> list[ConversationSummary]:
        """Da mais recente para a mais antiga."""
        with self._lock:
            return sorted(
                self._load_summaries().values(),
                key=lambda summary: summary.updated_at,
                reverse=True,
            )

    def get(self, conversation_id: UUID) -> Conversation | None:
        with self._lock:
            if self._folder is None:
                return None
            try:
                return self._read(self._path(self._folder, conversation_id))
            except FileNotFoundError:
                return None
            except UnreadableConversation:
                if self._summaries is not None:
                    self._summaries.pop(conversation_id, None)
                raise

    def save(
        self, conversation_id: UUID, messages: list[Message]
    ) -> ConversationSummary | None:
        """Devolve None se a conversa já foi apagada.

        Uma gravação atrasada, pedida antes de apagar, a traria de volta.
        """
        with self._lock:
            if conversation_id in self._deleted:
                return None
            summaries = self._load_summaries()
            saved = summaries.get(conversation_id)
            now = self.now()
            conversation = Conversation(
                id=conversation_id,
                title=_title(messages),
                created_at=saved.created_at if saved else now,
                updated_at=now,
                messages=messages,
            )
            if self._folder is None:
                return conversation.summary()

            path = self._path(self._folder, conversation_id)
            if saved is None and path.exists():
                raise OSError("The saved conversation could not be read")
            data = conversation.model_dump_json().encode()
            if len(data) > MAX_BYTES:
                raise ConversationTooLarge
            write_atomic(path, data)
            summaries[conversation_id] = conversation.summary()
            return summaries[conversation_id]

    def remove(self, conversation_id: UUID) -> bool:
        """Apaga de vez. Devolve False se a conversa não existe."""
        with self._lock:
            found = False
            if self._folder is not None:
                path = self._path(self._folder, conversation_id)
                try:
                    path.unlink()
                    found = True
                except FileNotFoundError:
                    pass
                # Sobra de uma queda no meio da gravação, com o mesmo texto.
                path.with_suffix(".tmp").unlink(missing_ok=True)
            self._deleted.add(conversation_id)
            if self._summaries is not None:
                self._summaries.pop(conversation_id, None)
            return found

    @staticmethod
    def _path(folder: Path, conversation_id: UUID) -> Path:
        # Só um UUID chega aqui, então o nome nunca aponta para fora da pasta.
        return folder / f"{conversation_id}.json"

    def _read(self, path: Path) -> Conversation:
        data = path.read_bytes()
        try:
            return Conversation.model_validate_json(data)
        except ValueError as error:
            logger.exception("Could not read the conversation %s", path.name)
            set_aside(path, self.now())
            raise UnreadableConversation from error

    def _load_summaries(self) -> dict[UUID, ConversationSummary]:
        """Lê todos os arquivos na primeira vez; depois, vale a memória."""
        if self._summaries is not None:
            return self._summaries
        summaries: dict[UUID, ConversationSummary] = {}
        complete = True
        for path in list(self._folder.glob("*.json")) if self._folder else []:
            try:
                conversation_id = UUID(path.stem)
            except ValueError:
                continue  # a cópia de um arquivo ilegível, por exemplo
            try:
                summaries[conversation_id] = self._read(path).summary()
            except UnreadableConversation:
                continue
            except OSError:
                # Pode ser passageiro, como um antivírus: tentar na próxima.
                logger.exception("Could not open the conversation %s", path.name)
                complete = False
        if complete:
            self._summaries = summaries
        return summaries


conversations = Conversations()
