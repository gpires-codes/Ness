"""Tira o texto de um arquivo, aos poucos: um arquivo grande não precisa ser lido
inteiro para mostrar o começo."""

import codecs
import logging
import re
import zipfile
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from typing import TYPE_CHECKING
from xml.etree import ElementTree

from .scan import IMAGE_SUFFIXES, CannotScan, scan_image, scan_pdf_page

if TYPE_CHECKING:
    from pypdf import PageObject

logger = logging.getLogger(__name__)

SAMPLE_SIZE = 8 * 1024
CHUNK_LENGTH = 64 * 1024
# Com menos que isso, a página pode ser uma imagem com só um carimbo ou uma
# assinatura digital em texto.
SHORT_PAGE = 200
SCANNED = "[Read from an image: letters and numbers may be wrong]"
OUT_OF_ORDER = (
    "[Words of this page may be out of place, even a 'not'. Do not state what a "
    "sentence says if a loose word could change it]"
)
MAX_BYTES = 100 * 1024 * 1024
_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class Unreadable(ValueError):
    """Não dá para tirar texto deste arquivo. O motivo é para o modelo."""


class NoText(Exception):
    """A leitura deu certo, e não há texto: costuma ser só uma foto."""


def read_text(path: Path) -> Iterator[str]:
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise Unreadable("The file is too big to be read.")
    match path.suffix.casefold():
        case ".pdf":
            return _pdf(path)
        case ".docx":
            return _word(path)
        case suffix if suffix in IMAGE_SUFFIXES:
            return _picture(path)
    return _plain(path)


def _encoding(sample: bytes) -> str:
    if sample.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    if b"\0" in sample:
        raise Unreadable(
            "This is not a text file. Only text, PDF, Word (.docx) and image files can be read."
        )
    try:
        # Sem `final`: a amostra pode acabar no meio de uma letra.
        codecs.getincrementaldecoder("utf-8")().decode(sample)
    except UnicodeDecodeError:
        return "cp1252"  # o antigo padrão do Windows
    return "utf-8-sig"


def _plain(path: Path) -> Iterator[str]:
    with path.open("rb") as file:
        encoding = _encoding(file.read(SAMPLE_SIZE))
    with path.open(encoding=encoding, errors="replace") as file:
        while chunk := file.read(CHUNK_LENGTH):
            yield chunk


def _picture(path: Path) -> Iterator[str]:
    try:
        text = scan_image(path)
    except CannotScan as error:
        logger.warning("Could not scan an image", exc_info=True)
        raise Unreadable("Windows could not read this image.") from error
    if not text:
        raise NoText
    yield f"{SCANNED}\n{text}"


def _page_text(page: "PageObject") -> tuple[str, bool]:
    """O texto, e se ele está na ordem em que aparece na página. A ordem de dentro do arquivo pode ser
    outra: um "NÃO" escrito à parte ia parar longe da frase, que passava a dizer o
    contrário."""
    text = page.extract_text().strip()
    if not text:
        return "", True
    # Em uma página girada, a posição não diz a ordem.
    if not page.rotation:
        try:
            placed = page.extract_text(
                extraction_mode="layout",
                layout_mode_space_vertically=False,
                layout_mode_strip_rotated=False,
            )
        except Exception:  # noqa: BLE001 - a leitura comum já deu certo
            logger.warning("Could not place the text of a PDF page", exc_info=True)
        else:
            # Esse modo não vê algumas partes, como carimbos e campos preenchidos.
            if not Counter("".join(text.split())) - Counter("".join(placed.split())):
                # Um espaço largo separa colunas; mais que isso só gasta tokens.
                return re.sub(r" {4,}", "   ", placed).strip(), True
    return text, False


def _pdf(path: Path) -> Iterator[str]:
    # Só ao usar: carregar isto atrasaria a abertura da API.
    from pypdf import PdfReader
    from pypdf.errors import DependencyError, PyPdfError

    found = failed = False
    try:
        with path.open("rb") as file:
            reader = PdfReader(file)
            # Muitos PDFs só limitam a impressão e abrem com a senha vazia.
            if reader.is_encrypted and not reader.decrypt(""):
                raise Unreadable("This PDF is protected by a password.")
            for number, page in enumerate(reader.pages):
                text, in_order = _page_text(page)
                if len(text) < SHORT_PAGE:
                    try:
                        scanned = scan_pdf_page(path, number)
                    except CannotScan:
                        logger.warning("Could not scan a PDF page", exc_info=True)
                        failed = True
                    else:
                        # Só com bem mais texto: o comum não tem erros de leitura.
                        if len(scanned) > 2 * len(text):
                            text, in_order = f"{SCANNED}\n{scanned}", True
                found = found or bool(text)
                if not in_order:
                    text = f"{OUT_OF_ORDER}\n{text}"
                yield f"{text}\n"
    except DependencyError as error:
        raise Unreadable("This PDF is protected and cannot be read.") from error
    except PyPdfError as error:
        logger.warning("Could not read a PDF", exc_info=True)
        raise Unreadable("This PDF is damaged and cannot be read.") from error
    if not found and failed:
        raise Unreadable("This PDF has no text, and Windows could not read its images.")
    if not found:
        raise NoText


def _word(path: Path) -> Iterator[str]:
    try:
        with zipfile.ZipFile(path) as archive:
            info = archive.getinfo("word/document.xml")
            # Um arquivo pequeno pode se expandir até encher a memória.
            if info.file_size > MAX_BYTES:
                raise Unreadable("The file is too big to be read.")
            line = ""
            with archive.open(info) as document:
                for _, element in ElementTree.iterparse(document):
                    if element.tag == f"{_WORD}t":
                        line += element.text or ""
                    elif element.tag == f"{_WORD}tab":
                        line += "\t"
                    elif element.tag == f"{_WORD}br":
                        line += "\n"
                    elif element.tag == f"{_WORD}p":
                        yield f"{line}\n"
                        line = ""
                    element.clear()
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as error:
        raise Unreadable("This Word file is damaged or protected.") from error
