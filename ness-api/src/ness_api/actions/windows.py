"""Mostra, arruma e fecha as janelas dos programas. Só existe no Windows."""

import ctypes
import re
import threading
import time
from collections.abc import Callable
from ctypes import WINFUNCTYPE, byref, c_int, c_void_p, wintypes
from dataclasses import dataclass
from pathlib import PureWindowsPath
from typing import Annotated, Any, Literal

from pydantic import Field

from .apps import allow_foreground
from .files import in_thread
from .folders import NotDone, simplify
from .registry import ActionResult

Command = Literal["focus", "minimize", "maximize", "restore", "close"]

MAX_LISTED = 50
_TITLE_LENGTH = 200
# Um programa que pergunta se quer salvar continua aberto depois disso.
_CLOSE_SECONDS = 3
_CHANGE_SECONDS = 1.5

_TOOL_WINDOW, _APP_WINDOW = 0x80, 0x40000
_CLOAKED = 14  # de outra área de trabalho, ou de um app suspenso
_WM_CLOSE = 0x10
_SHOW_COMMANDS = {"maximize": 3, "minimize": 6, "restore": 9}
# A janela dos apps da Microsoft Store é deste programa, e não do app.
_STORE_FRAME = "applicationframehost"

_user32 = ctypes.WinDLL("user32")
_kernel32 = ctypes.WinDLL("kernel32")
_dwmapi = ctypes.WinDLL("dwmapi")
_version = ctypes.WinDLL("version")
_HWND = c_void_p
_on_window = WINFUNCTYPE(wintypes.BOOL, _HWND, c_void_p)
_user32.GetForegroundWindow.restype = _HWND
_user32.GetWindow.restype = _HWND
_kernel32.OpenProcess.restype = c_void_p


@dataclass(frozen=True)
class Window:
    handle: int
    title: str
    program: str


def _title(handle: int) -> str:
    text = ctypes.create_unicode_buffer(1024)
    _user32.GetWindowTextW(_HWND(handle), text, len(text))
    return text.value.strip()


def _program_path(handle: int) -> str:
    owner = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(_HWND(handle), byref(owner))
    process = _kernel32.OpenProcess(0x1000, False, owner)  # só para saber o nome
    if not process:
        return ""
    try:
        path = ctypes.create_unicode_buffer(32768)
        size = wintypes.DWORD(len(path))
        _kernel32.QueryFullProcessImageNameW(c_void_p(process), 0, path, byref(size))
        return path.value
    finally:
        _kernel32.CloseHandle(c_void_p(process))


def _program(handle: int) -> str:
    return PureWindowsPath(_program_path(handle)).stem


def program_label(window: Window) -> str:
    """O nome que o programa declara, como "Microsoft Word" em vez de "WINWORD". Não vem
    do título, que um site pode escolher."""
    path = _program_path(window.handle)
    data = ctypes.create_string_buffer(
        _version.GetFileVersionInfoSizeW(path, None) or 1
    )
    value, size = c_void_p(), wintypes.UINT()

    def read(name: str) -> bool:
        return bool(
            _version.VerQueryValueW(data, name, byref(value), byref(size))
            and size.value
        )

    if (
        not _version.GetFileVersionInfoW(path, 0, len(data), data)
        or not read(r"\VarFileInfo\Translation")
        or value.value is None
    ):
        return window.program
    language, code_page = (wintypes.WORD * 2).from_address(value.value)
    name = rf"\StringFileInfo\{language:04x}{code_page:04x}\FileDescription"
    if not read(name) or value.value is None:
        return window.program
    return ctypes.wstring_at(value.value).strip()[:100] or window.program


def _is_on_taskbar(handle: int) -> bool:
    window = _HWND(handle)
    if not _user32.IsWindowVisible(window):
        return False
    style = _user32.GetWindowLongW(window, -20)
    if style & _TOOL_WINDOW:
        return False
    if _user32.GetWindow(window, 4) and not style & _APP_WINDOW:
        return False  # um diálogo de outra janela
    cloaked = c_int()
    _dwmapi.DwmGetWindowAttribute(window, _CLOAKED, byref(cloaked), 4)
    return not cloaked.value


def open_windows() -> list[Window]:
    """Da mais recente para a mais antiga, sem as da própria Ness."""
    handles: list[int] = []

    def visit(handle: int, _: int | None) -> bool:
        handles.append(handle)
        return True

    _user32.EnumWindows(_on_window(visit), None)
    windows = []
    for handle in filter(_is_on_taskbar, handles):
        title, program = _title(handle), _program(handle)
        is_desktop = program.casefold() == "explorer" and title == "Program Manager"
        if title and not is_desktop and program.casefold() != "ness":
            windows.append(Window(handle, title, program))
    return windows


def _is_minimized(window: Window) -> bool:
    return bool(_user32.IsIconic(_HWND(window.handle)))


def _describe(window: Window) -> dict[str, Any]:
    description: dict[str, Any] = {"title": window.title[:_TITLE_LENGTH]}
    if window.program and window.program.casefold() != _STORE_FRAME:
        description["program"] = window.program
    if _is_minimized(window):
        description["minimized"] = True
    return description


def _is_from(window: Window, program: str) -> bool:
    """O nome do programa costuma ser o fim do título ("a.docx - Word"). Palavras
    inteiras: "Word" não é o "WordPress" de uma aba do navegador."""
    words = set(re.findall(r"\w+", simplify(program)))
    ending = re.split(r"\s[-–—|]\s", window.title)[-1]
    return bool(words) and (
        words <= set(re.findall(r"\w+", simplify(ending)))
        or "".join(re.findall(r"\w+", simplify(program))) in simplify(window.program)
    )


def find_windows(windows: list[Window], program: str, title: str) -> list[Window]:
    if program.strip():
        windows = [window for window in windows if _is_from(window, program)]
    wanted = simplify(title).strip()
    if not wanted:
        return windows
    # Um título copiado de list_windows vem cortado.
    titles = {w.handle: simplify(w.title[:_TITLE_LENGTH]).strip() for w in windows}
    words = [rf"\b{re.escape(word)}" for word in re.findall(r"\w+", wanted)]
    tests = (
        lambda text: text == wanted,
        lambda text: re.search(rf"(?<!\w){re.escape(wanted)}(?!\w)", text),
        lambda text: words and all(re.search(word, text) for word in words),
    )
    for test in tests:
        if found := [window for window in windows if test(titles[window.handle])]:
            return found
    return []


def _wait(is_done: Callable[[], bool], seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while not is_done():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.05)
    return True


def _is_done(window: Window, command: Command) -> bool:
    handle = _HWND(window.handle)
    match command:
        case "focus":
            return _user32.GetForegroundWindow() == window.handle
        case "minimize":
            return _is_minimized(window)
        case "maximize":
            return bool(_user32.IsZoomed(handle))
        case "restore":
            return not _is_minimized(window)
        case "close":  # alguns programas só se escondem ao lado do relógio
            return not _user32.IsWindowVisible(handle)


def _send(window: Window, command: Command) -> None:
    handle = _HWND(window.handle)
    if command == "close":
        # Como o X da janela: o programa pode perguntar se quer salvar.
        _user32.PostMessageW(handle, _WM_CLOSE, None, None)
        return
    if command == "focus":
        if _is_minimized(window):
            _user32.ShowWindowAsync(handle, _SHOW_COMMANDS["restore"])
        allow_foreground()
        _user32.SetForegroundWindow(handle)
        return
    _user32.ShowWindowAsync(handle, _SHOW_COMMANDS[command])


def _choose(
    windows: list[Window], command: Command, program: str, title: str, every: bool
) -> list[Window]:
    if not (program.strip() or title.strip()):
        if not every or command not in ("minimize", "restore"):
            raise NotDone("Say which window: its program, its title, or both.")
        found = windows
    else:
        found = find_windows(windows, program, title)
    if not found:
        raise NotDone(f"No open window matches. These are open: {_list(windows)}")
    if every:
        # Restaurar uma janela que já aparece a tiraria da tela cheia.
        return [w for w in found if command == "close" or not _is_done(w, command)]
    if command == "close" and len(found) > 1:
        raise NotDone(
            "More than one window matches, and nothing was closed. Use the title of "
            "the one the user meant, every=true if they want all of them, or ask: "
            f"{_list(found)}"
        )
    # A que o usuário acabou de usar, se o comando ainda mudar algo nela.
    return [w for w in found if not _is_done(w, command)][:1] or found[:1]


def _list(windows: list[Window]) -> list[dict[str, Any]]:
    return [_describe(window) for window in windows[:MAX_LISTED]]


def _change_window(
    command: Command,
    program: str,
    title: str,
    every: bool,
    cancelled: threading.Event,
) -> Any:
    chosen = _choose(open_windows(), command, program, title, every)
    for window in chosen:
        if cancelled.is_set():
            break
        _send(window, command)
    seconds = _CLOSE_SECONDS if command == "close" else _CHANGE_SECONDS
    _wait(lambda: all(_is_done(window, command) for window in chosen), seconds)

    left = [window for window in chosen if not _is_done(window, command)]
    done = [window.title[:_TITLE_LENGTH] for window in chosen if window not in left]
    if left:
        reason = (
            "The program is probably asking whether to save, and the user has to answer"
            if command == "close"
            else "Windows did not allow it"
        )
        raise NotDone(
            f"Not done: {_list(left)}. {reason}. A program running as administrator "
            f"also ignores Ness. Done: {done}"
        )
    return {"done": done}


def _list_windows(_cancelled: threading.Event) -> Any:
    windows = open_windows()
    return {"windows": _list(windows), "total": len(windows)}


async def list_windows() -> ActionResult:
    """Lista as janelas abertas no computador, da mais recente para a mais antiga."""
    return await in_thread(_list_windows)


async def change_window(
    command: Annotated[
        Command,
        Field(
            description="focus traz para a frente; restore desfaz minimize e maximize; "
            "close fecha a janela inteira, com todas as abas"
        ),
    ],
    program: Annotated[
        str, Field(description="Nome do programa. Exemplo: Word, Chrome")
    ] = "",
    title: Annotated[
        str, Field(description="Título da janela, ou palavras dele. Exemplo: conta.pdf")
    ] = "",
    every: Annotated[
        bool,
        Field(
            description="Todas as janelas encontradas. Com minimize ou restore, e sem "
            "program nem title, são todas as do computador"
        ),
    ] = False,
) -> ActionResult:
    """Traz para a frente, minimiza, maximiza, restaura ou fecha a janela de um
    programa aberto. Não precisa listar as janelas antes."""
    return await in_thread(_change_window, command, program, title, every)
