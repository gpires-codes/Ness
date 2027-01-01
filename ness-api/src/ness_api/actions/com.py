"""O mínimo para falar com os componentes COM do Windows, por ctypes. Só existe no
Windows: quem importa confere antes."""

import ctypes
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from ctypes import HRESULT, POINTER, WINFUNCTYPE, byref, c_ulong, c_void_p
from typing import Any

_CHANGED_MODE = -2147417850  # RPC_E_CHANGED_MODE

_ole32 = ctypes.WinDLL("ole32")
shell32 = ctypes.OleDLL("shell32")
create_object = ctypes.OleDLL("ole32").CoCreateInstance


def guid(text: str) -> ctypes.Array:
    return (ctypes.c_byte * 16)(*uuid.UUID(text).bytes_le)


def method(position: int, name: str, *types: Any) -> Callable[..., Any]:
    """Um método COM, pela posição dele na interface. Um erro vira OSError."""
    return WINFUNCTYPE(HRESULT, *types)(position, name)


I_SHELL_ITEM = guid("43826d1e-e718-42ee-bc55-a1e261c37bfe")

_release = WINFUNCTYPE(c_ulong)(2, "Release")
_display_name = method(5, "GetDisplayName", c_ulong, POINTER(c_void_p))


def release(*pointers: c_void_p) -> None:
    for pointer in pointers:
        if pointer:
            _release(pointer)


def item_name(item: c_void_p, kind: int) -> str:
    """Um dos nomes de um IShellItem; `kind` é um SIGDN."""
    name = c_void_p()
    _display_name(item, kind, byref(name))
    try:
        return ctypes.wstring_at(name.value)
    finally:
        _ole32.CoTaskMemFree(name)


@contextmanager
def apartment() -> Iterator[None]:
    """Prepara a thread atual para usar COM. Solte os objetos antes de sair."""
    started = _ole32.CoInitializeEx(None, 2)  # a thread só para estes objetos
    if started < 0 and started != _CHANGED_MODE:
        raise ctypes.WinError(started)
    try:
        yield
    finally:
        if started >= 0:
            _ole32.CoUninitialize()
