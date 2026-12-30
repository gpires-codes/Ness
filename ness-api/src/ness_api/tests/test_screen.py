"""O controle de outros programas, com uma janela de mentira: nenhum clique nem tecla
de verdade."""

import asyncio
import re
import sys
from ctypes import c_void_p
from types import SimpleNamespace

import pytest

if sys.platform != "win32":
    pytest.skip("only on Windows", allow_module_level=True)

from ness_api.actions import keyboard, screen, screen_control, uia, windows
from ness_api.actions.folders import NotDone
from ness_api.actions.screen import Task
from ness_api.actions.uia import Gone, Item
from ness_api.actions.windows import Window

PAGE = (0, 100, 800, 700)
INSIDE = (10, 200, 50, 220)
TOOLBAR = (10, 20, 50, 40)


def make_item(kind, name="", box=INSIDE, **options) -> Item:
    make_item.count += 1
    return Item(c_void_p(), (make_item.count,), kind, name, box=box, **options)


make_item.count = 0


@pytest.fixture
def fake(monkeypatch):
    """O computador: `items` é o que a janela mostra, e `done`, o que fizeram nela."""
    fake = SimpleNamespace(
        items=[], done=[], mouse=(5, 5), windows=[Window(1, "Tarefas", "tarefas")]
    )

    async def run(work, *arguments):
        return work(*arguments)

    def write(item, text):
        fake.done.append(("write", item.name, text))
        return True

    def press(item):
        fake.done.append(("press", item.name))
        return True

    monkeypatch.setattr(uia, "run", run)
    monkeypatch.setattr(uia, "press", press)
    monkeypatch.setattr(uia, "write", write)
    monkeypatch.setattr(uia, "read_value", lambda item: item.value)
    monkeypatch.setattr(uia, "focus", lambda _item: True)
    monkeypatch.setattr(uia, "focus_is_password", lambda: False)
    monkeypatch.setattr(uia, "scroll", lambda *_: False)
    monkeypatch.setattr(uia, "document_text", lambda item, _length: item.value)
    for name in ("forget", "check_unchanged", "wake"):
        monkeypatch.setattr(uia, name, lambda _: None)
    monkeypatch.setattr(uia, "read_window", lambda *_: list(fake.items))
    monkeypatch.setattr(screen, "_popups", lambda _: [])
    monkeypatch.setattr(screen, "_class_name", lambda _: "")
    monkeypatch.setattr(screen.time, "sleep", lambda _: None)
    monkeypatch.setattr(windows, "open_windows", lambda: list(fake.windows))
    monkeypatch.setattr(windows, "_title", lambda _: "")
    monkeypatch.setattr(windows, "_is_done", lambda *_: True)
    monkeypatch.setattr(keyboard, "cursor", lambda: fake.mouse)
    monkeypatch.setattr(
        keyboard, "press_keys", lambda name: fake.done.append(("key", name))
    )
    monkeypatch.setattr(
        keyboard, "write_text", lambda text: fake.done.append(("keys", text))
    )
    monkeypatch.setattr(
        keyboard, "click_at", lambda *_: fake.done.append(("mouse click",))
    )
    screen._held.clear()
    monkeypatch.setattr(screen, "_owner", None)
    # Cada teste começa uma resposta nova.
    task = Task()
    monkeypatch.setattr(screen, "_current_task", lambda: task)
    fake.task = task
    return fake


def see(fake, *items, **options):
    fake.items = list(items)
    result = asyncio.run(screen.see_window(**options))
    assert result.status, result.content
    return result.content


# A lista


def test_the_list_says_what_each_item_is(fake):
    text = see(
        fake,
        make_item("text", "Nova tarefa"),
        make_item("field", "Nome", value="Ana", is_editable=True, has_focus=True),
        make_item("checkbox", "Urgente", states=["checked"]),
        make_item("field", "Senha", is_password=True, is_editable=True),
        make_item("button"),
        make_item("area", "Painel"),
    )
    assert text.splitlines() == [
        "Window: Tarefas (tarefas)",
        "Nova tarefa",
        "[1] field Nome = 'Ana' (focused)",
        "[2] checkbox Urgente (checked)",
        "[3] field Senha (password: the user types it)",
    ]


def test_an_item_keeps_its_number_while_it_does_not_change(fake):
    save, name = make_item("button", "Salvar"), make_item("field", "Nome")
    see(fake, save, name)
    text = see(fake, make_item("button", "Novo"), name)
    assert "[2] field Nome" in text and "[3] button Novo" in text
    with pytest.raises(NotDone, match="no item 1"):
        screen.click_risk({"item": 1, "name": "Salvar"})


def test_words_find_only_some_items(fake):
    text = see(
        fake, make_item("button", "Ação"), make_item("button", "Outro"), words="acao"
    )
    assert "Ação" in text and "Outro" not in text


def test_what_only_repeats_its_buttons_is_left_out(fake):
    def row(top, *items):
        return [
            make_item(k, n, (left, top, right, top + 9)) for k, n, left, right in items
        ]

    text = see(
        fake,
        *row(
            10,
            ("cell", "Tocar Aquarela Aquarela, Toquinho Letra", 0, 90),
            ("cell", "Aquarela", 0, 90),
            ("button", "Tocar Aquarela", 0, 20),
            ("link", "Aquarela", 20, 40),
            ("link", "Toquinho", 40, 60),
            ("cell", "3:12", 60, 80),
        ),
        *row(30, ("item", "Ana", 0, 90), ("link", "Ana", 0, 20)),
        # Uma conversa: a linha é que abre, e o botão dentro dela é outra coisa.
        *row(50, ("item", "Bia Oi Menu", 0, 90), ("button", "Menu", 80, 90)),
        # O de fora não some por causa de outro que só tem o mesmo nome.
        *row(70, ("cell", "Total", 0, 40), ("button", "Total", 50, 90)),
    )
    assert [re.sub(r"^\[\d+\] ", "", line) for line in text.splitlines()[1:]] == [
        ", Letra",
        "button Tocar Aquarela",
        "link Aquarela",
        "link Toquinho",
        "cell 3:12",
        "link Ana",
        "item Bia Oi Menu",
        "button Menu",
        "cell Total",
        "button Total",
    ]
    assert screen.click_risk({"item": 0, "name": "Letra"}) == "medium"
    text = see(fake, *fake.items, words="aquarela toquinho")
    assert text.endswith("] cell Tocar Aquarela Aquarela, Toquinho Letra")


def test_a_window_that_is_changing_is_read_again(fake, monkeypatch):
    answers = [Gone("busy"), Gone("busy")]

    def read(*_):
        if answers:
            raise answers.pop()
        return list(fake.items)

    see(fake, make_item("button", "Tocar"))
    monkeypatch.setattr(uia, "read_window", read)
    result = asyncio.run(screen.click_item(1, "Tocar"))
    assert result.status and "button Tocar" in result.content


def test_a_window_that_never_answers_does_not_hold_the_reply(fake, monkeypatch):
    def read(*_):
        raise Gone("busy")

    see(fake, make_item("button", "Tocar"))
    clock = iter(range(1000))
    monkeypatch.setattr(screen.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(uia, "read_window", read)
    result = asyncio.run(screen.click_item(1, "Tocar"))
    assert result.status and "did not answer. Use see_window" in result.content
    assert next(clock) < 20


def test_a_long_list_loses_the_middle_and_says_so(fake):
    items = [make_item("button", f"Botão {'a' * 80} {i}") for i in range(300)]
    text = see(fake, *items, make_item("button", "Pausar"))
    assert len(text) < screen.MAX_LENGTH + 200
    assert re.search(r"\n\(\d+ lines left out here: use see_window with words", text)
    assert "a 0\n" in text and text.endswith("[301] button Pausar")
    assert screen.click_risk({"item": 301, "name": "Pausar"}) == "medium"
    with pytest.raises(NotDone):  # o modelo não viu este
        screen.click_risk({"item": 150, "name": items[149].name})


def test_one_enormous_item_is_left_out(fake):
    text = see(fake, make_item("text", "a" * 20_000), make_item("button", "Pausar"))
    assert "(1 lines left out" in text and "button Pausar" in text


@pytest.mark.parametrize(
    ("program", "title"),
    [
        ("WindowsTerminal", "PowerShell"),
        ("cmd", "Prompt"),
        ("KeePassXC", "Senhas"),
        ("explorer", "Downloads"),
        ("SecHealthUI", "Segurança do Windows"),
    ],
)
def test_some_programs_are_never_controlled(fake, program, title):
    fake.windows = [Window(1, title, program)]
    result = asyncio.run(screen.see_window(title=title))
    assert not result.status and "never controls" in result.content
    assert fake.task.window is None


def test_a_browser_that_thinks_it_is_hidden_is_shown_again_once(fake, monkeypatch):
    clock = iter(range(1000))
    shown = []
    monkeypatch.setattr(screen.time, "monotonic", lambda: next(clock) / 4)
    monkeypatch.setattr(screen, "_class_name", lambda _: "Chrome_WidgetWin_1")
    monkeypatch.setattr(uia, "page_windows", lambda _: [])
    monkeypatch.setattr(screen, "_show_again", shown.append)
    fake.windows = [Window(1, "Site - Google Chrome", "chrome")]
    for _ in range(2):
        assert "did not show up yet" in see(fake, make_item("button", "Voltar"))
    assert shown == fake.windows


# O risco


@pytest.mark.parametrize(
    ("kind", "name", "risk"),
    [
        ("button", "Salvar", "medium"),
        ("button", "Enviar ➤", "high"),
        ("button", "Send", "high"),
        ("button", "Finalizar compra", "high"),
        ("button", "Excluir conta", "high"),
        ("menu item", "Responder a todos que estão nesta conversa", "high"),
        ("link", "Comprar", "high"),
        # O título de uma notícia, e não um botão.
        ("link", "Como comprar uma casa em 2027", "medium"),
        ("button", "Remetentes", "medium"),
    ],
)
def test_the_name_says_if_a_click_may_have_no_way_back(fake, kind, name, risk):
    see(fake, make_item(kind, name))
    assert screen.click_risk({"item": 1, "name": name}) == risk


def test_the_name_must_be_the_one_of_the_item(fake):
    see(fake, make_item("button", "Enviar"), make_item("button", "Salvar"))
    with pytest.raises(NotDone, match="'Enviar', and not 'Salvar'"):
        screen.click_risk({"item": 1, "name": "Salvar"})


def test_a_text_that_works_as_a_button_is_clicked_by_its_name(fake):
    see(
        fake,
        make_item("text", "Excluir"),
        make_item("text", "a"),
        make_item("text", "a"),
    )
    assert screen.click_risk({"item": 0, "name": "Excluir"}) == "high"
    for name in ("a", "", "outro"):
        with pytest.raises(NotDone):
            screen.click_risk({"item": 0, "name": name})


@pytest.mark.parametrize(
    ("name", "options"),
    [
        ("Senha", {}),
        ("Acesso", {"is_password": True}),
        ("Código de segurança", {}),
        ("Terminal 1", {}),
    ],
)
def test_secrets_and_commands_are_never_typed(fake, name, options):
    see(fake, make_item("field", name, is_editable=True, **options))
    with pytest.raises(NotDone, match="never types"):
        screen.type_risk({"item": 1, "name": name, "text": "x"})


def test_only_a_field_receives_text(fake):
    see(fake, make_item("button", "Salvar"))
    with pytest.raises(NotDone, match="not a field"):
        screen.type_risk({"item": 1, "name": "Salvar", "text": "x"})


def test_the_address_bar_is_not_used(fake):
    fake.windows = [Window(1, "Site - Google Chrome", "chrome")]
    text = see(
        fake,
        make_item("field", "Endereço", TOOLBAR, is_editable=True),
        make_item("button", "Favoritos", TOOLBAR),
        make_item("document", "Site", PAGE),
        make_item("field", "Nome", is_editable=True),
    )
    assert "Favoritos" not in text
    with pytest.raises(NotDone, match="open_website"):
        screen.type_risk({"item": 1, "name": "Endereço", "text": "a.com"})
    assert screen.type_risk({"item": 3, "name": "Nome", "text": "a"}) == "medium"


@pytest.mark.parametrize(
    ("program", "field", "risk"),
    [
        ("tarefas", "Título", "medium"),
        ("WhatsApp", "Mensagem", "high"),
        ("WhatsApp", "Pesquisar", "medium"),
        ("chrome", "Comentário", "high"),
        ("chrome", "Buscar", "medium"),
    ],
)
def test_enter_may_send_a_message(fake, program, field, risk):
    fake.windows = [Window(1, "Janela", program)]
    see(
        fake,
        make_item("document", "Página", PAGE),
        make_item("text", "a"),
        make_item("field", field, is_editable=True, has_focus=True),
    )
    typing = {"item": 2, "name": field, "text": "a"}
    assert screen.type_risk({**typing, "enter": True}) == risk
    assert screen.type_risk({**typing, "enter": False}) == "medium"
    assert screen.key_risk({"key": "enter"}) == risk
    assert screen.key_risk({"key": "tab"}) == "medium"


def test_enter_on_a_button_is_a_click(fake):
    see(fake, make_item("button", "Enviar", has_focus=True))
    assert screen.key_risk({"key": "enter"}) == "high"


def test_nothing_is_done_before_seeing_the_window(fake):
    for risk, parameters in (
        (screen.click_risk, {"item": 1, "name": "Salvar"}),
        (screen.type_risk, {"item": 1, "name": "Nome", "text": "a"}),
        (screen.key_risk, {"key": "enter"}),
    ):
        with pytest.raises(NotDone, match="see_window"):
            risk(parameters)
    assert not asyncio.run(screen.scroll_window("down")).status


def test_the_items_of_another_reply_do_not_count(fake, monkeypatch):
    see(fake, make_item("button", "Salvar"))
    monkeypatch.setattr(screen, "_current_task", Task)
    with pytest.raises(NotDone):
        screen.click_risk({"item": 1, "name": "Salvar"})


# Agir


def test_a_click_returns_the_new_list(fake):
    see(fake, make_item("button", "Salvar"))
    fake.items = [make_item("text", "Salvo")]
    result = asyncio.run(screen.click_item(1, "Salvar"))
    assert result.status and fake.done == [("press", "Salvar")]
    assert result.content.startswith("Done.") and "Salvo" in result.content


def test_typing_replaces_or_continues(fake):
    see(fake, make_item("field", "Nome", value="Ana", is_editable=True))
    asyncio.run(screen.type_text(1, "Nome", " Lima", add=True))
    asyncio.run(screen.type_text(1, "Nome", "Bia", enter=True))
    assert fake.done == [
        ("write", "Nome", "Ana Lima"),
        ("write", "Nome", "Bia"),
        ("key", "enter"),
    ]


def test_a_document_is_never_replaced(fake):
    see(fake, make_item("document", "Texto", value="Olá", is_editable=True))
    asyncio.run(screen.type_text(1, "Texto", " mundo"))
    assert fake.done == [("key", "ctrl+end"), ("keys", " mundo")]


def test_nothing_is_typed_if_the_cursor_went_to_a_password(fake, monkeypatch):
    see(fake, make_item("document", "Texto", is_editable=True))
    monkeypatch.setattr(uia, "focus_is_password", lambda: True)
    result = asyncio.run(screen.type_text(1, "Texto", "a"))
    assert not result.status and ("keys", "a") not in fake.done


def test_an_item_that_changed_is_not_clicked(fake, monkeypatch):
    def changed(_item):
        raise Gone("The item changed.")

    see(fake, make_item("button", "Salvar"))
    monkeypatch.setattr(uia, "check_unchanged", changed)
    result = asyncio.run(screen.click_item(1, "Salvar"))
    assert not result.status and "Nothing was done" in result.content
    assert fake.done == []


def test_a_closed_window_is_reported(fake):
    see(fake, make_item("button", "Fechar"))
    fake.windows = []
    result = asyncio.run(screen.click_item(1, "Fechar"))
    assert not result.status and fake.done == []


# Interromper


def test_moving_the_mouse_stops_the_whole_reply(fake):
    see(fake, make_item("button", "Salvar"))
    click = {"item": 1, "name": "Salvar"}
    asyncio.run(screen.click_item(**click))
    fake.mouse = (20, 20)  # um esbarrão
    screen.click_risk(click)
    fake.mouse = (300, 5)
    with pytest.raises(NotDone, match="moved the mouse"):
        screen.click_risk(click)
    fake.mouse = (5, 5)
    with pytest.raises(NotDone, match="moved the mouse"):
        screen.look_risk({})


def test_answering_a_request_does_not_interrupt(fake):
    see(fake, make_item("button", "Salvar"))
    asyncio.run(screen.click_item(1, "Salvar"))
    screen.expect_mouse()
    fake.mouse = (300, 5)
    screen.click_risk({"item": 1, "name": "Salvar"})


def test_moving_the_mouse_stops_the_typing(fake, monkeypatch):
    def write_text(text):
        fake.done.append(text)
        fake.mouse = (300, 300)

    see(fake, make_item("document", "Texto", is_editable=True))
    monkeypatch.setattr(keyboard, "write_text", write_text)
    result = asyncio.run(screen.type_text(1, "Texto", "a" * 200))
    assert not result.status and fake.done == [("key", "ctrl+end"), "a" * 40]


def test_a_cancelled_reply_does_not_act_later(fake, monkeypatch):
    async def cancelled(*_):
        raise asyncio.CancelledError

    see(fake, make_item("button", "Salvar"))
    monkeypatch.setattr(uia, "run", cancelled)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(screen.click_item(1, "Salvar"))
    with pytest.raises(NotDone):
        screen._act(fake.task, lambda: fake.done.append("clicked"))
    assert fake.done == []


# O registro


@pytest.mark.parametrize("is_saved", [True, False])
def test_only_a_saved_conversation_leaves_a_record(monkeypatch, tmp_path, is_saved):
    monkeypatch.setenv("NESS_DATA_DIR", str(tmp_path))
    started = []
    monkeypatch.setattr(screen, "start_task", started.append)
    screen_control.start_task(is_saved)
    assert started == [tmp_path / "screen_log.txt" if is_saved else None]


def test_the_record_has_what_was_seen_and_done(fake, tmp_path):
    fake.task.log = tmp_path / "log.txt"
    see(fake, make_item("button", "Salvar"))
    asyncio.run(screen.click_item(1, "Salvar"))
    asyncio.run(screen.click_item(9, "Nada"))
    text = fake.task.log.read_text("utf-8")
    assert "see_window" in text and "[1] button Salvar" in text
    assert "click_item {'item': 1, 'name': 'Salvar'}" in text and "FAILED" in text


def test_the_keys_can_not_open_or_close_programs():
    keys = {key for combination in keyboard.KEYS.values() for key in combination}
    assert not keys & {0x5B, 0x5C}  # a tecla do Windows
    assert (0x12, 0x73) not in keyboard.KEYS.values()  # Alt+F4


def test_the_request_names_the_program_and_not_its_title(fake, monkeypatch):
    path = r"C:\Windows\System32\notepad.exe"
    monkeypatch.setattr(windows, "_program_path", lambda _: path)
    fake.task.window = Window(1, "Calculadora", "notepad")
    assert screen.controlled_program({}) not in ("", "Calculadora", "notepad")
    monkeypatch.setattr(windows, "_program_path", lambda _: "")
    assert screen.controlled_program({}) == "notepad"
    # A janela de um app da Microsoft Store é de outro programa.
    fake.task.window = Window(1, "Calculadora", "ApplicationFrameHost")
    assert screen.controlled_program({}) == "Calculadora"
