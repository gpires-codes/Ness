"""Baixa um arquivo da internet para a pasta Downloads."""

import asyncio
import os
import re
import sys
import tempfile
import threading
from pathlib import Path
from typing import Annotated
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

from pydantic import Field

from .progress import report_progress
from .registry import ActionResult

CHUNK_SIZE = 64 * 1024
TIMEOUT_SECONDS = 30
MAX_NAME_LENGTH = 150


class DownloadCancelled(Exception):
    pass


def is_web_address(url: str) -> bool:
    address = urlsplit(url)
    return address.scheme in ("http", "https") and bool(address.hostname)


async def download_file(
    url: Annotated[
        str, Field(description="Endereço direto do arquivo, começando com https://")
    ],
) -> ActionResult:
    """Baixa um arquivo para a pasta Downloads do usuário, sem abri-lo. A permissão é
    pedida automaticamente."""
    if not is_web_address(url):
        return ActionResult(
            type="requires_response",
            status=False,
            content="Only http and https addresses can be downloaded.",
        )

    cancelled = threading.Event()
    try:
        path = await asyncio.to_thread(_download, url, downloads_folder(), cancelled)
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


def _download(url: str, folder: Path, cancelled: threading.Event) -> Path:
    # Vários sites recusam o agente padrão do Python.
    request = Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        # Um redirecionamento do urllib também pode levar a ftp:.
        if not is_web_address(response.url):
            raise ValueError("The address redirects to something that is not a website")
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
