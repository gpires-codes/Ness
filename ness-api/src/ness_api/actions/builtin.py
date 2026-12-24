"""Ações que já vêm com a Ness."""

import asyncio
import webbrowser
from typing import Annotated
from urllib.parse import urlsplit

from pydantic import Field

from .registry import Action, ActionResult, action_register


async def open_website(
    url: Annotated[str, Field(description="Endereço completo, começando com https://")],
) -> ActionResult:
    """Abre um site no navegador do usuário. A permissão é pedida automaticamente."""
    address = urlsplit(url)
    # Outros esquemas (file:, ms-settings:...) abririam programas, não sites.
    if address.scheme not in ("http", "https") or not address.hostname:
        return ActionResult(
            type="requires_response",
            status=False,
            content="Only http and https addresses can be opened.",
        )
    opened = await asyncio.to_thread(webbrowser.open, url)
    return ActionResult(
        type="requires_response",
        status=opened,
        content="The website was opened." if opened else "No browser was found.",
    )


def register_builtin_actions() -> None:
    action_register(Action(executor=open_website, confirm="ask"))
