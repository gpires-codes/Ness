"""Baixa um arquivo da internet para a pasta Downloads."""

import asyncio
import os
import re
import socket
import sys
import tempfile
import threading
import time
from http.client import HTTPConnection, HTTPResponse, HTTPSConnection
from itertools import chain, zip_longest
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPHandler, HTTPSHandler, Request, build_opener

from pydantic import Field

from .progress import report_progress
from .registry import ActionResult

CHUNK_SIZE = 64 * 1024
TIMEOUT_SECONDS = 30
# Para cada endereço do site: um que não responde não pode segurar os outros.
CONNECT_TIMEOUT_SECONDS = 5
MAX_NAME_LENGTH = 150


class DownloadCancelled(Exception):
    pass


class NotAFile(Exception):
    """O endereço é de uma página, e não de um arquivo."""


def is_web_address(url: str) -> bool:
    address = urlsplit(url)
    return address.scheme in ("http", "https") and bool(address.hostname)


async def download_file(
    url: Annotated[
        str, Field(description="Endereço direto do arquivo, começando com https://")
    ],
) -> ActionResult:
    """Baixa um arquivo para a pasta Downloads do usuário, sem abri-lo. A permissão é
    pedida automaticamente. Serve para qualquer arquivo, inclusive vídeo e música. Não
    recuse pelo endereço: tente. Se for uma página, e não um arquivo, nada é salvo e o
    resultado avisa."""
    if not is_web_address(url):
        return ActionResult(
            type="requires_response",
            status=False,
            content="Only http and https addresses can be downloaded.",
        )

    cancelled = threading.Event()
    try:
        path = await asyncio.to_thread(_download, url, downloads_folder(), cancelled)
    except NotAFile:
        return ActionResult(
            type="requires_response",
            status=False,
            content="This address is a web page, not a file, so nothing was saved. "
            "Videos and music inside a page cannot be downloaded.",
        )
    finally:
        # Cancelar a tarefa não para a thread; ela mesma confere este sinal.
        cancelled.set()
    return ActionResult(
        type="requires_response",
        status=True,
        content=f"Saved in the user's Downloads folder as {path.name!r}.",
    )


def downloads_folder() -> Path:
    """No Windows a pasta pode ter sido movida para outro disco."""
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            ) as key:
                value, _ = winreg.QueryValueEx(
                    key, "{374DE290-123F-4565-9164-39C4925E467B}"
                )
            return Path(os.path.expandvars(value))
        except OSError:
            pass  # nunca foi movida
    return Path.home() / "Downloads"


def _connect(
    address: tuple[str, int], timeout: float, source_address: Any = None
) -> socket.socket:
    """Alterna IPv4 e IPv6. O Python tentaria todos os IPv6 antes, e em uma rede em
    que eles não respondem a espera seria de minutos."""
    found = socket.getaddrinfo(*address, type=socket.SOCK_STREAM)
    ipv4 = [item for item in found if item[0] == socket.AF_INET]
    others = [item for item in found if item[0] != socket.AF_INET]
    options = [item for item in chain(*zip_longest(ipv4, others)) if item]

    deadline = time.monotonic() + timeout
    failure: OSError = TimeoutError("The site did not answer")
    for family, kind, protocol, _, target in options:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        connection = socket.socket(family, kind, protocol)
        try:
            connection.settimeout(min(CONNECT_TIMEOUT_SECONDS, remaining))
            if source_address:
                connection.bind(source_address)
            connection.connect(target)
            connection.settimeout(timeout)
            return connection
        except OSError as error:
            connection.close()
            failure = error
    raise failure


class _Http(HTTPHandler):
    def http_open(self, request: Request) -> HTTPResponse:
        return self.do_open(_connection_of(HTTPConnection), request)


class _Https(HTTPSHandler):
    def https_open(self, request: Request) -> HTTPResponse:
        return self.do_open(_connection_of(HTTPSConnection), request)


def _connection_of(kind: type[HTTPConnection]) -> Any:
    def create(host: str, **options: Any) -> HTTPConnection:
        connection = kind(host, **options)
        # O `http.client` não tem uma forma pública de trocar isto.
        connection._create_connection = _connect  # type: ignore[attr-defined]
        return connection

    return create


_opener = build_opener(_Http, _Https)


def _is_page(response: HTTPResponse) -> bool:
    """Um .html pedido pelo nome, ou que o site manda salvar, é um arquivo."""
    if response.headers.get_content_type() not in ("text/html", "application/xhtml+xml"):
        return False
    if response.headers.get_content_disposition() == "attachment":
        return False
    path = urlsplit(response.url).path.lower()
    return not path.endswith((".html", ".htm", ".xhtml"))


def _download(url: str, folder: Path, cancelled: threading.Event) -> Path:
    # Vários sites recusam o agente padrão do Python.
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with _opener.open(request, timeout=TIMEOUT_SECONDS) as response:
        # Um redirecionamento do urllib também pode levar a ftp:.
        if not is_web_address(response.url):
            raise ValueError("The address redirects to something that is not a website")
        if _is_page(response):
            raise NotAFile
        name = safe_name(
            response.headers.get_filename() or unquote(urlsplit(response.url).path)
        )
        total = response.length

        folder.mkdir(parents=True, exist_ok=True)
        descriptor, partial = tempfile.mkstemp(suffix=".part", dir=folder)
        try:
            received = 0
            with open(descriptor, "wb") as file:
                while chunk := response.read(CHUNK_SIZE):
                    if cancelled.is_set():
                        raise DownloadCancelled
                    file.write(chunk)
                    received += len(chunk)
                    if total:
                        report_progress(received / total)
            if total is not None and received != total:
                raise ConnectionError("The connection was closed before the end")
            _mark_as_downloaded(partial)
            if cancelled.is_set():
                raise DownloadCancelled
            return _move_to_free_name(Path(partial), folder / name)
        except BaseException:
            Path(partial).unlink(missing_ok=True)
            raise


def safe_name(suggested: str) -> str:
    """O nome vem do site: só a última parte vale, sem nada que mude a pasta."""
    name = re.split(r"[/\\]", suggested)[-1]
    name = "".join(c for c in name if c.isprintable() and c not in '<>:"|?*')
    stem, suffix = os.path.splitext(name.strip(" ."))
    name = stem[: MAX_NAME_LENGTH - len(suffix[:20])].rstrip(" .") + suffix[:20]
    if not name:
        return "download"
    # CON, NUL e parecidos são dispositivos no Windows.
    if sys.platform == "win32" and os.path.isreserved(name):
        return f"_{name}"
    return name


def _mark_as_downloaded(path: str) -> None:
    """Marca que os navegadores usam; com ela, o Windows avisa antes de executar."""
    if sys.platform != "win32":
        return
    try:
        with open(f"{path}:Zone.Identifier", "w", encoding="ascii") as stream:
            stream.write("[ZoneTransfer]\nZoneId=3\n")
    except OSError:
        pass  # discos FAT não têm essa marca


def _move_to_free_name(source: Path, target: Path) -> Path:
    """Nunca substitui um arquivo do usuário: usa "nome (1)", "nome (2)"..."""
    candidate, number = target, 0
    while True:
        if not candidate.exists():
            try:
                return source.rename(candidate)
            except FileExistsError:
                pass  # criado neste instante por outro programa
        number += 1
        candidate = target.with_name(f"{target.stem} ({number}){target.suffix}")
