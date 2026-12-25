"""Ações que já vêm com a Ness."""

import asyncio
import webbrowser
from typing import Annotated

from pydantic import Field

from .download import download_file, is_web_address
from .registry import Action, ActionResult, action_register
from .reminders import cancel_reminder, create_reminder, list_reminders


async def open_website(
    url: Annotated[str, Field(description="Endereço completo, começando com https://")],
) -> ActionResult:
    """Abre um site no navegador do usuário. A permissão é pedida automaticamente."""
    # Outros esquemas (file:, ms-settings:...) abririam programas, não sites.
    if not is_web_address(url):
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
    action_register(Action(executor=download_file, confirm="ask"))
    for executor in (create_reminder, list_reminders, cancel_reminder):
        action_register(Action(executor=executor, confirm="auto"))
