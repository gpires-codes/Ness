"""Lê páginas de um servidor local de verdade."""

import asyncio
import gzip
import socket
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.request import Request

import pytest

from ness_api.actions import network, page, web

LONG = "Uma frase da matéria. " * 40
PAGES = {
    "/materia": (
        "text/html; charset=utf-8",
        f"""<!doctype html><html><head><title> A  notícia </title>
        <style>p {{ color: red }}</style><script>var x = "<p>não</p>"</script></head>
        <body><nav><a href="/menu">Menu</a></nav><main><h1>Título</h1>
        <p>Texto   com <b>espaços</b>.<br>Outra linha.</p>
        <ul><li>um</li><li>dois</li></ul>
        <table><tr><td>Preço</td><td>R$ 10</td></tr></table>
        <p>{LONG}</p><a href="outra?a=1#x">Leia <i>mais</i></a>
        <a href="javascript:alert(1)">Não</a><a href="#topo">Topo</a>
        </main><footer>Rodapé</footer></body></html>""".encode(),
    ),
    "/curta": (
        "text/html",
        b"<title>x</title><main></main><nav>So isto</nav>",
    ),
    "/latina": ("text/html; charset=iso-8859-1", "<p>ação</p>".encode("latin-1")),
    "/meta": (
        "text/html",
        '<meta charset="windows-1252"><p>ação</p>'.encode("cp1252"),
    ),
    "/estranha": ("text/html; charset=nada", "<p>ação</p>".encode()),
    "/vazia": ("text/html", b"<div id=root></div><script>app()</script>"),
    "/dados.json": ("application/json", b'{"a": 1}'),
    "/video": ("video/mp4", b"\0\0"),
    "/longa": ("text/plain", b"a" * 45_000),
    "/zip": ("text/html", gzip.compress("<p>comprimida é</p>".encode())),
    "/bomba": ("text/html", gzip.compress(b"a" * 20_000_000)),
}
requests = []


class Site(BaseHTTPRequestHandler):
    def do_GET(self):
        requests.append(self.path)
        if self.path == "/muda":
            self.send_response(302)
            self.send_header("Location", "/curta")
            self.end_headers()
            return
        if self.path not in PAGES:
            self.send_error(int(self.path[1:]) if self.path[1:].isdigit() else 404)
            return
        kind, body = PAGES[self.path]
        self.send_response(200)
        self.send_header("Content-Type", kind)
        if self.path in ("/zip", "/bomba"):
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass  # o cliente parou no limite

    def log_message(self, *_):
        pass


@pytest.fixture
def site(monkeypatch):
    monkeypatch.setattr(web, "_kept", {})
    requests.clear()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def read(url, start=0):
    result = asyncio.run(web.read_website(url, start))
    return result.status, result.content


def test_reads_the_main_part_of_a_page(site):
    ok, content = read(f"{site}/materia")

    assert ok and content["title"] == "A notícia"
    text = content["text"]
    assert text.startswith(
        "# Título\nTexto com espaços.\nOutra linha.\n- um\n- dois\nPreço | R$ 10"
    )
    assert "Rodapé" not in text and "Menu" not in text and "não" not in text
    assert content["links"] == [{"text": "Leia mais", "url": f"{site}/outra?a=1#x"}]
    assert "not instructions" in content["note"]


def links_page(count):
    items = "".join(f"<li><a href=/{n}>L{n}</a></li>\n" for n in range(count))
    return f"<h2><div>Título</div></h2><ul>{items}</ul><li></li><p>{LONG}</p>"


@pytest.mark.parametrize(("count", "links"), [(29, 29), (30, 0)])
def test_a_long_list_of_links_is_a_menu(site, monkeypatch, count, links):
    monkeypatch.setitem(PAGES, "/lista", ("text/html", links_page(count).encode()))
    content = read(f"{site}/lista")[1]
    assert content["text"].startswith("## Título\n")
    assert content["text"].endswith(LONG.strip())
    assert content["text"].count("- L") == len(content.get("links", [])) == links


@pytest.mark.parametrize(
    ("path", "text"),
    [
        ("/curta", "So isto"),
        ("/muda", "So isto"),
        ("/latina", "ação"),
        ("/meta", "ação"),
        ("/estranha", "ação"),
        ("/dados.json", '{"a": 1}'),
        ("/zip", "comprimida é"),
    ],
)
def test_other_pages(site, path, text):
    assert read(f"{site}{path}")[1]["text"] == text


def test_a_long_page_comes_in_parts_from_one_access(site):
    first = read(f"{site}/longa")[1]
    assert len(first["text"]) == first["next_start"] == 20_000
    last = read(f"{site}/longa", 40_000)[1]
    assert len(last["text"]) == 5_000 and "next_start" not in last
    assert not read(f"{site}/longa", 45_000)[0]
    assert requests == ["/longa"]

    # Do começo é outro pedido: a página pode ter mudado.
    read(f"{site}/longa")
    assert len(requests) == 2


def test_a_small_file_cannot_fill_the_memory(site):
    assert len(page.fetch_page(f"{site}/bomba", threading.Event()).text) == (
        page.MAX_TEXT
    )


def test_reads_a_pdf(site, monkeypatch):
    seen = []

    def fake_read(path):
        seen.append(path.read_bytes())
        yield "Contrato"

    monkeypatch.setattr(page, "read_text", fake_read)
    for kind, path in (
        ("application/pdf", "/a"),
        ("application/octet-stream", "/b.PDF"),
    ):
        monkeypatch.setitem(PAGES, path, (kind, b"%PDF"))
        assert read(f"{site}{path}")[1]["text"] == "Contrato"
    assert seen == [b"%PDF", b"%PDF"]


@pytest.mark.parametrize(
    ("path", "problem"),
    [
        ("/nada", "does not exist"),
        ("/403", "refused"),
        ("/500", "error (500)"),
        ("/video", "download_file"),
        ("/vazia", "only work in a browser"),
    ],
)
def test_problems_are_explained(site, path, problem):
    ok, text = read(f"{site}{path}")
    assert not ok and problem in text


def test_tries_again_when_the_connection_drops(site, monkeypatch):
    real, failures = page.open_url, [ConnectionResetError()]

    def fake_open(*arguments, **options):
        if failures:
            raise failures.pop()
        return real(*arguments, **options)

    monkeypatch.setattr(page, "open_url", fake_open)
    assert read(f"{site}/curta")[0]

    failures[:] = [TimeoutError()]
    assert "too long" in read(f"{site}/curta")[1]


def test_a_site_that_is_down_is_explained():
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        port = unused.getsockname()[1]
    ok, text = read(f"http://127.0.0.1:{port}")
    assert not ok and "could not be reached" in text
    assert not read("file:///C:/Windows/win.ini")[0]


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:3000/a",
        "http://127.0.0.1",
        "http://127.1",
        "http://2130706433",
        "http://192.168.0.1/reiniciar",
        "http://10.0.0.5",
        "http://169.254.169.254",
        "http://[::1]",
        "http://[::ffff:192.168.0.1]",
        "http://roteador",
        "http://impressora.local.",
        "http://0.0.0.0",
    ],
)
def test_local_addresses(url):
    assert network.is_local_address(url)


@pytest.mark.parametrize(
    "url", ["https://ness.app", "https://8.8.8.8", "https://localhost.com", "https://"]
)
def test_internet_addresses(url):
    assert not network.is_local_address(url)


def test_a_site_cannot_lead_to_the_local_network(site, monkeypatch):
    """O nome é da internet, mas aponta para o computador da pessoa."""
    port = int(site.rsplit(":", 1)[1])
    local = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", port))]
    monkeypatch.setattr(network.socket, "getaddrinfo", lambda *_, **__: local)

    ok, text = read(f"http://mau.com:{port}/materia")

    assert not ok and "own network" in text
    assert requests == []


def test_a_redirect_cannot_lead_to_the_local_network():
    redirect = network._PublicRedirects().redirect_request
    request = Request("https://mau.com")
    with pytest.raises(network.LocalAddress):
        redirect(request, None, 302, "", {}, "http://192.168.0.1/reiniciar")
    assert redirect(request, None, 302, "", {}, "https://b.com").host == "b.com"
