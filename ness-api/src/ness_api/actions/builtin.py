"""Ações que já vêm com a Ness."""

import asyncio
import sys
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
from .download import cancel_download, download_file, list_downloads
from .files import find_files, list_folder, read_file
from .network import is_web_address
from .permission import Risk
from .registry import Action, ActionResult, action_register
from .reminders import cancel_reminder, create_reminder, list_reminders
from .web import read_website, search_web


async def open_website(
    url: Annotated[str, Field(description="Endereço completo, começando com https://")],
) -> ActionResult:
    """Abre um site no navegador do usuário, para ele ver. Para você ler uma página,
    use read_website."""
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


def _register_computer_actions() -> None:
    from .apps import open_app, open_file, open_file_risk
    from .screen import (
        click_item,
        click_risk,
        controlled_program,
        key_risk,
        look_risk,
        press_key,
        scroll_window,
        see_window,
        type_risk,
        type_text,
    )
    from .sound import change_volume, control_music
    from .windows import change_window, list_windows

    action_register(Action(executor=open_file, risk=open_file_risk))
    # O título de uma janela pode ter o assunto de um e-mail, ou vir de um site.
    for executor in (list_windows, change_window):
        action_register(Action(executor=executor, risk="low", reads_private=True))
    for executor in (open_app, change_volume, control_music):
        action_register(Action(executor=executor, risk="low"))
    for executor, risk in (
        (see_window, look_risk),
        (scroll_window, look_risk),
        (click_item, click_risk),
        (type_text, type_risk),
        (press_key, key_risk),
    ):
        action_register(
            Action(
                executor=executor,
                risk=risk,
                reads_private=True,
                program=controlled_program if risk is not look_risk else None,
            )
        )


def register_builtin_actions() -> None:
    for executor in (open_website, download_file):
        action_register(Action(executor=executor, risk="low", address="url"))
    action_register(Action(executor=search_web, risk="low", gives_addresses=True))
    # O que se lê pode dar ordens escondidas, como a de levar a conversa embora.
    action_register(
        Action(
            executor=read_website,
            risk="low",
            address="url",
            reads_private=True,
            gives_addresses=True,
        )
    )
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
    if sys.platform == "win32":
        _register_computer_actions()
    for executor in (
        list_downloads,
        cancel_download,
        create_reminder,
        list_reminders,
        cancel_reminder,
    ):
        action_register(Action(executor=executor, risk="none"))
