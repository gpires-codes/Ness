"""Teclado e mouse de verdade, para o que não aceita ser acionado de outro jeito. Só
existe no Windows."""

import ctypes
import time
from ctypes import byref, wintypes

_user32 = ctypes.WinDLL("user32")

_KEY_UP, _UNICODE, _EXTENDED = 0x2, 0x4, 0x1
_LEFT_DOWN, _LEFT_UP = 0x2, 0x4
_CONTROL, _SHIFT, _ALT, _RETURN = 0x11, 0x10, 0x12, 0x0D

# Sem a tecla do Windows nem Alt+F4: com elas, daria para abrir e fechar qualquer
# coisa.
KEYS: dict[str, tuple[int, ...]] = {
    "enter": (_RETURN,),
    "escape": (0x1B,),
    "tab": (0x09,),
    "shift+tab": (_SHIFT, 0x09),
    "up": (0x26,),
    "down": (0x28,),
    "left": (0x25,),
    "right": (0x27,),
    "home": (0x24,),
    "end": (0x23,),
    "page_up": (0x21,),
    "page_down": (0x22,),
    "ctrl+s": (_CONTROL, ord("S")),
    "ctrl+z": (_CONTROL, ord("Z")),
    "ctrl+f": (_CONTROL, ord("F")),
    "ctrl+a": (_CONTROL, ord("A")),
    "go_back": (_ALT, 0x25),
    "ctrl+end": (_CONTROL, 0x23),
}
_EXTENDED_KEYS = range(0x21, 0x2F)  # setas, Home, End...


class _Mouse(ctypes.Structure):
    _fields_ = [
        ("x", wintypes.LONG),
        ("y", wintypes.LONG),
        ("data", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("extra", ctypes.c_size_t),
    ]


class _Key(ctypes.Structure):
    _fields_ = [
        ("key", wintypes.WORD),
        ("scan", wintypes.WORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("extra", ctypes.c_size_t),
    ]


class _Either(ctypes.Union):
    _fields_ = [("mouse", _Mouse), ("key", _Key)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("input", _Either)]


def _send(events: list[_Input]) -> None:
    _user32.SendInput(
        len(events), (_Input * len(events))(*events), ctypes.sizeof(_Input)
    )


def _key(key: int = 0, scan: int = 0, flags: int = 0) -> _Input:
    if key in _EXTENDED_KEYS:
        flags |= _EXTENDED
    return _Input(1, _Either(key=_Key(key, scan, flags, 0, 0)))


def press_keys(name: str) -> None:
    keys = KEYS[name]
    _send(
        [_key(key) for key in keys]
        + [_key(key, flags=_KEY_UP) for key in reversed(keys)]
    )


def write_text(text: str) -> None:
    """Uma quebra de linha vira Shift+Enter: só Enter enviaria uma mensagem."""
    events: list[_Input] = []
    for character in text.replace("\r\n", "\n"):
        if character == "\n":
            events += [_key(_SHIFT), _key(_RETURN)]
            events += [_key(_RETURN, flags=_KEY_UP), _key(_SHIFT, flags=_KEY_UP)]
            continue
        units = character.encode("utf-16-le")
        for start in range(0, len(units), 2):
            unit = int.from_bytes(units[start : start + 2], "little")
            events += [
                _key(scan=unit, flags=_UNICODE),
                _key(scan=unit, flags=_UNICODE | _KEY_UP),
            ]
    _send(events)


def cursor() -> tuple[int, int]:
    point = wintypes.POINT()
    _user32.GetPhysicalCursorPos(byref(point))
    return point.x, point.y


def click_at(x: int, y: int, double: bool) -> None:
    """Clica e devolve o mouse para onde a pessoa o deixou."""
    before = cursor()
    _user32.SetPhysicalCursorPos(x, y)
    time.sleep(0.05)
    for _ in range(2 if double else 1):
        for flags in (_LEFT_DOWN, _LEFT_UP):
            _send([_Input(0, _Either(mouse=_Mouse(0, 0, 0, flags, 0, 0)))])
    time.sleep(0.05)
    _user32.SetPhysicalCursorPos(*before)
