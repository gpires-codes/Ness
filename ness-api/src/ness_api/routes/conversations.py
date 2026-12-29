from uuid import UUID

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from ness_api.core.conversations import (
    Conversation,
    ConversationSummary,
    ConversationTooLarge,
    Message,
    UnreadableConversation,
    conversations,
)

# Rotas comuns de propósito: rodam em outra thread, e gravar uma conversa longa
# não trava a resposta que está chegando.
router = APIRouter(prefix="/conversations", tags=["Conversations"])


class ConversationContent(BaseModel):
    messages: list[Message] = Field(min_length=1)


def _not_found() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail="Esta conversa não existe mais.",
    )


def _unavailable(problem: str, error: OSError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=f"Não foi possível {problem}: {error}",
    )


@router.get("")
def list_conversations() -> list[ConversationSummary]:
    """Sem as mensagens, da mais recente para a mais antiga."""
    try:
        return conversations.all()
    except OSError as error:
        raise _unavailable("ler as conversas", error) from error


@router.get("/{conversation_id}")
def get_conversation(conversation_id: UUID) -> Conversation:
    try:
        conversation = conversations.get(conversation_id)
    except UnreadableConversation as error:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="O arquivo desta conversa está danificado e não pôde ser lido.",
        ) from error
    except OSError as error:
        raise _unavailable("ler a conversa", error) from error
    if conversation is None:
        raise _not_found()
    return conversation


@router.put("/{conversation_id}")
def save_conversation(
    conversation_id: UUID, content: ConversationContent
) -> ConversationSummary:
    """Troca a conversa inteira. 404 se ela já foi apagada."""
    try:
        summary = conversations.save(conversation_id, content.messages)
    except ConversationTooLarge as error:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="A conversa ficou grande demais para salvar. Comece uma nova.",
        ) from error
    except OSError as error:
        raise _unavailable("salvar a conversa", error) from error
    if summary is None:
        raise _not_found()
    return summary


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_conversation(conversation_id: UUID) -> None:
    try:
        found = conversations.remove(conversation_id)
    except OSError as error:
        raise _unavailable("apagar a conversa", error) from error
    if not found:
        raise _not_found()
