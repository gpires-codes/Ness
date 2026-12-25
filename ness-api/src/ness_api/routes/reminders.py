import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, status
from starlette.responses import StreamingResponse

from ness_api.core.reminders import reminders

# Rotas async de propósito: as comuns rodam em outra thread, e os lembretes não.
router = APIRouter(prefix="/reminders", tags=["Reminders"])


@router.get("/events")
async def stream_reminders() -> StreamingResponse:
    """Envia a lista inteira ao conectar e a cada mudança."""

    async def events() -> AsyncIterator[str]:
        async for current in reminders.watch():
            data = {"reminders": [item.model_dump(mode="json") for item in current]}
            yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _check(found: bool) -> None:
    if not found:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Este lembrete não existe mais ou já foi respondido.",
        )


def _not_saved(error: OSError) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=f"Não foi possível salvar os lembretes: {error}",
    )


@router.post("/{reminder_id}/snooze", status_code=status.HTTP_204_NO_CONTENT)
async def snooze_reminder(reminder_id: str) -> None:
    try:
        _check(reminders.snooze(reminder_id))
    except OSError as error:
        raise _not_saved(error) from error


@router.delete("/{reminder_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_reminder(reminder_id: str) -> None:
    """Cancela um lembrete pendente ou dispensa um que já venceu."""
    try:
        _check(reminders.remove(reminder_id))
    except OSError as error:
        raise _not_saved(error) from error
