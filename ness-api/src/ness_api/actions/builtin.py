"""Ações que já vêm com a Ness."""

import asyncio
import webbrowser
from typing import Annotated

from pydantic import Field

from .download import download_file, is_web_address
from .files import find_files, list_folder, read_file
from .registry import Action, ActionResult, action_register
from .reminders import cancel_reminder, create_reminder, list_reminders


async def open_website(
    url: Annotated[str, Field(description="Endereço completo, começando com https://")],
) -> ActionResult:
    """Abre um site no navegador do usuário."""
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
    for executor in (open_website, download_file):
        action_register(Action(executor=executor, risk="low", address="url"))
    for executor in (find_files, list_folder):
        action_register(Action(executor=executor, risk="low"))
    action_register(Action(executor=read_file, risk="low", reads_private=True))
    for executor in (create_reminder, list_reminders, cancel_reminder):
        action_register(Action(executor=executor, risk="none"))
