import asyncio
import webbrowser

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from ness_api.actions.network import is_web_address

router = APIRouter(prefix="/links", tags=["Links"])


class Link(BaseModel):
    url: str = Field(min_length=1, max_length=8192)


@router.post("/open", status_code=status.HTTP_204_NO_CONTENT)
async def open_link(link: Link) -> None:
    """Abre no navegador um link da conversa em que a pessoa clicou."""
    # Outros esquemas (file:, ms-settings:...) abririam programas, não sites.
    if not is_web_address(link.url):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only http and https addresses can be opened",
        )
    await asyncio.to_thread(webbrowser.open, link.url)
