"""Ações que já vêm com a Ness."""

import asyncio
import webbrowser
from typing import Annotated, Any

from pydantic import Field

from .changes import (
    create_folder,
    move_files,
    move_to_recycle_bin,
    rename_file,
    undo_file_changes,
)
from .download import download_file, is_web_address
from .files import find_files, list_folder, read_file
from .permission import Risk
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


def _replace_risk(parameters: dict[str, Any]) -> Risk:
    return "medium" if parameters.get("replace") else "low"


def _count_paths(parameters: dict[str, Any]) -> int:
    return len(parameters["paths"])


def register_builtin_actions() -> None:
    for executor in (open_website, download_file):
        action_register(Action(executor=executor, risk="low", address="url"))
    for executor in (find_files, list_folder):
        action_register(Action(executor=executor, risk="low"))
    action_register(Action(executor=read_file, risk="low", reads_private=True))
    # Não conta como mexer em um arquivo: criar a pasta e mover dez para ela é pouco.
    action_register(Action(executor=create_folder, risk="low"))
    action_register(
        Action(executor=move_files, risk=_replace_risk, changes=_count_paths)
    )
    action_register(
        Action(executor=rename_file, risk=_replace_risk, changes=lambda _parameters: 1)
    )
    action_register(
        Action(executor=move_to_recycle_bin, risk="medium", changes=_count_paths)
    )
    action_register(Action(executor=undo_file_changes, risk="low"))
    for executor in (create_reminder, list_reminders, cancel_reminder):
        action_register(Action(executor=executor, risk="none"))
