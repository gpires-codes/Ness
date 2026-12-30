import asyncio
from types import SimpleNamespace

import pytest
from starlette.testclient import TestClient

from ness_api.core import media
from ness_api.main import app

HEADERS = {"Authorization": "Bearer test-token"}


class Source:
    """Guarda quem escuta cada aviso, como os objetos do Windows."""

    def __init__(self):
        self.listeners = {}

    def __getattr__(self, name):
        if name.startswith("add_"):

            def add(listener):
                token = object()
                self.listeners[token] = listener
                return token

            return add
        if name.startswith("remove_"):
            return self.listeners.pop
        raise AttributeError(name)

    def notify(self):
        for listener in list(self.listeners.values()):
            listener(self, None)


class Player(Source):
    def __init__(self, app_id, title="Música", status=4, accepts=True):
        super().__init__()
        self.source_app_user_model_id = app_id
        self.title, self.status, self.accepts = title, status, accepts
        self.commands = []

    def get_playback_info(self):
        controls = SimpleNamespace(is_next_enabled=True, is_previous_enabled=False)
        return SimpleNamespace(playback_status=self.status, controls=controls)

    async def try_get_media_properties_async(self):
        return SimpleNamespace(title=self.title, artist="Artista", thumbnail=None)

    async def _command(self, name):
        self.commands.append(name)
        return self.accepts

    def try_play_async(self):
        return self._command("play")

    def try_pause_async(self):
        return self._command("pause")

    def try_skip_next_async(self):
        return self._command("next")

    def try_skip_previous_async(self):
        return self._command("previous")


class Manager(Source):
    def __init__(self, *players):
        super().__init__()
        self.players = list(players)

    def get_sessions(self):
        return self.players

    def get_current_session(self):
        return self.players[0] if self.players else None


@pytest.fixture
def use(monkeypatch):
    monkeypatch.setattr(media, "_program_names", lambda: {"Spotify!App": "Spotify"})
    monkeypatch.setattr(media, "_SETTLE_SECONDS", 0)

    def use(*players):
        manager = Manager(*players)

        async def find():
            return manager

        monkeypatch.setattr(media, "_manager", find)
        return manager

    return use


def follow(*steps):
    """Roda cada passo e devolve o que foi avisado depois dele, ou None se nada."""

    async def run():
        received = []
        watching = media.watch_media()
        try:
            received.append(await anext(watching))
            for step in steps:
                following = asyncio.ensure_future(anext(watching))
                await asyncio.sleep(0.01)
                step()
                done, _ = await asyncio.wait([following], timeout=0.3)
                received.append(following.result() if done else "nothing")
                if not done:
                    following.cancel()
                    await asyncio.wait([following])
                    break
        finally:
            await watching.aclose()
        return received

    return asyncio.run(run())


def test_says_what_plays_and_each_change(use):
    player = Player("Spotify!App")
    manager = use(player)

    def change(**values):
        def step():
            vars(player).update(values)
            player.notify()

        return step

    first, second, paused, gone = follow(
        change(title="Outra"),
        change(status=5),
        lambda: (manager.players.clear(), manager.notify()),
    )
    assert first == media.Media(
        id="Spotify!App",
        program="Spotify",
        state="playing",
        title="Música",
        artist="Artista",
        cover=None,
        can_skip=True,
        can_go_back=False,
    )
    assert second.title == "Outra"
    assert paused.state == "paused"
    assert gone is None
    # Ninguém mais ouve: nada pode continuar ligado.
    assert not manager.listeners and not player.listeners


def test_repeats_nothing(use):
    player = Player("Spotify!App")
    use(player)
    assert follow(player.notify)[1] == "nothing"


def test_what_plays_comes_before_what_is_paused(use):
    paused, playing = Player("a.exe", status=5), Player(r"C:\Jogos\b.exe")
    manager = use(paused, playing, Player("c.exe", status=3))
    first, second = follow(lambda: (manager.players.pop(1), manager.notify()))
    assert (first.program, first.state) == ("b", "playing")
    assert (second.program, second.state) == ("a", "paused")


def test_between_two_songs_it_stays_as_it_was(use):
    player = Player("Spotify!App", status=5)
    use(player)

    def skip():
        player.status, player.title = 2, "Outra"
        player.notify()

    assert [item.state for item in follow(skip)] == ["paused", "paused"]


def test_a_computer_that_does_not_say(monkeypatch):
    async def fail():
        raise OSError

    monkeypatch.setattr(media, "_manager", fail)
    assert follow() == [None]


def test_controls_only_the_program_shown(use, monkeypatch):
    shown, other = Player("Spotify!App"), Player("b.exe", accepts=False)
    use(other, shown)
    monkeypatch.setattr(app.state, "token", "test-token", raising=False)
    client = TestClient(app)

    def send(command, app_id, headers=HEADERS):
        body = {"id": app_id}
        return client.post(f"/media/{command}", json=body, headers=headers).status_code

    assert send("pause", "Spotify!App") == 204
    assert send("next", "Spotify!App") == 204
    assert (shown.commands, other.commands) == (["pause", "next"], [])
    assert send("play", "b.exe") == 409
    assert send("play", "closed.exe") == 409
    assert send("explode", "Spotify!App") == 422
    assert send("play", "Spotify!App", headers={}) == 401
