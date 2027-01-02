import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, status
from starlette.responses import StreamingResponse

from ness_api.core.downloads import downloads

# Rotas async de propósito: as comuns rodam em outra thread, e os downloads não.
router = APIRouter(prefix="/downloads", tags=["Downloads"])


@router.get("/events")
async def stream_downloads() -> StreamingResponse:
    """Envia a lista inteira ao conectar e a cada mudança."""

    async def events() -> AsyncIterator[str]:
        async for current in downloads.watch():
            # O motivo de uma falha vem em inglês, e serve só para o modelo.
            items = [item.model_dump(exclude={"error"}) for item in current]
            yield f"data: {json.dumps({'downloads': items}, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.delete("/{download_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_download(download_id: str) -> None:
    """Cancela um download em andamento ou dispensa um que já terminou."""
    if not downloads.remove(download_id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Este download não está mais na lista.",
        )
