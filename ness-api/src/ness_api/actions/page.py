"""Baixa uma página da internet e tira o texto dela."""

import codecs
import logging
import re
import tempfile
import threading
import time
import zlib
from dataclasses import dataclass, field
from html.parser import HTMLParser
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request

from .documents import NoText, Unreadable, read_text
from .network import LocalAddress, is_local_address, is_web_address, open_url

logger = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024
MAX_PAGE_BYTES = 3 * 1024 * 1024
MAX_PDF_BYTES = 20 * 1024 * 1024
MAX_TEXT = 200_000
MAX_LINKS = 40
MAX_LINK_NAME = 100
DEADLINE_SECONDS = 45
# Com menos que isso, a parte principal deve ser outra.
SHORT_CONTENT = 400
# Uma lista só de links tão comprida é um menu, como o de idiomas da Wikipédia.
MENU_ITEMS = 30

_HIDDEN = {"iframe", "noscript", "object", "script", "style", "svg", "template"}
_AROUND = {"aside", "footer", "nav"}
_MAIN = {"article", "main"}
_BLOCKS = {
    *("address", "article", "aside", "blockquote", "br", "dd", "div", "dl", "dt"),
    *("fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4"),
    *("h5", "h6", "header", "hr", "li", "main", "nav", "ol", "p", "pre", "section"),
    *("table", "title", "tr", "ul"),
}
_STARTS = {"li": "- ", "h1": "# ", "h2": "## ", "h3": "### ", "td": " | ", "th": " | "}


class CannotRead(ValueError):
    """Não deu para ler a página. O texto é para o modelo."""


class Unreachable(CannotRead):
    """Não houve resposta, ou ela veio pela metade."""


class Stopped(Exception):
    """A pessoa parou a resposta."""


@dataclass
class Page:
    url: str
    title: str = ""
    text: str = ""
    links: list[dict[str, str]] = field(default_factory=list)


@dataclass
class _Piece:
    text: str
    is_main: bool
    is_around: bool
    link: str | None


class _Reader(HTMLParser):
    def __init__(self, url: str) -> None:
        super().__init__(convert_charrefs=True)
        self.base = url
        self.title = ""
        self.pieces: list[_Piece] = []
        self._open = dict.fromkeys((*_HIDDEN, *_AROUND, *_MAIN, "title", "pre"), 0)
        self._link: str | None = None

    def _inside(self, tags: set[str]) -> bool:
        return any(self._open[tag] for tag in tags)

    def _add(self, text: str) -> None:
        self.pieces.append(
            _Piece(text, self._inside(_MAIN), self._inside(_AROUND), self._link)
        )

    def handle_starttag(self, tag: str, attributes: list) -> None:
        values = dict(attributes)
        if tag == "base" and values.get("href"):
            self.base = self._join(values["href"]) or self.base
        if tag in _BLOCKS:
            self._add("\n")
        if tag in self._open:
            self._open[tag] += 1
        if start := _STARTS.get(tag):
            self._add(start)
        if tag == "a":
            self._link = self._join(values.get("href") or "")

    def handle_endtag(self, tag: str) -> None:
        if self._open.get(tag):
            self._open[tag] -= 1
        if tag in _BLOCKS:
            self._add("\n")
        if tag == "a":
            self._link = None

    def handle_startendtag(self, tag: str, attributes: list) -> None:
        # "<script/>" e parecidos não são fechados depois.
        if tag in _BLOCKS:
            self._add("\n")

    def handle_data(self, data: str) -> None:
        if self._inside(_HIDDEN):
            return
        if self._open["title"]:
            self.title += data
        elif self._open["pre"]:
            self._add(data)
        else:
            self._add(re.sub(r"\s+", " ", data))

    def _join(self, address: str) -> str | None:
        try:
            url = urljoin(self.base, address.strip())
        except ValueError:
            return None
        return url if is_web_address(url) else None

    def page(self, url: str) -> Page:
        # A parte principal; sem ela, tudo menos os menus; por último, tudo.
        content = _without_menus([p for p in self.pieces if not p.is_around])
        options = ([p for p in content if p.is_main], content, self.pieces)
        texts = [_tidy("".join(piece.text for piece in option)) for option in options]
        chosen = next(
            (n for n, text in enumerate(texts) if len(text) >= SHORT_CONTENT),
            max(range(len(texts)), key=lambda n: len(texts[n])),
        )
        return Page(
            url,
            " ".join(self.title.split()),
            texts[chosen],
            _links(options[chosen], url),
        )


def _without_menus(pieces: list[_Piece]) -> list[_Piece]:
    kept: list[_Piece] = []
    menu: list[_Piece] = []  # pode ser um menu, se for comprido
    items = 0
    line: list[_Piece] = []
    for piece in [*pieces, _Piece("\n", False, False, None)]:
        line.append(piece)
        if piece.text != "\n":
            continue
        words = [p for p in line if p.text.strip()]
        is_item = len(words) > 1 and words[0].text == "- "
        if is_item and all(p.link for p in words[1:]):
            items += 1
        elif words:  # uma linha vazia não separa a lista
            if items < MENU_ITEMS:
                kept += menu
            menu, items = [], 0
        (menu if items else kept).extend(line)
        line = []
    return kept + menu if items < MENU_ITEMS else kept


def _tidy(text: str) -> str:
    lines = (re.sub(r"[ \t\xa0]+", " ", line).strip(" |") for line in text.split("\n"))
    text = "\n".join(line for line in lines if line)
    # O texto de um título ou de um item pode estar em um bloco dentro dele.
    text = re.sub(r"(?m)^(#+|-)\n(?!#|-)", r"\1 ", text)
    return re.sub(r"(?m)^(#+|-)$\n?", "", text).strip()


def _links(pieces: list[_Piece], page: str) -> list[dict[str, str]]:
    names: dict[str, str] = {}
    for piece in pieces:
        if piece.link and piece.link.partition("#")[0] != page.partition("#")[0]:
            names[piece.link] = names.get(piece.link, "") + piece.text
    found = ((" ".join(name.split()), link) for link, name in names.items())
    return [
        {"text": name[:MAX_LINK_NAME], "url": link} for name, link in found if name
    ][:MAX_LINKS]


def _decode(data: bytes, charset: str | None) -> str:
    if charset is None:
        declared = re.search(rb"""charset=["']?([\w-]+)""", data[:4096])
        charset = declared[1].decode("ascii") if declared else None
    if charset:
        try:
            codecs.lookup(charset)
            return data.decode(charset, errors="replace")
        except LookupError:
            pass  # um nome que não existe
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def _receive(response, limit: int, cancelled: threading.Event) -> tuple[bytes, bool]:
    """O conteúdo até o limite, e se veio inteiro."""
    deadline = time.monotonic() + DEADLINE_SECONDS
    unzip = None
    if response.headers.get("Content-Encoding", "").casefold() == "gzip":
        unzip = zlib.decompressobj(31)  # há sites que comprimem sem ninguém pedir
    data = bytearray()
    while chunk := response.read(CHUNK_SIZE):
        if cancelled.is_set():
            raise Stopped
        if time.monotonic() > deadline:
            raise CannotRead("The site took too long to answer.")
        # O limite vale para o que sai: um arquivo pequeno pode encher a memória.
        room = limit + 1 - len(data)
        data += unzip.decompress(chunk, room) if unzip else chunk
        if len(data) > limit:
            return bytes(data[:limit]), False
    return bytes(data), True


def _read_pdf(data: bytes, cancelled: threading.Event) -> str:
    with tempfile.TemporaryDirectory(prefix="ness-") as folder:
        path = Path(folder) / "page.pdf"
        path.write_bytes(data)
        text = ""
        try:
            for part in read_text(path):
                if cancelled.is_set():
                    raise Stopped
                text += part
                if len(text) > MAX_TEXT:
                    break
        except NoText:
            pass
        except Unreadable as error:
            raise CannotRead(str(error)) from error
        return text.strip()


def fetch_page(url: str, cancelled: threading.Event) -> Page:
    """Tenta outra vez se a conexão cair, o que costuma ser passageiro."""
    try:
        return _fetch(url, cancelled)
    except Unreachable:
        logger.warning("Could not reach a page", exc_info=True)
        if cancelled.is_set():
            raise
        return _fetch(url, cancelled)


def _fetch(url: str, cancelled: threading.Event) -> Page:
    """Só chega à rede da pessoa se o próprio endereço já for de lá, e nesse caso a
    Ness pergunta antes."""
    # Vários sites recusam o agente padrão do Python.
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with open_url(request, public_only=not is_local_address(url)) as response:
            if not is_web_address(response.url):
                raise CannotRead("The address does not lead to a website.")
            kind = response.headers.get_content_type()
            # Muitos servidores mandam um PDF como "arquivo qualquer".
            if kind == "application/octet-stream" and urlsplit(
                response.url
            ).path.casefold().endswith(".pdf"):
                kind = "application/pdf"
            is_pdf = kind == "application/pdf"
            is_html = kind in ("text/html", "application/xhtml+xml")
            is_plain = kind.startswith("text/") or kind.endswith(("json", "xml"))
            if not (is_pdf or is_html or is_plain):
                raise CannotRead(
                    f"This address is a file ({kind}), not a page. Use download_file "
                    "if the user wants it."
                )
            limit = MAX_PDF_BYTES if is_pdf else MAX_PAGE_BYTES
            data, is_whole = _receive(response, limit, cancelled)
            final_url = response.url
            charset = response.headers.get_content_charset()
    except HTTPError as error:
        raise CannotRead(_explain_status(error.code)) from error
    except LocalAddress as error:
        raise CannotRead(f"{error}, so it was not read. Tell the user.") from error
    except (OSError, HTTPException, zlib.error) as error:
        if isinstance(error, TimeoutError) or isinstance(
            getattr(error, "reason", None), TimeoutError
        ):
            raise CannotRead("The site took too long to answer.") from error
        raise Unreachable(
            "The site could not be reached. The address may be wrong, or the site or "
            "the connection may be down."
        ) from error

    if is_pdf:
        if not is_whole:
            raise CannotRead("This PDF is too big. The user can download it.")
        return Page(final_url, text=_read_pdf(data, cancelled))
    text = _decode(data, charset)
    if not is_html:
        return Page(final_url, text=text[:MAX_TEXT].strip())
    reader = _Reader(final_url)
    reader.feed(text)
    page = reader.page(final_url)
    page.text = page.text[:MAX_TEXT]
    return page


def _explain_status(code: int) -> str:
    if code in (404, 410):
        return f"This page does not exist (error {code})."
    if code in (401, 402, 403, 407, 429, 451, 503):
        return (
            f"The site refused to be read by a program (error {code}). It may need a "
            "login. Use another source, or offer to open it in the browser."
        )
    return f"The site answered with an error ({code})."
