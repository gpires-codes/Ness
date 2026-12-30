"""Controla outros programas pela lista de botões e campos deles. Só existe no Windows.

O modelo não vê a tela: recebe a lista em texto e escolhe um item pelo número e pelo
nome. O nome é conferido antes de agir, e é ele que a pessoa vê no pedido de permissão.
"""

import asyncio
import ctypes
import re
import time
from collections.abc import Callable
from contextvars import ContextVar
from ctypes import WINFUNCTYPE, byref, c_void_p, wintypes
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import Field

from . import keyboard, uia, windows
from .folders import NotDone, simplify
from .permission import Risk
from .registry import ActionResult
from .uia import Gone, Item
from .windows import Window

MAX_LENGTH = 9000
_NAME_LENGTH = 100
_VALUE_LENGTH = 300
_DOCUMENT_LENGTH = 3000
MAX_TYPED = 5000
_BUSY_SECONDS = 4

# Mexer mais que isto, em pixels, é a pessoa querendo o computador de volta.
_MOUSE_MOVE = 40
_STOPPED = (
    "The user moved the mouse to take back control. Do nothing else on the screen in "
    "this reply: say what was done and what is left."
)

# O que a Ness nunca controla, pelo nome do programa.
_FORBIDDEN = {
    # Executar comandos livres.
    **dict.fromkeys(
        (
            *("cmd", "powershell", "pwsh", "powershell_ise", "conhost", "mintty"),
            *("windowsterminal", "openconsole", "wsl", "alacritty", "putty"),
            *("wezterm-gui", "regedit", "mmc", "taskmgr"),
        ),
        "it can run any command on the computer",
    ),
    **dict.fromkeys(
        (
            *("1password", "bitwarden", "keepass", "keepassxc", "lastpass"),
            *("dashlane", "enpass", "nordpass", "protonpass", "roboform"),
        ),
        "it keeps the user's passwords",
    ),
    # Um duplo clique nele abriria um programa sem o aviso de `open_file`.
    "explorer": "the file actions do this better, such as find_files and open_file",
}
_FORBIDDEN_TITLES = {"seguranca do windows", "windows security"}

_BROWSERS = {
    *("chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "arc", "chromium"),
}
_MESSENGERS = re.compile(
    r"whatsapp|telegram|discord|slack|teams|outlook|^olk|thunderbird|signal|"
    r"messenger|skype|zoom|instagram"
)

# Enviar, publicar, comprar, apagar e instalar perguntam em qualquer nível.
_FINAL = re.compile(
    r"\b(envi(ar|e)|mandar|publi(car|que)|postar|tweetar|responder|comentar|"
    r"compartilhar|encaminhar|comprar|compre|pagar|pague|pagamento|finalizar|concluir|"
    r"fechar pedido|fazer pedido|confirmar|assinar|contratar|transferir|pix|reservar|"
    r"doar|excluir|apagar|deletar|remover|descartar|esvaziar|redefinir|desinstalar|"
    r"instalar|executar|chamada de (voz|video)|"
    r"send|submit|post|publish|tweet|reply|comment|share|forward|buy|purchase|pay|"
    r"payment|check ?out|place order|order now|confirm|subscribe|transfer|book now|"
    r"donate|delete|remove|erase|discard|empty|reset|uninstall|install|run|"
    r"(voice|video|start) call)\b"
)
_SEARCH = re.compile(r"pesquis|busc|procur|search|find|filtr|filter")
_SECRET = re.compile(r"\b(senha|password|cvv|cvc|codigo de seguranca|security code)\b")


@dataclass
class Task:
    """O controle durante uma resposta da Ness."""

    window: Window | None = None
    items: dict[int, Item] = field(default_factory=dict)
    # O texto que sobrou de células que saíram da lista.
    texts: list[Item] = field(default_factory=list)
    # Um item continua com o mesmo número enquanto não mudar.
    numbers: dict[tuple[Any, ...], int] = field(default_factory=dict)
    cursor: tuple[int, int] | None = None
    is_stopped: bool = False
    # Janelas em que a página já apareceu, ou que já foram esperadas duas vezes.
    ready: set[int] = field(default_factory=set)
    waited: set[int] = field(default_factory=set)
    log: Path | None = None


_task: ContextVar[Task] = ContextVar("screen_task")
# De quem são os itens guardados agora. Os de outra resposta já foram soltos.
_owner: Task | None = None


def start_task(log: Path | None = None) -> None:
    """Vale para as ações da resposta que começa agora. `log` guarda o que a Ness viu e
    fez, para descobrir por que uma tarefa deu errado."""
    _task.set(Task(log=log))


def _current_task() -> Task:
    try:
        return _task.get()
    except LookupError:
        start_task()
        return _task.get()


def expect_mouse() -> None:
    """A pessoa vai usar o mouse para responder à Ness, e não para interrompê-la."""
    _current_task().cursor = None


def _check_mouse(task: Task) -> None:
    if task.cursor is not None and not task.is_stopped:
        x, y = keyboard.cursor()
        distance = max(abs(x - task.cursor[0]), abs(y - task.cursor[1]))
        task.is_stopped = distance > _MOUSE_MOVE
    if task.is_stopped:
        raise NotDone(_STOPPED)


# O que cada ação alcança e o risco dela


def _program_name(window: Window) -> str:
    if window.program.casefold() == windows._STORE_FRAME:
        return window.title  # um app da Microsoft Store
    return window.program or window.title


def controlled_program(_parameters: dict[str, Any]) -> str:
    """O nome que a pessoa vê no pedido de permissão."""
    window = _current_task().window
    if window is None:
        return ""
    if window.program.casefold() == windows._STORE_FRAME:
        return window.title
    return windows.program_label(window)


def _shown_name(item: Item) -> str:
    return item.name[:_NAME_LENGTH]


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", simplify(text))


def _find_item(task: Task, number: int, name: str) -> Item:
    items = task.items if task is _owner else {}
    item = items.get(number)
    if number == 0 and task is _owner:
        # Um site pode ter um botão que, para o Windows, é só um texto.
        texts = [
            i
            for i in [*_held, *task.texts]
            if i.kind == "text" and _words(i.name) == _words(name)
        ]
        if not name.strip() or len(texts) != 1:
            raise NotDone(f"{len(texts)} texts are {name!r}. Choose a numbered item.")
        return texts[0]
    if item is None:
        raise NotDone(f"There is no item {number} now. Use see_window to list them.")
    # Só os símbolos podem diferir: "Enviar ➤" e "Enviar".
    if _words(name) != _words(_shown_name(item)):
        raise NotDone(
            f"Item {number} is {_shown_name(item)!r}, and not {name!r}. Check the list."
        )
    return item


def _is_final(item: Item) -> bool:
    name = simplify(item.name)
    if item.kind not in ("button", "menu item") and len(name.split()) > 4:
        return False  # o assunto de um e-mail, ou o título de uma notícia
    return bool(_FINAL.search(name))


def _is_browser(window: Window) -> bool:
    return window.program.casefold() in _BROWSERS


def _enter_risk(task: Task, item: Item | None) -> Risk:
    """Enter pode enviar uma mensagem ou um formulário."""
    if item and _SEARCH.search(simplify(item.name)):
        return "medium"
    assert task.window is not None
    is_messenger = _MESSENGERS.search(simplify(_program_name(task.window)))
    return "high" if is_messenger or _is_browser(task.window) else "medium"


def look_risk(_parameters: dict[str, Any]) -> Risk:
    _check_mouse(_current_task())
    return "low"


def click_risk(parameters: dict[str, Any]) -> Risk:
    task = _current_task()
    _check_mouse(task)
    item = _find_item(task, parameters["item"], parameters["name"])
    return "high" if _is_final(item) else "medium"


def type_risk(parameters: dict[str, Any]) -> Risk:
    task = _current_task()
    _check_mouse(task)
    item = _find_item(task, parameters["item"], parameters["name"])
    if not item.is_editable:
        raise NotDone(f"Item {parameters['item']} is a {item.kind}, not a field.")
    name = simplify(item.name)
    if item.is_password or _SECRET.search(name):
        raise NotDone(
            "Ness never types passwords or card codes. Ask the user to type it."
        )
    if "terminal" in name:
        raise NotDone("Ness never types in a terminal. Tell the user.")
    assert task.window is not None
    # Um endereço escrito ali escaparia da proteção dos endereços.
    if _is_browser(task.window) and not any(
        item.is_inside(other)
        for other in task.items.values()
        if other.kind == "document"
    ):
        raise NotDone("This is not part of the page. To open a site, use open_website.")
    return _enter_risk(task, item) if parameters.get("enter") else "medium"


def key_risk(parameters: dict[str, Any]) -> Risk:
    task = _current_task()
    _check_mouse(task)
    if task.window is None or task is not _owner:
        raise NotDone("Use see_window first, to choose the window.")
    if parameters["key"] != "enter":
        return "medium"
    focused = next((item for item in task.items.values() if item.has_focus), None)
    if focused and focused.kind in ("button", "menu item", "link", "item"):
        return "high" if _is_final(focused) else "medium"
    return _enter_risk(task, focused)


# Ler a janela


_user32 = ctypes.WinDLL("user32")
_on_window = WINFUNCTYPE(wintypes.BOOL, c_void_p, c_void_p)
_user32.GetWindow.restype = c_void_p


def _process(handle: int) -> int:
    owner = wintypes.DWORD()
    _user32.GetWindowThreadProcessId(c_void_p(handle), byref(owner))
    return owner.value


def _class_name(handle: int) -> str:
    text = ctypes.create_unicode_buffer(256)
    _user32.GetClassNameW(c_void_p(handle), text, len(text))
    return text.value


def _popups(window: Window) -> list[int]:
    """Os menus e diálogos dela, que para o Windows são outras janelas."""
    found: list[int] = []
    process = _process(window.handle)

    def visit(handle: int, _: int | None) -> bool:
        if (
            handle != window.handle
            and _user32.IsWindowVisible(c_void_p(handle))
            and _process(handle) == process
        ):
            is_menu = _class_name(handle) == "#32768"
            owner = _user32.GetWindow(c_void_p(handle), 4)
            if is_menu or (
                owner == window.handle and "tooltip" not in _class_name(handle)
            ):
                found.append(handle)
        return True

    _user32.EnumWindows(_on_window(visit), None)
    return found


def _read(window: Window, everything: bool) -> list[Item]:
    items: list[Item] = []
    seen: set[tuple[int, ...]] = set()
    for handle in [window.handle, *_popups(window)]:
        try:
            read = uia.read_window(handle, everything)
        except Gone:
            if handle == window.handle:
                uia.forget(items)
                raise
            continue  # o menu fechou
        repeated = [item for item in read if item.id in seen]
        uia.forget(repeated)
        items += [item for item in read if item.id not in seen]
        seen |= {item.id for item in read}
        if handle == window.handle and _is_browser(window):
            items = _without_toolbar(items)
    return items


def _without_toolbar(items: list[Item]) -> list[Item]:
    """Os botões do navegador são dezenas, e ninguém pede por eles."""
    pages = [item for item in items if item.kind == "document"]
    if not pages:
        return items
    kept, dropped = [], []
    for item in items:
        is_kept = item.kind in ("tab", "field", "document") or any(
            item.is_offscreen or item.is_inside(page) for page in pages
        )
        (kept if is_kept else dropped).append(item)
    uia.forget(dropped)
    return kept


def _read_patiently(task: Task, window: Window, everything: bool) -> list[Item]:
    """No meio de uma troca de página, um programa pode não responder por um instante."""
    deadline = time.monotonic() + _BUSY_SECONDS
    while True:
        try:
            return _read(window, everything)
        except Gone:
            is_open = any(w.handle == window.handle for w in windows.open_windows())
            if task.is_stopped or not is_open or time.monotonic() > deadline:
                raise
        time.sleep(0.3)


def _signature(items: list[Item]) -> list[tuple[Any, ...]]:
    return [(item.id, item.name, item.value, *item.states) for item in items]


def _has_page(items: list[Item]) -> bool:
    return any(item.kind == "document" and _is_page(item, items) for item in items)


def _show_again(window: Window) -> None:
    """O Chrome não cria a página enquanto acha que a janela está escondida, e às vezes
    não percebe que ela veio para a frente."""
    handle = c_void_p(window.handle)
    _user32.ShowWindow(handle, 6)
    time.sleep(0.3)
    _user32.ShowWindow(handle, 9)
    _bring_to_front(window)


def _read_when_still(task: Task, window: Window, everything: bool) -> list[Item]:
    """Espera a janela parar de mudar, por pouco tempo: um vídeo nunca para."""
    # Navegadores só montam a lista da página depois do primeiro pedido.
    waits_page = window.handle not in task.ready and _class_name(
        window.handle
    ).startswith("Chrome_WidgetWin")
    items = _read_patiently(task, window, everything)
    start = time.monotonic()
    deadline = start + (3 if waits_page else 1.5)
    is_shown_again = False
    while time.monotonic() < deadline:
        if waits_page and not _has_page(items):
            if (
                not is_shown_again
                and time.monotonic() > start + 1
                and window.handle not in task.waited
                and not uia.page_windows(window.handle)
            ):
                is_shown_again = True
                _show_again(window)
                deadline += 2
            uia.wake(window.handle)  # a página pode ter acabado de abrir
        time.sleep(0.25)
        try:
            newer = _read_patiently(task, window, everything)
        except Gone:
            uia.forget(items)
            raise
        is_still = _signature(newer) == _signature(items)
        uia.forget(items)
        items = newer
        if is_still and (_has_page(items) or not waits_page):
            break
    if waits_page and (_has_page(items) or window.handle in task.waited):
        task.ready.add(window.handle)
    task.waited.add(window.handle)
    return items


def _line(number: int, item: Item) -> str:
    line = f"[{number}] {item.kind} {_shown_name(item)}".rstrip()
    if item.is_password:
        line += " (password: the user types it)"
    if item.value and item.value != item.name:
        line += f" = {item.value[:_VALUE_LENGTH]!r}"
    states = [*item.states, *(["off screen"] if item.is_offscreen else [])]
    if item.has_focus and item.is_editable:
        states.append("focused")
    return f"{line} ({', '.join(states)})" if states else line


def _without_repeats(items: list[Item]) -> list[Item]:
    """Um site põe os botões dentro de células e linhas com o nome deles. No Spotify,
    isso era boa parte da lista. Fica o de dentro, que é o que recebe o clique; do de
    fora, só o texto que sobra, como a duração de uma música."""
    kept = []
    for position, outer in enumerate(items):
        if outer.kind not in ("cell", "item") or outer.is_editable or not outer.name:
            kept.append(outer)
            continue
        left, top, right, bottom = outer.box
        names = []
        # Na ordem de leitura, o que está dentro dele vem logo depois.
        for inner in items[position + 1 :]:
            if not (
                left <= inner.box[0]
                and top <= inner.box[1]
                and inner.box[2] <= right
                and inner.box[3] <= bottom
            ):
                break
            # Uma linha com botões dentro ainda pode ser o que se quer clicar; uma
            # célula, não.
            if inner.name and (outer.kind == "cell" or inner.name == outer.name):
                names.append(re.escape(inner.name))
        rest = outer.name
        # O mais longo antes: "Tocar Aquarela" também tem "Aquarela".
        for name in sorted(names, key=len, reverse=True):
            rest = re.sub(rf"(?<!\w){name}(?!\w)", " ", rest, count=1)
        if rest == outer.name:
            kept.append(outer)
        elif _words(rest):
            kept.append(replace(outer, kind="text", name=" ".join(rest.split())))
    return kept


def _list(task: Task, items: list[Item], words: str) -> str:
    """O texto para o modelo. Guarda na tarefa só o que ele ficou sabendo."""
    wanted = _words(words)
    entries: list[tuple[str, int, Item]] = []
    last = ""
    matching = [
        item
        for item in items
        if item.kind != "area"
        and all(word in simplify(f"{item.name} {item.value}") for word in wanted)
    ]
    known = {id(item) for item in matching}
    for item in _without_repeats(matching):
        number = 0
        if item.kind == "text":
            # O texto de um botão vem de novo, dentro dele.
            line = item.name if item.name != last else ""
        elif item.name or item.is_editable:
            key = (item.id, item.kind, item.name)
            number = task.numbers.setdefault(key, len(task.numbers) + 1)
            line = _line(number, item)
            if item.kind == "document" and not _is_page(item, items):
                line += f"\n{uia.document_text(item, _DOCUMENT_LENGTH)}".rstrip()
        else:
            continue  # sem nome, ninguém saberia o que ele faz
        if line:
            last = item.name
            entries.append((line, number, item))
    if not entries:
        return "(nothing found)" if wanted else "(this program shows no items)"

    start, end = _cut([len(line) + 1 for line, _, _ in entries])
    lines = [line for line, _, _ in entries]
    if start < end:
        lines[start:end] = [
            f"({end - start} lines left out here: use see_window with words to find them)"
        ]
    for _, number, item in entries[:start] + entries[end:]:
        if number:
            task.items[number] = item
        elif id(item) not in known:
            task.texts.append(item)
    return "\n".join(lines)


def _cut(lengths: list[int]) -> tuple[int, int]:
    """Onde começa e termina o que não cabe. Sai do meio: no fim costumam ficar os
    controles, como os de tocar e pausar."""
    if sum(lengths) <= MAX_LENGTH:
        return 0, 0
    start, end = 0, len(lengths)
    room = MAX_LENGTH * 2 // 3
    while lengths[start] <= room:
        room -= lengths[start]
        start += 1
    room = MAX_LENGTH // 3
    while end > start and lengths[end - 1] <= room:
        end -= 1
        room -= lengths[end]
    return start, end


def _is_page(document: Item, items: list[Item]) -> bool:
    """Uma página já traz os textos dela como itens."""
    return any(
        item is not document and item.kind != "area" and item.is_inside(document)
        for item in items
    )


def _show(task: Task, words: str = "") -> str:
    global _owner
    assert task.window is not None
    items = _read_when_still(task, task.window, bool(words))
    if _owner is not None:
        uia.forget(_held)
    _held[:] = items
    _owner = task
    # Os números antigos ainda valem só para o que continua na lista.
    task.items, task.texts = {}, []
    title = windows._title(task.window.handle) or task.window.title
    program = _program_name(task.window)
    # Sempre todos: as regras de escrever precisam saber onde fica a página.
    text = _list(task, items, words)
    for item in items:
        if item.kind == "document":
            key = (item.id, item.kind, item.name)
            number = task.numbers.setdefault(key, len(task.numbers) + 1)
            task.items.setdefault(number, item)
    if _is_browser(task.window) and not any(i.kind == "document" for i in items):
        text += "\n(the page did not show up yet: use see_window again)"
    return f"Window: {title} ({program})\n{text}"


_held: list[Item] = []


def _bring_to_front(window: Window) -> None:
    if not windows._is_done(window, "focus"):
        windows._send(window, "focus")
        if not windows._wait(lambda: windows._is_done(window, "focus"), 1.5):
            raise NotDone("Windows did not let this window come to the front.")


def _see(task: Task, program: str, title: str, words: str) -> str:
    opened = windows.open_windows()
    if program.strip() or title.strip():
        found = windows.find_windows(opened, program, title)
    elif task.window:
        found = [window for window in opened if window.handle == task.window.handle]
    else:
        found = opened[:1]
    if not found:
        raise NotDone(
            f"No open window matches. These are open: {windows._list(opened)}"
        )
    window = found[0]
    reason = _FORBIDDEN.get(window.program.casefold())
    if simplify(window.title) in _FORBIDDEN_TITLES:
        reason = "it protects the computer"
    if reason:
        raise NotDone(f"Ness never controls {_program_name(window)}: {reason}.")
    _bring_to_front(window)
    task.window = window
    return _show(task, words)


# Agir


def _act(task: Task, act: Callable[[], None]) -> str:
    """Faz e devolve como a janela ficou, para o modelo não precisar pedir."""
    window = task.window
    assert window is not None
    before = {other.handle for other in windows.open_windows()}
    if window.handle not in before:
        raise NotDone("This window is closed. Use list_windows.")
    _bring_to_front(window)
    if task.is_stopped:
        raise NotDone(_STOPPED)
    try:
        act()
    finally:
        task.cursor = keyboard.cursor()
    time.sleep(0.3)
    after = windows.open_windows()
    new = [other for other in after if other.handle not in before]
    note = "Done."
    if new:
        note += f" A new window opened: {windows._list(new)}. To use it, see_window."
    if window.handle not in {other.handle for other in after}:
        return f"{note} The window closed. These are open: {windows._list(after)}"
    try:
        return f"{note}\n{_show(task)}"
    except Gone:
        return f"{note} The window did not answer. Use see_window to check it."


def _click(task: Task, item: Item, double: bool) -> None:
    uia.check_unchanged(item)
    if item.is_offscreen:
        uia.scroll_to(item)
        time.sleep(0.2)
    if double or not uia.press(item):
        if item.is_editable and uia.focus(item) and not double:
            return
        assert task.window is not None
        x, y = uia.point_of(item, task.window.handle)
        keyboard.click_at(x, y, double)


def _type_with_keys(task: Task, text: str) -> None:
    assert task.window is not None
    if uia.focus_is_password():
        raise NotDone("The cursor went to a password field. Nothing was typed.")
    task.cursor = keyboard.cursor()
    for start in range(0, len(text), 40):
        _check_mouse(task)
        if not windows._is_done(task.window, "focus"):
            raise NotDone("Another window came to the front, and typing stopped.")
        keyboard.write_text(text[start : start + 40])
        time.sleep(0.02)


def _type(task: Task, item: Item, text: str, add: bool, enter: bool) -> None:
    uia.check_unchanged(item)
    if item.is_offscreen:
        uia.scroll_to(item)
    # O conteúdo de um documento nunca é trocado inteiro.
    whole = uia.read_value(item) + text if add else text
    if item.kind == "document" or not uia.write(item, whole):
        if not uia.focus(item):
            raise NotDone("This field does not accept text.")
        keyboard.press_keys("ctrl+end" if add or item.kind == "document" else "ctrl+a")
        _type_with_keys(task, text)
    if enter:
        uia.focus(item)
        time.sleep(0.1)
        keyboard.press_keys("enter")


def _scroll(task: Task, down: bool) -> None:
    areas = [
        item
        for item in _held
        if item.kind in ("area", "document") and not item.is_offscreen
    ]
    areas.sort(key=lambda i: (i.box[0] - i.box[2]) * (i.box[3] - i.box[1]))
    if not any(uia.scroll(area, down) for area in areas):
        keyboard.press_keys("page_down" if down else "page_up")


def _log(task: Task, name: str, details: dict[str, Any], result: str) -> None:
    if task.log is None:
        return
    entry = f"--- {datetime.now():%d/%m %H:%M:%S} {name} {details}\n{result}\n"
    try:
        old = task.log.read_text("utf-8") if task.log.exists() else ""
        # Só o fim: serve para entender a última tarefa, e não para guardar tudo.
        task.log.write_text((old + entry)[-300_000:], "utf-8")
    except OSError:
        pass


async def _run(
    name: str, details: dict[str, Any], work: Callable[[Task], str]
) -> ActionResult:
    task = _current_task()
    is_done = True
    try:
        text = await uia.run(work, task)
    except asyncio.CancelledError:
        task.is_stopped = True  # a thread confere isto antes do próximo passo
        raise
    except (NotDone, Gone) as problem:
        is_done, text = False, str(problem)
        if isinstance(problem, Gone):
            text += " Nothing was done. Use see_window to see how it is now."
    _log(task, name, details, text if is_done else f"FAILED: {text}")
    return ActionResult(type="requires_response", status=is_done, content=text)


ItemNumber = Annotated[
    int,
    Field(description="Número do item na última lista, ou 0 para um texto sem número"),
]
ItemName = Annotated[str, Field(description="Nome do item, igual ao da lista")]


async def see_window(
    program: Annotated[
        str, Field(description="Nome do programa. Exemplo: Word, Chrome")
    ] = "",
    title: Annotated[str, Field(description="Título da janela, ou palavras dele")] = "",
    words: Annotated[
        str,
        Field(
            description="Só os itens com estas palavras, também os que só aparecem ao "
            "rolar. Vazio lista tudo o que está visível"
        ),
    ] = "",
) -> ActionResult:
    """Lista os textos, botões e campos da janela de um programa aberto, para ler o que
    há nela ou para usá-la. Cada item tem um número. Sem program nem title, é a mesma
    janela de antes."""
    details = {"program": program, "title": title, "words": words}
    return await _run(
        "see_window", details, lambda task: _see(task, program, title, words)
    )


async def click_item(
    item: ItemNumber,
    name: ItemName,
    double: Annotated[
        bool, Field(description="Clique duplo, só para abrir algo de uma lista")
    ] = False,
) -> ActionResult:
    """Clica em um item da janela listada por see_window e devolve a lista nova."""

    def work(task: Task) -> str:
        found = _find_item(task, item, name)
        return _act(task, lambda: _click(task, found, double))

    return await _run("click_item", {"item": item, "name": name}, work)


async def type_text(
    item: ItemNumber,
    name: Annotated[
        str, Field(description="Nome do campo, igual ao da lista. Vazio se não tiver")
    ],
    text: Annotated[str, Field(max_length=MAX_TYPED)],
    add: Annotated[
        bool,
        Field(description="Mantém o que já está escrito e continua no fim"),
    ] = False,
    enter: Annotated[
        bool, Field(description="Aperta Enter depois, como em uma pesquisa")
    ] = False,
) -> ActionResult:
    """Escreve em um campo da janela listada por see_window e devolve a lista nova.
    Troca o que estava no campo; em um documento, escreve no fim."""

    def work(task: Task) -> str:
        found = _find_item(task, item, name)
        return _act(task, lambda: _type(task, found, text, add, enter))

    details = {"item": item, "name": name, "text": text, "enter": enter}
    return await _run("type_text", details, work)


async def press_key(
    key: Annotated[
        Literal[
            "enter",
            "escape",
            "tab",
            "shift+tab",
            "up",
            "down",
            "left",
            "right",
            "home",
            "end",
            "page_up",
            "page_down",
            "ctrl+s",
            "ctrl+z",
            "ctrl+f",
            "go_back",
        ],
        Field(
            description="Vai para onde estiver o cursor da janela. go_back volta à "
            "página anterior do navegador"
        ),
    ],
) -> ActionResult:
    """Aperta uma tecla na janela listada por see_window e devolve a lista nova. Prefira
    click_item quando houver um botão."""

    def work(task: Task) -> str:
        return _act(task, lambda: keyboard.press_keys(key))

    return await _run("press_key", {"key": key}, work)


async def scroll_window(
    direction: Literal["down", "up"],
) -> ActionResult:
    """Rola a janela listada por see_window e devolve o que ficou visível. Para achar
    algo pelo nome, use see_window com words, que é mais rápido."""

    def work(task: Task) -> str:
        if task.window is None or task is not _owner:
            raise NotDone("Use see_window first, to choose the window.")
        return _act(task, lambda: _scroll(task, direction == "down"))

    return await _run("scroll_window", {"direction": direction}, work)
