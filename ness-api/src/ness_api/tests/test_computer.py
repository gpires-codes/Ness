"""Programas, janelas, volume e música. Os testes não mexem no computador de verdade:
nada é aberto, fechado, aumentado nem pausado."""

import asyncio
import sys
from types import SimpleNamespace

import pytest

if sys.platform != "win32":
    pytest.skip("only on Windows", allow_module_level=True)

from ness_api.actions import apps, sound, windows
from ness_api.actions.folders import NotDone
from ness_api.actions.windows import Window

APPS = {
    "Bloco de notas": "Microsoft.WindowsNotepad_8wekyb3d8bbwe!App",
    "Google Chrome": "Chrome",
    "Visual Studio 2022": "VisualStudio.1",
    "Visual Studio Code": "Microsoft.VisualStudioCode",
    "Word": "Microsoft.Office.WINWORD.EXE.15",
    "WordPad": "WordPad",
}


@pytest.fixture
def started(monkeypatch):
    targets = []
    monkeypatch.setattr(apps, "allow_foreground", lambda: None)
    monkeypatch.setattr(apps.os, "startfile", targets.append)
    return targets


# Programas


def test_the_start_menu_is_readable():
    found = apps.installed_apps()
    assert found and all(name and app_id for name, app_id in found.items())


@pytest.mark.parametrize(
    ("wanted", "name"),
    [
        ("word", "Word"),
        ("Bloco de Notas", "Bloco de notas"),
        ("chrome", "Google Chrome"),
        ("visual code", "Visual Studio Code"),
        ("wordp", "WordPad"),
        ("notepad", "Bloco de notas"),
    ],
)
def test_find_an_app(wanted, name):
    assert apps.find_app(wanted, APPS) == name


@pytest.mark.parametrize(
    ("wanted", "problem"),
    [
        ("visual studio", "Visual Studio 2022, Visual Studio Code"),
        ("photoshop", "No program has this name.*Bloco de notas, Google Chrome"),
        (" ", "Say the name"),
    ],
)
def test_do_not_guess_an_app(wanted, problem):
    with pytest.raises(NotDone, match=problem):
        apps.find_app(wanted, APPS)


def test_open_an_app(started, monkeypatch):
    monkeypatch.setattr(apps, "installed_apps", lambda: APPS)
    result = asyncio.run(apps.open_app("chrome"))
    assert result.status and result.content == "Google Chrome was opened."
    assert started == ["shell:AppsFolder\\Chrome"]


# Arquivos


@pytest.mark.parametrize(
    ("name", "risk"),
    [
        ("conta.pdf", "low"),
        ("FOTO.JPG", "low"),
        ("jogo.exe", "high"),
        ("conta.pdf.exe", "high"),
        ("macro.xlsm", "high"),
        ("pagina.html", "high"),
        ("atalho.lnk", "high"),
        ("script.py", "high"),
        ("sem extensao", "high"),
    ],
)
def test_a_file_that_can_run_something_always_asks(home, name, risk):
    (home / "Downloads" / name).touch()
    assert apps.open_file_risk({"path": f"Downloads/{name}"}) == risk


def test_what_will_not_open_does_not_ask(home):
    (home / "Downloads" / "jogo.exe").mkdir()
    (home / ".ssh").mkdir()
    for path in ("Downloads", "Downloads/jogo.exe", "Downloads/x.exe", "~/.ssh"):
        assert apps.open_file_risk({"path": path}) == "low"


def test_open_a_file_and_a_folder(home, started):
    file = home / "Downloads" / "conta.pdf"
    file.touch()
    for path in ("Downloads/conta.pdf", "Downloads"):
        assert asyncio.run(apps.open_file(path)).status
    assert started == [str(file), str(file.parent)]


@pytest.mark.parametrize("path", ["Downloads/x.pdf", "~/.ssh", "\\\\pc\\x.pdf"])
def test_open_file_respects_the_limits(home, started, path):
    (home / ".ssh").mkdir()
    assert not asyncio.run(apps.open_file(path)).status
    assert started == []


@pytest.mark.parametrize(
    ("code", "problem"), [(1155, "No program"), (1223, "cancelled"), (5, "not allow")]
)
def test_explain_why_it_did_not_open(home, monkeypatch, code, problem):
    def fail(_target):
        raise OSError(0, "x", None, code)

    monkeypatch.setattr(apps, "allow_foreground", lambda: None)
    monkeypatch.setattr(apps.os, "startfile", fail)
    (home / "Downloads" / "a.txt").touch()
    result = asyncio.run(apps.open_file("Downloads/a.txt"))
    assert not result.status and problem in result.content


# Janelas

WORD = Window(1, "conta.docx - Word", "WINWORD")
TAB = Window(2, "Curso de Word | WordPress - Google Chrome", "chrome")
OTHER_TAB = Window(3, "YouTube - Google Chrome", "chrome")
SPOTIFY = Window(4, "Artista - Canção", "Spotify")
CALCULATOR = Window(5, "Calculadora", "ApplicationFrameHost")
WINDOWS = [WORD, TAB, OTHER_TAB, SPOTIFY, CALCULATOR]


@pytest.mark.parametrize(
    ("program", "title", "found"),
    [
        ("Word", "", [WORD]),
        ("chrome", "", [TAB, OTHER_TAB]),
        ("Google Chrome", "youtube", [OTHER_TAB]),
        ("spotify", "", [SPOTIFY]),
        ("calculadora", "", [CALCULATOR]),
        ("", "cancao", [SPOTIFY]),
        ("", "Conta.docx - word", [WORD]),
        ("", "word", [WORD, TAB]),
        # "a" não é o começo de qualquer palavra com essa letra.
        ("", "a cancao", [SPOTIFY]),
        ("", "e", []),
        ("Excel", "", []),
        ("Word", "youtube", []),
    ],
)
def test_find_windows(program, title, found):
    assert windows.find_windows(WINDOWS, program, title) == found


@pytest.fixture
def desktop(monkeypatch):
    """Janelas de mentira. As de `stubborn` ignoram os comandos."""
    fake = SimpleNamespace(sent=[], done=set(), stubborn=set())

    def send(window, command):
        fake.sent.append((command, window))
        if window not in fake.stubborn:
            fake.done.add((command, window))

    monkeypatch.setattr(windows, "open_windows", lambda: WINDOWS)
    monkeypatch.setattr(windows, "_is_minimized", lambda _window: False)
    monkeypatch.setattr(windows, "_send", send)
    monkeypatch.setattr(windows, "_is_done", lambda w, c: (c, w) in fake.done)
    monkeypatch.setattr(windows, "_CLOSE_SECONDS", 0)
    monkeypatch.setattr(windows, "_CHANGE_SECONDS", 0)
    return fake


def change(*arguments, **options):
    return asyncio.run(windows.change_window(*arguments, **options))


def test_the_last_used_window_is_the_one_that_changes(desktop):
    assert change("focus", program="chrome").status
    assert change("minimize", program="chrome").status
    # A mais recente já está minimizada.
    assert change("minimize", program="chrome").status
    assert desktop.sent == [("focus", TAB), ("minimize", TAB), ("minimize", OTHER_TAB)]


def test_closing_never_guesses(desktop):
    result = change("close", program="chrome")
    assert not result.status and "nothing was closed" in result.content
    assert not change("close", every=True).status
    assert not change("close").status
    assert desktop.sent == []

    assert change("close", program="chrome", title="youtube").status
    assert change("close", program="chrome", every=True).status
    assert desktop.sent[0] == ("close", OTHER_TAB)
    assert set(desktop.sent) == {("close", OTHER_TAB), ("close", TAB)}


def test_minimize_everything(desktop):
    desktop.done.add(("minimize", WORD))
    assert change("minimize", every=True).status
    assert desktop.sent == [("minimize", window) for window in WINDOWS[1:]]


def test_say_what_was_not_done(desktop):
    desktop.stubborn.add(TAB)
    result = change("close", program="chrome", every=True)
    assert not result.status
    assert "asking whether to save" in result.content
    assert "Done: ['YouTube - Google Chrome']" in result.content

    missing = change("focus", program="Excel")
    assert not missing.status and "conta.docx - Word" in missing.content


def test_the_real_windows_are_readable():
    result = asyncio.run(windows.list_windows())
    assert result.status and result.content["total"] >= 0
    assert all(w.program.casefold() != "ness" for w in windows.open_windows())


# Volume


@pytest.fixture
def speaker(monkeypatch):
    fake = SimpleNamespace(level=0.5, muted=True)

    def read(name):
        def get(_volume, pointer):
            pointer._obj.value = getattr(fake, name)

        return get

    monkeypatch.setattr(sound, "create_object", lambda *_: None)
    monkeypatch.setattr(sound, "_default_output", lambda *_: None)
    monkeypatch.setattr(sound, "_activate", lambda *_: None)
    monkeypatch.setattr(sound, "_get_level", read("level"))
    monkeypatch.setattr(sound, "_get_mute", read("muted"))
    monkeypatch.setattr(sound, "_set_level", lambda _v, x, _: setattr(fake, "level", x))
    monkeypatch.setattr(sound, "_set_mute", lambda _v, x, _: setattr(fake, "muted", x))
    return fake


@pytest.mark.parametrize(
    ("parameters", "level", "muted"),
    [
        ({}, 50, True),
        ({"level": 30}, 30, False),
        ({"level": 0}, 0, True),
        ({"change": 10}, 60, False),
        ({"change": -10}, 40, True),
        ({"change": 90}, 100, False),
        ({"change": -90}, 0, True),
        ({"muted": False}, 50, False),
        ({"level": 30, "muted": True}, 30, True),
    ],
)
def test_change_the_volume(speaker, parameters, level, muted):
    result = asyncio.run(sound.change_volume(**parameters))
    assert result.status and result.content == {"level": level, "muted": muted}


def test_a_computer_without_sound(speaker, monkeypatch):
    def fail(*_):
        raise OSError("not found")

    monkeypatch.setattr(sound, "_default_output", fail)
    result = asyncio.run(sound.change_volume(level=10))
    assert not result.status and "no sound output" in result.content


# Música


class Player:
    def __init__(self, program, state, accepts=True):
        self.source_app_user_model_id = program
        self.state, self.accepts, self.track = state, accepts, 1

    def get_playback_info(self):
        return SimpleNamespace(playback_status=self.state)

    async def try_get_media_properties_async(self):
        return SimpleNamespace(title=f"Faixa {self.track}", artist="")

    async def _set(self, name, value):
        if self.accepts:
            setattr(self, name, value)
        return self.accepts

    def try_play_async(self):
        return self._set("state", 4)

    def try_pause_async(self):
        return self._set("state", 5)

    def try_skip_next_async(self):
        return self._set("track", self.track + 1)

    def try_skip_previous_async(self):
        return self._set("track", self.track - 1)


@pytest.fixture
def players(monkeypatch):
    players = [Player("Spotify.exe", 4), Player("Chrome", 5)]

    async def find():
        return players

    monkeypatch.setattr(sound, "_find_players", find)
    return players


def music(command, program=""):
    result = asyncio.run(sound.control_music(command, program))
    return result.status, result.content


def test_control_what_is_playing(players):
    spotify, chrome = players
    _, now = music("status")
    assert now == {"program": "Spotify.exe", "state": "playing", "title": "Faixa 1"}
    assert music("next")[1]["title"] == "Faixa 2"
    assert music("previous")[1]["title"] == "Faixa 1"
    assert music("pause")[1]["state"] == "paused"
    assert music("play", "chrome")[1]["state"] == "playing"
    assert (spotify.state, chrome.state) == (5, 4)


def test_music_that_is_already_as_asked(players):
    players[0].accepts = False
    assert music("play") == music("status")


def test_music_that_cannot_change(players):
    players[0].accepts = False
    status, problem = music("next")
    assert not status and "did not accept" in problem
    status, problem = music("play", "Deezer")
    assert not status and "Spotify.exe" in problem
    players.clear()
    status, problem = music("play")
    assert not status and "Nothing is playing" in problem
