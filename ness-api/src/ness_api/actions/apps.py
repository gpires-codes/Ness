"""Abre programas do menu Iniciar e arquivos do usuário. Só existe no Windows."""

import ctypes
import os
import re
import sys
import threading
from ctypes import POINTER, byref, c_ulong, c_void_p
from typing import Annotated, Any

from pydantic import Field

from .com import I_SHELL_ITEM, apartment, guid, item_name, method, release, shell32
from .files import FilePath, in_thread
from .folders import NotDone, find_item, show_path, simplify
from .permission import Risk
from .registry import ActionResult

_APPS_FOLDER = guid("1e87508d-89c2-42f0-8a7e-645a0f50ca58")
_ENUM_ITEMS = guid("94f60519-2850-4924-aa5a-d15e84868039")
_I_ENUM_SHELL_ITEMS = guid("70629033-e363-4a28-a567-0db78006e6d7")
_NORMAL_NAME = 0
_ID = 0x80018001  # SIGDN_PARENTRELATIVEPARSING

_bind = method(3, "BindToHandler", c_void_p, c_void_p, c_void_p, POINTER(c_void_p))
_next = method(3, "Next", c_ulong, POINTER(c_void_p), POINTER(c_ulong))

_NO_PROGRAM = 1155  # ERROR_NO_ASSOCIATION
_CANCELLED = 1223  # ERROR_CANCELLED: a pessoa recusou o pedido do Windows

_user32, _kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")

# Só mostram o que têm dentro. Qualquer outro tipo pode executar algo (exe, bat, js,
# lnk, html, planilha com macros...), e por isso sempre pede permissão.
_SAFE_SUFFIXES = {
    *(".pdf", ".txt", ".md", ".log", ".csv", ".rtf", ".epub"),
    *(".doc", ".docx", ".odt", ".xls", ".xlsx", ".ods", ".ppt", ".pptx", ".odp"),
    *(".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".tif", ".tiff"),
    *(".mp3", ".wav", ".flac", ".ogg", ".opus", ".m4a", ".aac", ".wma"),
    *(".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".m4v", ".mpg", ".mpeg"),
    *(".zip", ".rar", ".7z"),
}


def installed_apps() -> dict[str, str]:
    """O nome e o identificador de cada programa do menu Iniciar."""
    apps: dict[str, str] = {}
    with apartment():
        folder, items = c_void_p(), c_void_p()
        try:
            shell32.SHGetKnownFolderItem(
                _APPS_FOLDER, 0, None, I_SHELL_ITEM, byref(folder)
            )
            _bind(folder, None, _ENUM_ITEMS, _I_ENUM_SHELL_ITEMS, byref(items))
            while True:
                item, count = c_void_p(), c_ulong()
                _next(items, 1, byref(item), byref(count))
                if not count.value:
                    return apps
                try:
                    name, app_id = item_name(item, _NORMAL_NAME), item_name(item, _ID)
                finally:
                    release(item)
                # Desinstaladores e links para o site do programa.
                if not re.search(r"(?i)uninstall|desinstal", name) and not re.match(
                    r"(?i)https?:", app_id
                ):
                    apps.setdefault(name, app_id)
        finally:
            release(items, folder)


def find_app(wanted: str, apps: dict[str, str]) -> str:
    """O nome do programa que mais se parece com o pedido."""
    text = simplify(wanted).strip()
    words = re.findall(r"\w+", text)
    if not words:
        raise NotDone("Say the name of the program.")
    names = {name: simplify(name) for name in apps}
    tests = (
        lambda name: names[name].strip() == text,
        lambda name: set(words) <= set(re.findall(r"\w+", names[name])),
        lambda name: all(word in names[name] for word in words),
        # O nome em inglês de um programa do Windows: "notepad", "calculator".
        lambda name: "".join(words) in simplify(apps[name]),
    )
    for test in tests:
        found = [name for name in apps if test(name)]
        if len(found) == 1:
            return found[0]
        if found:
            raise NotDone(
                "More than one program has this name. Choose the one the user meant, "
                f"or ask: {', '.join(sorted(found)[:30])}"
            )
    raise NotDone(
        "No program has this name. If one of these is what the user meant, use its "
        f"exact name: {', '.join(sorted(apps)[:300])}"
    )


def allow_foreground() -> None:
    """O Windows só deixa vir para a frente quem recebeu a última entrada da pessoa. Um
    movimento de mouse de zero pixels basta, e o direito passa a quem for aberto."""
    _user32.mouse_event(0, 0, 0, 0, 0)
    _user32.AllowSetForegroundWindow(c_ulong(-1))


def start(target: str) -> None:
    """Abre como um duplo clique."""
    allow_foreground()
    # O programa aberto herdaria daqui a pasta em que procurar as bibliotecas, e
    # poderia carregar as da Ness no lugar das dele.
    own_folder = getattr(sys, "_MEIPASS", None)
    if own_folder:
        _kernel32.SetDllDirectoryW(None)
    try:
        with apartment():
            os.startfile(target)
    except OSError as error:
        if error.winerror == _NO_PROGRAM:
            raise NotDone("No program on this computer opens this type.") from error
        if error.winerror == _CANCELLED:
            raise NotDone("The user cancelled it in the Windows prompt.") from error
        raise
    finally:
        if own_folder:
            _kernel32.SetDllDirectoryW(ctypes.c_wchar_p(own_folder))


def _open_app(name: str, _cancelled: threading.Event) -> Any:
    apps = installed_apps()
    found = find_app(name, apps)
    start(f"shell:AppsFolder\\{apps[found]}")
    return f"{found} was opened."


def _open_file(path: str, _cancelled: threading.Event) -> Any:
    item = find_item(path)
    start(str(item))
    return f"{show_path(item)} was opened on the user's screen."


def open_file_risk(parameters: dict[str, Any]) -> Risk:
    try:
        # O nome real: um nome curto do Windows pode esconder a extensão.
        item = find_item(parameters["path"])
        is_safe = item.suffix.lower() in _SAFE_SUFFIXES or item.is_dir()
    except OSError, ValueError:
        return "low"  # não vai abrir, e ninguém precisa permitir isso
    return "low" if is_safe else "high"


async def open_app(
    name: Annotated[
        str, Field(description="Nome do programa, como aparece no menu Iniciar")
    ],
) -> ActionResult:
    """Abre um programa instalado no computador. Se ele já estiver aberto e o usuário
    só quiser vê-lo, use change_window."""
    return await in_thread(_open_app, name)


async def open_file(path: FilePath) -> ActionResult:
    """Abre um arquivo no programa padrão, ou uma pasta no Explorador, para o usuário
    ver. Para você ler o conteúdo, use read_file."""
    return await in_thread(_open_file, path)
