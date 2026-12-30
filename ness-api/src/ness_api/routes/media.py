import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel
from starlette.responses import StreamingResponse

from ness_api.core.media import Command, NotAccepted, control_media, watch_media

router = APIRouter(prefix="/media", tags=["Media"])


@router.get("/events")
async def stream_media() -> StreamingResponse:
    """O que está tocando, ao conectar e a cada mudança. Sem ninguém ouvindo, a API
    não acompanha nada."""

    async def events() -> AsyncIterator[str]:
        async for media in watch_media():
            data = {"media": media.model_dump() if media else None}
            yield f"data: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class Player(BaseModel):
    id: str


@router.post("/{command}", status_code=status.HTTP_204_NO_CONTENT)
async def control(command: Command, player: Player) -> None:
    try:
        await control_media(player.id, command)
    except (NotAccepted, ImportError, OSError) as error:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="O programa não aceitou o comando.",
        ) from error
