"""Baixa de um servidor local de verdade, para uma pasta temporária."""

import asyncio
import socket
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ness_api.actions import download, network
from ness_api.actions.progress import progress_listener
from ness_api.core.downloads import Downloads

CONTENT = bytes(range(256)) * 1024  # 256 KB


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/missing":
            self.send_error(404)
            return
        self.send_response(200)
        if self.path.startswith("/page"):
            self.send_header("Content-Type", "text/html; charset=utf-8")
        if self.path == "/page-to-save":
            self.send_header("Content-Disposition", "attachment")
        if self.path == "/named":
            self.send_header(
                "Content-Disposition", 'attachment; filename="..\\\\..\\\\evil.txt"'
            )
        if self.path != "/unknown-size":
            extra = 10 if self.path in ("/cut", "/slow-cut") else 0
            self.send_header("Content-Length", str(len(CONTENT) + extra))
        self.end_headers()
        try:
            for start in range(0, len(CONTENT), 32 * 1024):
                self.wfile.write(CONTENT[start : start + 32 * 1024])
                if self.path.startswith("/slow"):
                    time.sleep(0.1)
        except OSError:
            pass  # o cliente desistiu

    def log_message(self, *_):
        pass


@pytest.fixture
def site(monkeypatch, tmp_path):
    monkeypatch.setattr(download, "downloads_folder", lambda: tmp_path)
    monkeypatch.setattr(download, "downloads", Downloads())
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def get(url):
    progress = []

    async def run():
        with progress_listener(progress.append):
            return await download.download_file(url)

    return asyncio.run(run()), progress


def test_downloads_the_file_with_progress(site, tmp_path):
    result, progress = get(f"{site}/meu%20arquivo.bin?x=1")

    assert result.status is True
    assert "meu arquivo.bin" in result.content
    assert [file.name for file in tmp_path.iterdir()] == ["meu arquivo.bin"]
    assert (tmp_path / "meu arquivo.bin").read_bytes() == CONTENT
    assert progress == sorted(progress) and progress[-1] == 1


def test_never_replaces_a_file(site, tmp_path):
    (tmp_path / "a.bin").write_text("meu")
    get(f"{site}/a.bin")
    get(f"{site}/a.bin")

    assert (tmp_path / "a.bin").read_text() == "meu"
    names = sorted(file.name for file in tmp_path.iterdir())
    assert names == ["a (1).bin", "a (2).bin", "a.bin"]


def test_the_site_cannot_choose_the_folder(site, tmp_path):
    get(f"{site}/named")

    assert [file.name for file in tmp_path.iterdir()] == ["evil.txt"]


def test_has_no_progress_when_the_size_is_unknown(site, tmp_path):
    result, progress = get(f"{site}/unknown-size")

    assert result.status is True and progress == []
    assert (tmp_path / "unknown-size").read_bytes() == CONTENT


@pytest.mark.parametrize("path", ["missing", "cut"])
def test_a_failed_download_leaves_nothing_behind(site, tmp_path, path):
    with pytest.raises(OSError):
        get(f"{site}/{path}")

    assert list(tmp_path.iterdir()) == []


def test_a_cancelled_download_leaves_nothing_behind(site, tmp_path):
    async def scenario():
        started = asyncio.Event()
        loop = asyncio.get_running_loop()
        with progress_listener(lambda _: loop.call_soon_threadsafe(started.set)):
            task = asyncio.create_task(download.download_file(f"{site}/slow"))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(scenario())  # espera a thread terminar
    assert list(tmp_path.iterdir()) == []


def in_background(site, monkeypatch, scenario, path="/slow.bin"):
    """Começa um download que passa para o segundo plano e continua com `scenario`."""
    monkeypatch.setattr(download, "QUICK_SECONDS", 0.05)

    async def run():
        result = await download.download_file(f"{site}{path}")
        assert result.status and result.continues and "background" in result.content
        (item,) = download.downloads.all()
        assert (item.state, item.name) == ("running", path[1:])
        return await scenario(item)

    return asyncio.run(run())


async def ended():
    async for items in download.downloads.watch():
        if all(item.state != "running" for item in items):
            return items


def test_a_big_download_leaves_the_conversation_free(site, tmp_path, monkeypatch):
    async def scenario(_):
        steps = set()
        async for (item,) in download.downloads.watch():
            if item.state != "running":
                return item, steps
            steps.add(item.progress)

    item, steps = in_background(site, monkeypatch, scenario)
    assert (item.state, item.progress) == ("done", None)
    assert len(steps) > 2
    assert [file.name for file in tmp_path.iterdir()] == ["slow.bin"]


def test_the_list_has_the_name_the_file_got(site, tmp_path, monkeypatch):
    (tmp_path / "slow.bin").write_text("meu")
    (item,) = in_background(site, monkeypatch, lambda _: ended())
    assert item.name == "slow (1).bin"


def test_cancelling_in_the_background_leaves_nothing(site, tmp_path, monkeypatch):
    async def scenario(item):
        return await download.cancel_download(item.id)

    assert in_background(site, monkeypatch, scenario).status is True
    assert list(tmp_path.iterdir()) == []
    assert download.downloads.all() == []
    assert asyncio.run(download.cancel_download("x")).status is False


def test_the_list_says_why_it_failed(site, tmp_path, monkeypatch):
    async def scenario(_):
        await ended()
        return (await download.list_downloads()).content

    ((item),) = in_background(site, monkeypatch, scenario, "/slow-cut")
    assert item["state"] == "failed" and "closed" in item["error"]
    assert list(tmp_path.iterdir()) == []


def test_waits_when_the_request_needs_the_file(site, tmp_path, monkeypatch):
    monkeypatch.setattr(download, "QUICK_SECONDS", 0.05)
    result = asyncio.run(download.download_file(f"{site}/slow", wait=True))

    assert "Saved" in result.content and not result.continues
    assert download.downloads.all() == []


def test_does_not_start_too_many(site, tmp_path, monkeypatch):
    monkeypatch.setattr(download, "MAX_RUNNING", 1)

    async def scenario(item):
        refused = await download.download_file(f"{site}/a.bin")
        download.downloads.remove(item.id)
        return refused

    assert in_background(site, monkeypatch, scenario).status is False
    assert list(tmp_path.iterdir()) == []


def test_marks_what_comes_from_an_anonymous_conversation(site, monkeypatch):
    async def scenario(item):
        return item.is_private

    for is_private in (True, False):
        download.use_private_downloads(is_private)
        monkeypatch.setattr(download, "downloads", Downloads())
        assert in_background(site, monkeypatch, scenario) is is_private


@pytest.mark.skipif(sys.platform != "win32", reason="marca do Windows")
def test_windows_knows_the_file_came_from_the_internet(site, tmp_path):
    get(f"{site}/a.exe")

    with open(f"{tmp_path / 'a.exe'}:Zone.Identifier") as stream:
        assert "ZoneId=3" in stream.read()


def test_does_not_save_a_page_as_if_it_were_the_file(site, tmp_path):
    result, _ = get(f"{site}/page?v=1")

    assert result.status is False
    assert "web page" in result.content
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("path", ["page.html", "page-to-save"])
def test_saves_a_page_that_is_a_file(site, tmp_path, path):
    result, _ = get(f"{site}/{path}")

    assert result.status is True
    assert [file.name for file in tmp_path.iterdir()] == [path]


def test_an_address_that_does_not_answer_does_not_hold_the_others(monkeypatch):
    ipv4 = [(socket.AF_INET, 1, 6, "", (f"4.{n}", 443)) for n in range(2)]
    ipv6 = [(socket.AF_INET6, 1, 6, "", (f"6.{n}", 443, 0, 0)) for n in range(3)]
    tried = []

    class FakeSocket:
        def __init__(self, *_):
            self.timeouts = []

        def settimeout(self, seconds):
            self.timeouts.append(seconds)

        def connect(self, target):
            tried.append(target[0])
            if target[0] != "4.1":
                raise TimeoutError

        def close(self):
            pass

    monkeypatch.setattr(network.socket, "getaddrinfo", lambda *_, **__: ipv6 + ipv4)
    monkeypatch.setattr(network.socket, "socket", FakeSocket)
    connection = network.connect(("example.com", 443), 30)

    assert tried == ["4.0", "6.0", "4.1"]
    # Curto para conectar; depois vale o prazo da leitura.
    assert connection.timeouts == [network.CONNECT_TIMEOUT_SECONDS, 30]


def test_gives_up_when_no_address_answers(monkeypatch):
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
    monkeypatch.setattr(network, "CONNECT_TIMEOUT_SECONDS", 0.2)
    with pytest.raises(OSError):
        network.connect(("127.0.0.1", port), 1)


def test_downloads_only_web_addresses(tmp_path):
    result, _ = get("file:///C:/Windows/win.ini")
    assert result.status is False


@pytest.mark.parametrize(
    ("suggested", "expected"),
    [
        ("/pasta/a.zip", "a.zip"),
        ("a:b?.txt. ", "ab.txt"),
        ("a\u202etxt.exe", "atxt.exe"),
        ("..", "download"),
        ("", "download"),
        ("x" * 300 + ".zip", "x" * 146 + ".zip"),
    ],
)
def test_safe_name(suggested, expected):
    assert download.safe_name(suggested) == expected


@pytest.mark.skipif(sys.platform != "win32", reason="nomes do Windows")
def test_safe_name_avoids_windows_devices():
    assert download.safe_name("nul.txt") == "_nul.txt"
