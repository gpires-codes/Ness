"""Baixa um arquivo da internet para a pasta Downloads."""

import asyncio
import logging
import os
import re
import sys
import tempfile
import threading
from contextvars import ContextVar
from http.client import HTTPResponse
from pathlib import Path
from typing import Annotated
from urllib.parse import unquote, urlsplit
from urllib.request import Request

from pydantic import Field

from ness_api.core.downloads import PARTIAL_PREFIX, PARTIAL_SUFFIX, downloads

from .folders import known_folder
from .network import is_web_address, open_url
from .progress import report_progress
from .registry import ActionResult, JSONValue

logger = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024
MAX_NAME_LENGTH = 150
# Um arquivo pequeno termina antes disso, e a resposta já conta com ele.
QUICK_SECONDS = 3
# A conversa fica livre, então a Ness poderia começar quantos quisesse.
MAX_RUNNING = 5

_is_private: ContextVar[bool] = ContextVar("is_private_download", default=False)


def use_private_downloads(is_private: bool) -> None:
    """Vale para os downloads desta resposta; ver `Download.is_private`."""
    _is_private.set(is_private)


class DownloadCancelled(Exception):
    pass


class NotAFile(Exception):
    """O endereço é de uma página, e não de um arquivo."""


def _answer(
    content: JSONValue, ok: bool = True, continues: bool = False
) -> ActionResult:
    return ActionResult("requires_response", ok, content, continues)


class _Job:
    """Um download em outra thread. Criado, acompanhado e cancelado na do servidor."""

    def __init__(self, url: str) -> None:
        self._loop = asyncio.get_running_loop()
        self._cancelled = threading.Event()
        # O site respondeu com um arquivo, ou nada deu certo.
        self._begun = asyncio.Event()
        self._partial: Path | None = None
        self._progress: float | None = None
        self._percent = -1
        # O da lista de downloads, se ele já passou para o segundo plano.
        self._id: str | None = None
        self.name = ""
        self.task = asyncio.create_task(
            asyncio.to_thread(_download, url, downloads_folder(), self)
        )
        self.task.add_done_callback(self._on_end)
        _jobs.add(self)

    async def wait(self, seconds: float | None) -> bool:
        """Espera começar e, depois, até `seconds`. Diz se já terminou."""
        await self._begun.wait()
        await asyncio.wait({self.task}, timeout=seconds)
        return self.task.done()

    def cancel(self) -> None:
        # Cancelar a tarefa não para a thread; ela mesma confere este sinal.
        self._cancelled.set()

    def leave_in_background(self) -> None:
        self._id = downloads.add(
            self.name, self._progress, self.cancel, _is_private.get()
        )

    def check(self) -> None:
        """Da thread do download, como os dois abaixo."""
        if self._cancelled.is_set():
            raise DownloadCancelled

    def tell_begin(self, name: str, partial: Path) -> None:
        self._loop.call_soon_threadsafe(self._on_begin, name, partial)

    def tell_progress(self, fraction: float) -> None:
        # Para a resposta, enquanto ela espera.
        report_progress(fraction)
        percent = int(fraction * 100)
        if percent != self._percent:
            self._percent = percent
            self._loop.call_soon_threadsafe(self._on_progress, fraction)

    def _on_begin(self, name: str, partial: Path) -> None:
        self.name, self._partial = name, partial
        downloads.add_partial(partial)
        self._begun.set()

    def _on_progress(self, fraction: float) -> None:
        self._progress = fraction
        if self._id:
            downloads.advance(self._id, fraction)

    def _on_end(self, task: asyncio.Task[Path]) -> None:
        _jobs.discard(self)
        self._begun.set()
        if self._partial:
            downloads.remove_partial(self._partial)
        if task.cancelled():
            return  # a API está fechando
        error = task.exception()
        if self._id is None:
            return  # quem espera vê o erro
        if error is None:
            downloads.finish(self._id, task.result().name)
        elif not isinstance(error, DownloadCancelled):
            logger.error("A download failed", exc_info=error)
            downloads.fail(self._id, str(error))


_jobs: set[_Job] = set()


async def download_file(
    url: Annotated[
        str, Field(description="Endereço direto do arquivo, começando com https://")
    ],
    wait: Annotated[
        bool,
        Field(
            description="Use true só se o pedido continua com o arquivo pronto, como "
            "ler, abrir ou mover. Com false, um arquivo grande baixa em segundo plano"
        ),
    ] = False,
) -> ActionResult:
    """Baixa um arquivo para a pasta Downloads do usuário, sem abri-lo. Serve para
    qualquer arquivo, inclusive vídeo e música. Não recuse pelo endereço: tente. Se for
    uma página, e não um arquivo, nada é salvo e o resultado avisa."""
    if not is_web_address(url):
        return _answer("Only http and https addresses can be downloaded.", ok=False)
    if len(_jobs) >= MAX_RUNNING:
        return _answer(
            f"{MAX_RUNNING} downloads are already running. Tell the user to wait for "
            "one of them or to cancel it.",
            ok=False,
        )

    job = _Job(url)
    try:
        has_ended = await job.wait(None if wait else QUICK_SECONDS)
    except asyncio.CancelledError:
        job.cancel()
        raise
    if not has_ended:
        job.leave_in_background()
        return _answer(
            f"The download of {job.name!r} started and continues in the background. "
            "Do not wait for it or check it now: the app shows the progress and tells "
            "the user when it ends. Later, list_downloads says how it went.",
            continues=True,
        )
    try:
        path = job.task.result()
    except NotAFile:
        return _answer(
            "This address is a web page, not a file, so nothing was saved. "
            "Videos and music inside a page cannot be downloaded.",
            ok=False,
        )
    return _answer(f"Saved in the user's Downloads folder as {path.name!r}.")


async def list_downloads() -> ActionResult:
    """Lista os downloads em segundo plano, com o id, o nome e a situação de cada um:
    running, done (na pasta Downloads) ou failed."""
    return _answer(
        [
            item.model_dump(
                exclude={"is_private"}, exclude_none=True, exclude_defaults=True
            )
            | {"state": item.state}
            for item in downloads.all()
        ]
    )


async def cancel_download(
    download_id: Annotated[str, Field(description="O id devolvido por list_downloads")],
) -> ActionResult:
    """Cancela um download em segundo plano. Um arquivo já baixado continua lá.

    Se não souber o id, chame list_downloads antes.
    """
    if not downloads.remove(download_id):
        return _answer(
            "No download has this id. Call list_downloads to find it.", ok=False
        )
    return _answer("The download is not running anymore.")


def downloads_folder() -> Path:
    return known_folder("Downloads")


def _is_page(response: HTTPResponse) -> bool:
    """Um .html pedido pelo nome, ou que o site manda salvar, é um arquivo."""
    if response.headers.get_content_type() not in (
        "text/html",
        "application/xhtml+xml",
    ):
        return False
    if response.headers.get_content_disposition() == "attachment":
        return False
    path = urlsplit(response.url).path.lower()
    return not path.endswith((".html", ".htm", ".xhtml"))


def _download(url: str, folder: Path, job: _Job) -> Path:
    # Vários sites recusam o agente padrão do Python.
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with open_url(request) as response:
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
        descriptor, partial = tempfile.mkstemp(
            prefix=PARTIAL_PREFIX, suffix=PARTIAL_SUFFIX, dir=folder
        )
        try:
            job.tell_begin(name, Path(partial))
            received = 0
            with open(descriptor, "wb") as file:
                while chunk := response.read(CHUNK_SIZE):
                    job.check()
                    file.write(chunk)
                    received += len(chunk)
                    if total:
                        job.tell_progress(received / total)
            if total is not None and received != total:
                raise ConnectionError("The connection was closed before the end")
            _mark_as_downloaded(partial)
            job.check()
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
