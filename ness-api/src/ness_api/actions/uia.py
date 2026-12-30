"""A lista de botões, campos e textos que o Windows oferece aos leitores de tela (UI
Automation), e como agir sobre eles. Só existe no Windows.

Tudo aqui roda na mesma thread, a de `run`: os itens guardados só valem nela.
"""

import asyncio
import contextvars
import ctypes
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from ctypes import (
    POINTER,
    WINFUNCTYPE,
    byref,
    c_int,
    c_long,
    c_ulong,
    c_void_p,
    wintypes,
)
from dataclasses import dataclass, field
from typing import Any

from .com import create_object, guid, method, release

_ole32 = ctypes.WinDLL("ole32")
_oleaut32 = ctypes.WinDLL("oleaut32")
_user32 = ctypes.WinDLL("user32")
_oleacc = ctypes.WinDLL("oleacc")
_on_window = WINFUNCTYPE(wintypes.BOOL, c_void_p, c_void_p)
_oleaut32.SysAllocStringLen.restype = c_void_p
_user32.WindowFromPoint.restype = c_void_p
_user32.WindowFromPoint.argtypes = [wintypes.POINT]
_user32.GetAncestor.restype = c_void_p

_WM_GETOBJECT = 0x3D

# Um programa travado não pode prender a Ness.
_TIMEOUT = 3000
# O botão abriu um diálogo, e o programa só responde quando ele fechar. O clique
# aconteceu.
_TIMED_OUT = -2146233083  # UIA_E_TIMEOUT


class _Variant(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_ushort),
        ("reserved", ctypes.c_ushort * 3),
        ("value", ctypes.c_longlong),
        ("more", ctypes.c_longlong),
    ]


_CLIENT = guid("e22ad333-b25f-460c-83d0-0581107395c9")
_I_CLIENT = guid("34723aff-0c9d-49d0-9896-7ab52df8cd8a")

_I_ACCESSIBLE = guid("618736e0-3c3d-11cf-810c-00aa00389b71")

_OUT = POINTER(c_void_p)
_from_window = method(6, "ElementFromHandle", c_void_p, _OUT)
_focused = method(8, "GetFocusedElement", _OUT)
_new_request = method(20, "CreateCacheRequest", _OUT)
_every_item = method(21, "CreateTrueCondition", _OUT)
_property_is = method(23, "CreatePropertyCondition", c_int, _Variant, _OUT)
_set_connection_timeout = method(61, "put_ConnectionTimeout", c_ulong)
_set_transaction_timeout = method(63, "put_TransactionTimeout", c_ulong)
_add_property = method(3, "AddProperty", c_int)

_set_focus = method(3, "SetFocus")
_find_all = method(8, "FindAllBuildCache", c_int, c_void_p, c_void_p, _OUT)
_current = method(10, "GetCurrentPropertyValue", c_int, POINTER(_Variant))
_cached = method(12, "GetCachedPropertyValue", c_int, POINTER(_Variant))
_pattern = method(16, "GetCurrentPattern", c_int, _OUT)
_rectangle = method(75, "get_CachedBoundingRectangle", POINTER(wintypes.RECT))
_clickable_point = method(
    84, "GetClickablePoint", POINTER(wintypes.POINT), POINTER(c_int)
)
_length = method(3, "get_Length", POINTER(c_int))
_get_item = method(4, "GetElement", c_int, _OUT)

_accessible_name = method(10, "get_accName", _Variant, _OUT)
_do = method(3, "Do")  # Invoke, Toggle, Expand, Select e ScrollIntoView
_collapse = method(4, "Collapse")
_default_action = method(4, "DoDefaultAction")
_set_value = method(3, "SetValue", c_void_p)
_scroll = method(3, "Scroll", c_int, c_int)
_document_range = method(7, "get_DocumentRange", _OUT)
_range_text = method(12, "GetText", c_int, _OUT)

_INVOKE, _VALUE, _SCROLL, _EXPAND = 10000, 10002, 10004, 10005
_SELECT, _TEXT, _TOGGLE, _SCROLL_ITEM, _LEGACY = 10010, 10014, 10015, 10017, 10018

_RUNTIME_ID, _TYPE, _NAME, _HAS_FOCUS, _ENABLED = 30000, 30003, 30005, 30008, 30010
_HELP, _PASSWORD, _OFFSCREEN = 30013, 30019, 30022
_CAN_INVOKE, _CAN_VALUE = 30031, 30043
_VALUE_TEXT, _READ_ONLY, _SCROLLABLE = 30045, 30046, 30058
_EXPANDED, _SELECTED, _TOGGLED, _LEGACY_ACTION = 30070, 30079, 30086, 30100
_READ = (
    *(_RUNTIME_ID, _TYPE, _NAME, _HAS_FOCUS, _ENABLED, _HELP, _PASSWORD, _OFFSCREEN),
    *(_CAN_INVOKE, _CAN_VALUE, _VALUE_TEXT, _READ_ONLY, _SCROLLABLE),
    *(_EXPANDED, _SELECTED, _TOGGLED, _LEGACY_ACTION, 30001),
)

# Como o modelo os chama. O resto só organiza a janela.
_KINDS = {
    50000: "button",
    50002: "checkbox",
    50003: "combobox",
    50004: "field",
    50005: "link",
    50007: "item",
    50011: "menu item",
    50013: "radio",
    50015: "slider",
    50016: "field",
    50019: "tab",
    50020: "text",
    50024: "item",
    50029: "cell",
    50030: "document",
    50031: "button",
    50035: "header",
}
# Uma imagem ou um grupo que responde a cliques, comum em sites.
_MAYBE_CLICKABLE = {50006, 50020, 50025, 50026}
_ON, _MIXED = 1, 2


@dataclass
class Item:
    pointer: c_void_p
    id: tuple[int, ...]
    kind: str
    name: str
    value: str = ""
    states: list[str] = field(default_factory=list)
    is_password: bool = False
    is_offscreen: bool = False
    is_editable: bool = False
    has_focus: bool = False
    # Esquerda, topo, direita e base, na tela.
    box: tuple[int, int, int, int] = (0, 0, 0, 0)

    def is_inside(self, other: Item) -> bool:
        x, y = (self.box[0] + self.box[2]) / 2, (self.box[1] + self.box[3]) / 2
        left, top, right, bottom = other.box
        return left <= x <= right and top <= y <= bottom


class Gone(Exception):
    """O item saiu da tela, ou já é outro."""


_client = c_void_p()
_request = c_void_p()
_all, _visible = c_void_p(), c_void_p()


def _prepare() -> None:
    _ole32.CoInitializeEx(None, 0)
    # As posições dos itens vêm em pixels de verdade, e o mouse precisa usar os mesmos.
    _user32.SetThreadDpiAwarenessContext(c_void_p(-4))
    create_object(_CLIENT, None, 1, _I_CLIENT, byref(_client))
    _set_connection_timeout(_client, _TIMEOUT)
    _set_transaction_timeout(_client, _TIMEOUT)
    _new_request(_client, byref(_request))
    for number in _READ:
        _add_property(_request, number)
    _every_item(_client, byref(_all))
    # VT_BOOL falso: os que não estão fora da tela.
    _property_is(_client, _OFFSCREEN, _Variant(type=11), byref(_visible))


_thread = ThreadPoolExecutor(1, "uia")


async def run(work: Callable[..., Any], *arguments: Any) -> Any:
    def start() -> Any:
        if not _client:
            _prepare()
        return work(*arguments)

    context = contextvars.copy_context()
    return await asyncio.get_running_loop().run_in_executor(_thread, context.run, start)


def _take_text(pointer: int | None) -> str:
    if not pointer:
        return ""
    try:
        return ctypes.wstring_at(pointer, _oleaut32.SysStringLen(c_void_p(pointer)))
    finally:
        _oleaut32.SysFreeString(c_void_p(pointer))


def _value_of(read: Callable[..., Any], element: c_void_p, number: int) -> Any:
    variant = _Variant()
    read(element, number, byref(variant))
    match variant.type:
        case 8:  # BSTR
            return _take_text(variant.value)
        case 11:
            return bool(variant.value & 0xFFFF)
        case 3:
            return c_long(variant.value & 0xFFFFFFFF).value
        case 0x2003:  # uma lista de números
            array, last, data = c_void_p(variant.value), c_long(-1), c_void_p()
            _oleaut32.SafeArrayGetUBound(array, 1, byref(last))
            _oleaut32.SafeArrayAccessData(array, byref(data))
            numbers = tuple((c_long * (last.value + 1)).from_address(data.value))
            _oleaut32.SafeArrayUnaccessData(array)
            _oleaut32.VariantClear(byref(variant))
            return numbers
    _oleaut32.VariantClear(byref(variant))
    return None


def _describe(element: c_void_p) -> Item | None:
    def read(number: int) -> Any:
        return _value_of(_cached, element, number)

    number = read(_TYPE)
    kind = _KINDS.get(number)
    has_value = bool(read(_CAN_VALUE))
    if number in _MAYBE_CLICKABLE:
        if has_value and not read(_READ_ONLY):
            kind = "field"  # um editor de texto feito pelo site
        elif read(_CAN_INVOKE) or read(_LEGACY_ACTION):
            kind = "item"
    if read(_SCROLLABLE):
        kind = kind or "area"
    if kind is None:
        return None
    is_password = bool(read(_PASSWORD))
    box = wintypes.RECT()
    _rectangle(element, byref(box))
    states = []
    if not read(_ENABLED):
        states.append("disabled")
    if kind == "checkbox" or (kind == "button" and read(_TOGGLED) == _ON):
        toggled = read(_TOGGLED)
        states.append({_ON: "on", _MIXED: "mixed"}.get(toggled, "off"))
    if kind in ("radio", "tab", "item") and read(_SELECTED):
        states.append("selected")
    if kind in ("combobox", "menu item") and read(_EXPANDED) == 1:
        states.append("open")
    shows_value = kind in ("field", "combobox", "slider", "cell")
    return Item(
        pointer=element,
        id=read(_RUNTIME_ID) or (),
        kind=kind,
        name=" ".join((read(_NAME) or read(_HELP) or "").split()),
        # O conteúdo de um campo de senha nunca é lido.
        value=read(_VALUE_TEXT) or ""
        if shows_value and has_value and not is_password
        else "",
        states=states,
        is_password=is_password,
        is_offscreen=bool(read(_OFFSCREEN)),
        is_editable=kind in ("field", "document")
        or (kind in ("combobox", "cell") and has_value and not read(_READ_ONLY)),
        has_focus=bool(read(_HAS_FOCUS)),
        box=(box.left, box.top, box.right, box.bottom),
    )


def read_window(handle: int, everything: bool = False) -> list[Item]:
    """Os itens de uma janela, na ordem de leitura. `everything` inclui os que só
    aparecem ao rolar. Quem recebe os solta com `forget`."""
    window, found = c_void_p(), c_void_p()
    items: list[Item] = []
    try:
        _from_window(_client, c_void_p(handle), byref(window))
        _find_all(window, 4, _all if everything else _visible, _request, byref(found))
        count = c_int()
        if found:
            _length(found, byref(count))
        for position in range(count.value):
            element = c_void_p()
            _get_item(found, position, byref(element))
            item = _describe(element)
            if item is None:
                release(element)
            else:
                items.append(item)
    except OSError as error:
        forget(items)
        raise Gone("The window did not answer.") from error
    finally:
        release(found, window)
    return items


def page_windows(handle: int) -> list[int]:
    found: list[int] = []

    def visit(child: int, _: int | None) -> bool:
        text = ctypes.create_unicode_buffer(64)
        _user32.GetClassNameW(c_void_p(child), text, len(text))
        if text.value == "Chrome_RenderWidgetHostHWND":
            found.append(child)
        return True

    _user32.EnumChildWindows(c_void_p(handle), _on_window(visit), None)
    return found


def wake(handle: int) -> None:
    """O Chrome e os programas feitos com ele só montam a lista da página quando acham
    que há um leitor de tela: alguém que responde ao objeto de número 1 e lê um nome.
    (`AXPlatform::OnScreenReaderHoneyPotQueried`, no código do Chromium.)"""
    for child in page_windows(handle):
        _user32.SendMessageTimeoutW(
            c_void_p(child), _WM_GETOBJECT, None, c_void_p(1), 2, 1000, None
        )
        page, name = c_void_p(), c_void_p()
        try:
            _oleacc.AccessibleObjectFromWindow(
                c_void_p(child), c_ulong(0xFFFFFFFC), _I_ACCESSIBLE, byref(page)
            )
            if page:
                _accessible_name(page, _Variant(type=3), byref(name))
        except OSError:
            pass  # quem chamou vai ver que a página não apareceu
        finally:
            _take_text(name.value)
            release(page)


def forget(items: list[Item]) -> None:
    for item in items:
        release(item.pointer)
        item.pointer = c_void_p()


def document_text(item: Item, length: int) -> str:
    """O texto de um documento, como o do Bloco de Notas."""
    pattern, whole, text = c_void_p(), c_void_p(), c_void_p()
    try:
        _pattern(item.pointer, _TEXT, byref(pattern))
        if not pattern:
            return ""
        _document_range(pattern, byref(whole))
        _range_text(whole, length, byref(text))
        return _take_text(text.value)
    except OSError:
        return ""
    finally:
        release(whole, pattern)


def _use(item: Item, number: int, act: Callable[..., Any], *arguments: Any) -> bool:
    """Se o item souber fazer isto, faz."""
    pattern = c_void_p()
    try:
        _pattern(item.pointer, number, byref(pattern))
        if not pattern:
            return False
        act(pattern, *arguments)
    except OSError as error:
        return error.winerror == _TIMED_OUT
    finally:
        release(pattern)
    return True


def check_unchanged(item: Item) -> None:
    """Entre a leitura e o clique, um site pode trocar o nome do botão."""
    try:
        name = _value_of(_current, item.pointer, _NAME) or _value_of(
            _current, item.pointer, _HELP
        )
    except OSError as error:
        raise Gone("This item is no longer on the screen.") from error
    if " ".join((name or "").split()) != item.name:
        raise Gone("This item changed after it was listed.")


def scroll_to(item: Item) -> None:
    _use(item, _SCROLL_ITEM, _do)


def press(item: Item) -> bool:
    """Aciona o item sem usar o mouse. False se ele não souber."""
    ways = [
        (_INVOKE, _do),
        (_TOGGLE, _do),
        (_EXPAND, _collapse if "open" in item.states else _do),
        (_SELECT, _do),
        (_LEGACY, _default_action),
    ]
    first = {"checkbox": _TOGGLE, "combobox": _EXPAND, "radio": _SELECT}.get(item.kind)
    ways.sort(key=lambda way: way[0] != first)
    return any(_use(item, number, act) for number, act in ways)


def focus(item: Item) -> bool:
    try:
        _set_focus(item.pointer)
    except OSError:
        return False
    return True


def focus_is_password() -> bool:
    """Se o que for digitado agora cairia em um campo de senha."""
    element = c_void_p()
    try:
        _focused(_client, byref(element))
        return bool(element and _value_of(_current, element, _PASSWORD))
    except OSError:
        return False
    finally:
        release(element)


def write(item: Item, text: str) -> bool:
    """Troca o conteúdo do campo. False se ele não aceitar assim."""
    string = _oleaut32.SysAllocStringLen(
        ctypes.c_wchar_p(text), len(text.encode("utf-16-le")) // 2
    )
    try:
        if not _use(item, _VALUE, _set_value, c_void_p(string)):
            return False
        # O programa leva um instante para mostrar o que recebeu.
        for _ in range(20):
            if read_value(item).replace("\r", "") == text:
                return True
            time.sleep(0.05)
        return False
    finally:
        _oleaut32.SysFreeString(c_void_p(string))


def read_value(item: Item) -> str:
    try:
        return _value_of(_current, item.pointer, _VALUE_TEXT) or ""
    except OSError:
        return ""


def scroll(item: Item, down: bool) -> bool:
    return _use(item, _SCROLL, _scroll, 2, 3 if down else 0)


def point_of(item: Item, handle: int) -> tuple[int, int]:
    """Onde clicar com o mouse, conferindo se nada está na frente."""
    point, found = wintypes.POINT(), c_int()
    try:
        _clickable_point(item.pointer, byref(point), byref(found))
    except OSError:
        found.value = 0
    if not found.value:
        left, top, right, bottom = item.box
        point = wintypes.POINT((left + right) // 2, (top + bottom) // 2)
    under = _user32.WindowFromPoint(point)
    owner = _user32.GetAncestor(c_void_p(under), 3)  # GA_ROOTOWNER
    if owner != _user32.GetAncestor(c_void_p(handle), 3):
        raise Gone("Another window is in front of this item.")
    return point.x, point.y
