"""Lê o texto de imagens com o reconhecimento do próprio Windows: não custa nada, e a
imagem não sai do computador.

Roda em outro processo. O componente do Windows pode derrubar o processo inteiro, e na
API isso levaria junto o chat e os lembretes.
"""

import asyncio
import ctypes
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

# Primeiro argumento do processo que lê a imagem; ver `__main__.py`.
SCAN_ARGUMENT = "--scan"
TIMEOUT_SECONDS = 60
IMAGE_SUFFIXES = {".bmp", ".gif", ".heic", ".jpeg", ".jpg", ".png", ".tif", ".tiff"}
# Suficiente para letra miúda em uma folha A4; mais que isso só demora.
LONGEST_SIDE = 3400


class CannotScan(Exception):
    """O Windows não conseguiu ler, ou não tem um idioma instalado para isso."""


def _scan(*arguments: str) -> str:
    if sys.platform != "win32":
        raise CannotScan("Only Windows can read images")
    # Empacotada, a API é o próprio executável; no desenvolvimento, é o Python.
    module = [] if getattr(sys, "frozen", False) else ["-m", "ness_api"]
    try:
        result = subprocess.run(
            [sys.executable, *module, SCAN_ARGUMENT, *arguments],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        raise CannotScan from error
    if result.returncode != 0:
        problem = result.stderr.decode(errors="replace").strip()
        raise CannotScan(f"Exit code {result.returncode}: {problem[-500:]}")
    return result.stdout.decode().strip()


def scan_image(path: Path) -> str:
    return _scan(str(path))


# Continuar um arquivo longo passa de novo pelas páginas do começo.
@lru_cache(maxsize=100)
def _cached_page(path: str, modified: int, number: int) -> str:
    return _scan(path, str(number))


def scan_pdf_page(path: Path, number: int) -> str:
    """`number` começa em 0."""
    return _cached_page(str(path), path.stat().st_mtime_ns, number)


def main(path: str, page: str | None = None) -> None:
    """O processo que lê: escreve o texto na saída."""
    work = _image(path) if page is None else _pdf_page(path, int(page))
    sys.stdout.buffer.write(asyncio.run(work).encode())
    sys.stdout.flush()
    # Com a leitura pronta, o componente do Windows cai ao ser descarregado, até com
    # `os._exit`. Assim ele não chega a ser.
    this_process = ctypes.c_void_p(-1)
    ctypes.windll.kernel32.TerminateProcess(this_process, 0)


async def _recognize(stream) -> str:
    from winrt.windows.graphics.imaging import (
        BitmapAlphaMode,
        BitmapDecoder,
        BitmapPixelFormat,
        BitmapTransform,
        ColorManagementMode,
        ExifOrientationMode,
    )
    from winrt.windows.media.ocr import OcrEngine

    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise CannotScan("Windows has no language installed to read images")
    decoder = await BitmapDecoder.create_async(stream)
    scale = min(1, LONGEST_SIDE / max(decoder.pixel_width, decoder.pixel_height))
    transform = BitmapTransform()
    transform.scaled_width = max(1, int(decoder.pixel_width * scale))
    transform.scaled_height = max(1, int(decoder.pixel_height * scale))
    bitmap = await decoder.get_software_bitmap_transformed_async(
        BitmapPixelFormat.BGRA8,
        BitmapAlphaMode.PREMULTIPLIED,
        transform,
        # Fotos de celular costumam estar deitadas, com um aviso para girar.
        ExifOrientationMode.RESPECT_EXIF_ORIENTATION,
        ColorManagementMode.DO_NOT_COLOR_MANAGE,
    )
    result = await engine.recognize_async(bitmap)
    return "\n".join(line.text for line in result.lines)


async def _image(path: str) -> str:
    from winrt.windows.storage import FileAccessMode, StorageFile

    file = await StorageFile.get_file_from_path_async(path)
    return await _recognize(await file.open_async(FileAccessMode.READ))


async def _pdf_page(path: str, number: int) -> str:
    from winrt.windows.data.pdf import PdfDocument, PdfPageRenderOptions
    from winrt.windows.storage import StorageFile
    from winrt.windows.storage.streams import InMemoryRandomAccessStream

    file = await StorageFile.get_file_from_path_async(path)
    document = await PdfDocument.load_from_file_async(file)
    page = document.get_page(number)
    scale = LONGEST_SIDE / max(page.size.width, page.size.height)
    options = PdfPageRenderOptions()
    options.destination_width = max(1, int(page.size.width * scale))
    options.destination_height = max(1, int(page.size.height * scale))
    stream = InMemoryRandomAccessStream()
    await page.render_to_stream_async(stream, options)
    return await _recognize(stream)
