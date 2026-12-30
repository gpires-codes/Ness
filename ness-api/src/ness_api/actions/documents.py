"""Tira o texto de um arquivo, aos poucos: um arquivo grande não precisa ser lido
inteiro para mostrar o começo."""

import codecs
import logging
import zipfile
from collections.abc import Iterator
from pathlib import Path
from xml.etree import ElementTree

logger = logging.getLogger(__name__)

SAMPLE_SIZE = 8 * 1024
CHUNK_LENGTH = 64 * 1024
MAX_BYTES = 100 * 1024 * 1024
_WORD = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class Unreadable(ValueError):
    """Não dá para tirar texto deste arquivo. O motivo é para o modelo."""


def read_text(path: Path) -> Iterator[str]:
    size = path.stat().st_size
    if size > MAX_BYTES:
        raise Unreadable("The file is too big to be read.")
    match path.suffix.casefold():
        case ".pdf":
            return _pdf(path)
        case ".docx":
            return _word(path)
    return _plain(path)


def _encoding(sample: bytes) -> str:
    if sample.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return "utf-16"
    if b"\0" in sample:
        raise Unreadable(
            "This is not a text file. Only text, PDF and Word (.docx) files can be read."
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


def _pdf(path: Path) -> Iterator[str]:
    # Só ao usar: carregar isto atrasaria a abertura da API.
    from pypdf import PdfReader
    from pypdf.errors import DependencyError, PyPdfError

    found = False
    try:
        with path.open("rb") as file:
            reader = PdfReader(file)
            # Muitos PDFs só limitam a impressão e abrem com a senha vazia.
            if reader.is_encrypted and not reader.decrypt(""):
                raise Unreadable("This PDF is protected by a password.")
            for page in reader.pages:
                text = page.extract_text()
                found = found or bool(text.strip())
                yield f"{text}\n"
    except DependencyError as error:
        raise Unreadable("This PDF is protected and cannot be read.") from error
    except PyPdfError as error:
        logger.warning("Could not read a PDF", exc_info=True)
        raise Unreadable("This PDF is damaged and cannot be read.") from error
    if not found:
        raise Unreadable("This PDF has no text: its pages are probably images.")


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
