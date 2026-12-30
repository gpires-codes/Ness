import asyncio
import os
import subprocess
import sys
import threading
import zipfile

import pytest
from pypdf import PageObject, PdfWriter

from ness_api.actions import documents, files, folders, scan


@pytest.fixture
def home(monkeypatch, tmp_path):
    """Uma pasta de usuário de mentira. As pastas proibidas de verdade incluem a
    temporária, onde os testes rodam."""
    home = tmp_path / "ana"
    (home / "Downloads").mkdir(parents=True)
    (home / "Documents").mkdir()
    monkeypatch.setattr(folders, "home", lambda: home)
    monkeypatch.setattr(files, "home", lambda: home)
    monkeypatch.setattr(
        folders, "known_folder", lambda name: home / folders._FOLDERS[name][1]
    )
    for name in ("APPDATA", "LOCALAPPDATA", "NESS_DATA_DIR"):
        monkeypatch.delenv(name, raising=False)
    return home


@pytest.fixture(autouse=True)
def pages(monkeypatch):
    """O que o Windows leria na imagem de cada página."""
    pages = {}
    monkeypatch.setattr(
        documents, "scan_pdf_page", lambda _path, number: pages.get(number, "")
    )
    return pages


def run(action, *arguments, **options):
    result = asyncio.run(action(*arguments, **options))
    assert result.type == "requires_response"
    return result.status, result.content


def write(path, content="texto", age=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content if isinstance(content, bytes) else content.encode())
    os.utime(path, (1_700_000_000 - age, 1_700_000_000 - age))


def paths(items):
    return [item["path"].replace("\\", "/") for item in items]


def test_find_matches_every_word_without_accents_and_the_newest_first(home):
    write(home / "Downloads/Relatório final.PDF", age=10)
    write(home / "Documents/trabalho/relatorio-final-2.pdf")
    write(home / "Documents/relatorio.txt")

    ok, content = run(files.find_files, "relatorio pdf")

    assert ok
    assert paths(content["found"]) == [
        "Documents/trabalho/relatorio-final-2.pdf",
        "Downloads/Relatório final.PDF",
    ]
    assert content["total"] == 2
    assert "incomplete" not in content


def test_find_skips_what_ness_cannot_reach(home):
    for place in (
        "AppData/Roaming/nota.txt",
        ".ssh/nota",
        "projeto/node_modules/nota.js",
        "Documents/nota.kdbx",
        "Documents/nota.txt",
    ):
        write(home / place)

    _, content = run(files.find_files, "nota")

    assert paths(content["found"]) == ["Documents/nota.txt"]


def test_find_says_when_it_did_not_finish(home, monkeypatch):
    write(home / "nota.txt")
    monkeypatch.setattr(files, "SEARCH_SECONDS", -1)

    _, content = run(files.find_files, "nota")

    assert "incomplete" in content


def test_list_shows_the_newest_first(home):
    write(home / "Downloads/velho.txt", "abc", age=10)
    write(home / "Downloads/novo.txt")
    write(home / "Downloads/.oculto")

    _, content = run(files.list_folder, "downloads")

    assert paths(content["items"]) == ["Downloads/novo.txt", "Downloads/velho.txt"]
    assert content["items"][1]["bytes"] == 3
    assert content["total"] == 2


@pytest.mark.parametrize(
    "path",
    [
        "~/AppData/Local/x.txt",
        "Downloads/../AppData/x.txt",
        "~/.ssh/config",
        "Documents/.env",
        "Documents/banco.kdbx",
        "Documents/servidor.PEM",
        "//servidor/pasta/x.txt",
        "\\\\servidor\\pasta\\x.txt",
        "\\\\?\\C:\\x.txt",
        "x.txt",
        "",
        "Documents/a\0.txt",
    ],
)
def test_forbidden_paths_are_refused(home, path):
    for place in ("AppData/x.txt", "Documents/.env", "Documents/banco.kdbx"):
        write(home / place, "segredo")

    ok, content = run(files.read_file, path)

    assert not ok
    assert "segredo" not in content


@pytest.mark.skipif(sys.platform != "win32", reason="regras do Windows")
@pytest.mark.parametrize(
    "path",
    ["C:/Windows/win.ini", "c:\\WINDOWS\\win.ini", "Documents/a.txt:b", "Documents/NUL"],
)
def test_forbidden_windows_paths_are_refused(home, path):
    write(home / "Documents/a.txt")

    ok, _ = run(files.read_file, path)

    assert not ok


@pytest.mark.skipif(sys.platform != "win32", reason="junções são do Windows")
def test_a_junction_does_not_lead_to_a_forbidden_folder(home):
    write(home / "AppData/segredo.txt", "segredo")
    link = home / "Documents/atalho"
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(home / "AppData")],
        check=True,
        capture_output=True,
    )

    assert run(files.read_file, "Documents/atalho/segredo.txt")[0] is False
    assert run(files.list_folder, "Documents/atalho")[0] is False
    assert run(files.find_files, "segredo")[1]["total"] == 0


@pytest.mark.parametrize(
    ("content", "text"),
    [
        ("maçã".encode(), "maçã"),
        ("maçã".encode("utf-8-sig"), "maçã"),
        ("maçã".encode("utf-16"), "maçã"),
        ("maçã".encode("cp1252"), "maçã"),
        # Uma letra cortada no fim da amostra não muda a codificação.
        (("a" * 8191 + "ção").encode(), "a" * 8191 + "ção"),
        (b"", ""),
    ],
)
def test_read_finds_the_encoding(home, content, text):
    write(home / "Documents/a.txt", content)

    ok, result = run(files.read_file, "Documentos/a.txt")

    assert ok
    assert result["text"] == text
    assert paths([result]) == ["Documents/a.txt"]


def test_a_long_file_is_read_in_parts(home):
    text = "".join(str(number % 10) for number in range(150_000))
    write(home / "Documents/a.txt", text)

    parts, start = [], 0
    while start is not None:
        ok, result = run(files.read_file, "Documents/a.txt", start=start)
        assert ok and len(result["text"]) <= files.PAGE_LENGTH
        parts.append(result["text"])
        start = result.get("next_start")

    assert "".join(parts) == text
    assert run(files.read_file, "Documents/a.txt", start=150_000)[0] is False


def test_a_file_with_the_exact_size_of_a_part_has_no_next(home):
    write(home / "Documents/a.txt", "a" * files.PAGE_LENGTH)

    assert "next_start" not in run(files.read_file, "Documents/a.txt")[1]


def word_file(path, body, **options):
    space = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(
            "word/document.xml",
            f'<w:document xmlns:w="{space}"><w:body>{body}</w:body></w:document>',
        )


def test_read_word(home):
    word_file(
        home / "Documents/a.docx",
        "<w:p><w:r><w:t>Olá, </w:t></w:r><w:r><w:t>Ana</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Nome</w:t><w:tab/><w:t>Valor</w:t></w:r></w:p>",
    )

    assert run(files.read_file, "Documents/a.docx")[1]["text"] == (
        "Olá, Ana\nNome\tValor\n"
    )


def pdf_with_text(*texts, rotation=0):
    """Cada texto é o próprio texto, na linha do meio, ou `(x, y, texto)`."""
    stream = "\n".join(
        "BT /F1 12 Tf {} {} Td ({}) Tj ET".format(
            *((20, 100, text) if isinstance(text, str) else text)
        )
        for text in texts
    ).encode("cp1252")
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R"
        b"/Rotate %d/Resources<</Font<</F1 5 0 R>>>>>>" % rotation,
        b"<</Length %d>>stream\n%s\nendstream" % (len(stream), stream),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>",
    ]
    data, offsets = b"%PDF-1.4\n", []
    for number, body in enumerate(objects, 1):
        offsets.append(len(data))
        data += b"%d 0 obj%s endobj\n" % (number, body)
    table = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    return data + (
        b"xref\n0 6\n0000000000 65535 f \n%strailer<</Size 6/Root 1 0 R>>\n"
        b"startxref\n%d\n%%%%EOF" % (table, len(data))
    )


def test_read_pdf(home):
    write(home / "Documents/a.pdf", pdf_with_text("Total: 42"))

    assert run(files.read_file, "Documents/a.pdf")[1]["text"].strip() == "Total: 42"


LOOSE_NOT = [(20, 100, "Atesto que"), (120, 100, "existe registro"), (85, 100, "NÃO")]


def test_a_loose_word_is_read_in_its_place(home):
    """Um atestado com o "NÃO" escrito à parte foi lido como o contrário do que diz."""
    write(home / "Documents/a.pdf", pdf_with_text(*LOOSE_NOT))

    text = run(files.read_file, "Documents/a.pdf")[1]["text"]

    assert " ".join(text.split()) == "Atesto que NÃO existe registro"


def test_a_page_that_may_be_out_of_order_says_so(home, monkeypatch):
    write(home / "Documents/girada.pdf", pdf_with_text(*LOOSE_NOT, rotation=90))
    write(home / "Documents/a.pdf", pdf_with_text(*LOOSE_NOT))
    girada = run(files.read_file, "Documents/girada.pdf")[1]["text"]
    assert girada.startswith(documents.OUT_OF_ORDER) and "NÃO" in girada

    plain = PageObject.extract_text
    for placed in ("Atesto que existe registro", ZeroDivisionError()):

        def extract(page, placed=placed, **options):
            if not options:
                return plain(page)
            if isinstance(placed, Exception):
                raise placed
            return placed

        monkeypatch.setattr(PageObject, "extract_text", extract)
        text = run(files.read_file, "Documents/a.pdf")[1]["text"]
        assert text.startswith(documents.OUT_OF_ORDER) and "NÃO" in text


def test_the_warning_does_not_hide_a_scanned_page(home, pages):
    write(home / "Documents/a.pdf", pdf_with_text("Total: 42", rotation=90))
    pages[0] = "Contrato " * 5

    text = run(files.read_file, "Documents/a.pdf")[1]["text"]

    assert "Contrato" in text and documents.OUT_OF_ORDER not in text


def test_a_photo_without_text_is_not_a_failure(home, monkeypatch):
    blank_pdf(home / "Documents/foto.pdf")
    write(home / "Documents/foto.jpg", b"\0")
    monkeypatch.setattr(documents, "scan_image", lambda _path: "")

    for name in ("foto.pdf", "foto.jpg"):
        ok, content = run(files.read_file, f"Documents/{name}")
        assert ok and "just a photo" in content["note"]
        assert "text" not in content


def blank_pdf(path, pages=1):
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(100, 100)
    writer.write(path)


def test_a_scanned_page_is_read_from_its_image(home, pages):
    blank_pdf(home / "Documents/a.pdf", pages=2)
    pages[1] = "Contrato"

    text = run(files.read_file, "Documents/a.pdf")[1]["text"]

    assert text == f"\n{documents.SCANNED}\nContrato\n"


@pytest.mark.parametrize(
    ("scanned", "uses_image"), [("Tota1: 42 .", False), ("Contrato " * 20, True)]
)
def test_the_image_replaces_only_a_text_much_shorter(home, pages, scanned, uses_image):
    """Um carimbo em texto sobre uma página escaneada não pode esconder o resto."""
    write(home / "Documents/a.pdf", pdf_with_text("Total: 42"))
    pages[0] = scanned

    text = run(files.read_file, "Documents/a.pdf")[1]["text"]

    assert (scanned in text) is uses_image
    assert ("Total: 42" in text) is not uses_image


def test_a_page_that_cannot_be_scanned_keeps_its_text(home, monkeypatch):
    def fail(_path, _number):
        raise scan.CannotScan

    monkeypatch.setattr(documents, "scan_pdf_page", fail)
    write(home / "Documents/a.pdf", pdf_with_text("Total: 42"))
    blank_pdf(home / "Documents/b.pdf")

    assert run(files.read_file, "Documents/a.pdf")[1]["text"].strip() == "Total: 42"
    assert "no text" in run(files.read_file, "Documents/b.pdf")[1]


def test_read_an_image(home, monkeypatch):
    write(home / "Documents/foto.JPG", b"\0")
    monkeypatch.setattr(documents, "scan_image", lambda _path: "RG 123")
    assert run(files.read_file, "Documents/foto.JPG")[1]["text"] == (
        f"{documents.SCANNED}\nRG 123"
    )


@pytest.mark.skipif(sys.platform != "win32", reason="usa o leitor do Windows")
def test_windows_reads_an_image_in_another_process(tmp_path):
    path = tmp_path / "ação.pdf"
    path.write_bytes(pdf_with_text("Contrato"))
    broken = tmp_path / "quebrada.png"
    broken.write_bytes(b"nada")

    assert scan.scan_pdf_page(path, 0) == "Contrato"
    with pytest.raises(scan.CannotScan):
        scan.scan_image(broken)


def test_unreadable_files_are_explained(home):
    folder = home / "Documents"
    write(folder / "video.mp4", b"\0\0")
    write(folder / "foto.png", b"\x89PNG\0\0")
    write(folder / "quebrado.pdf", b"nada")
    write(folder / "quebrado.docx", b"nada")
    locked = PdfWriter()
    locked.add_blank_page(100, 100)
    locked.encrypt("senha", algorithm="RC4-128")
    locked.write(folder / "senha.pdf")

    for name, reason in {
        "video.mp4": "not a text file",
        "foto.png": "could not read this image",
        "quebrado.pdf": "damaged",
        "quebrado.docx": "damaged",
        "senha.pdf": "password",
        "nada.txt": "does not exist",
    }.items():
        ok, problem = run(files.read_file, f"Documents/{name}")
        assert not ok
        assert reason in problem, name
    assert "list_folder" in run(files.read_file, "Documents")[1]
    assert "read_file" in run(files.list_folder, "Documents/foto.png")[1]


def test_a_stopped_search_ends(home):
    cancelled = threading.Event()
    cancelled.set()
    write(home / "nota.txt")

    assert files._search("nota", None, cancelled)["total"] == 0
