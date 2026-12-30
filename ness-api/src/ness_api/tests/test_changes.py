import asyncio
import os
import subprocess
import sys
import threading
import time

import pytest

from ness_api.actions import changes, trash
from ness_api.actions.progress import progress_listener
from ness_api.core import file_changes as store

pytestmark = pytest.mark.skipif(
    sys.platform != "win32", reason="mover sem substituir e a Lixeira são do Windows"
)


@pytest.fixture(autouse=True)
def history(monkeypatch):
    history = store.FileChanges()
    monkeypatch.setattr(changes, "file_changes", history)
    return history


@pytest.fixture(autouse=True)
def recycle_bin(monkeypatch, tmp_path):
    """Uma Lixeira de mentira: a de verdade é a da pessoa."""
    folder = tmp_path / "bin"
    folder.mkdir()

    def fake_trash(path):
        if path.stem == "grande":
            raise trash.CannotTrash
        trashed = folder / f"$R{len(list(folder.iterdir()))}{path.suffix}"
        return path.rename(trashed)

    monkeypatch.setattr(changes, "trash", fake_trash)
    return folder


def run(action, *arguments, **options):
    result = asyncio.run(action(*arguments, **options))
    assert result.type == "requires_response"
    return result.status, result.content


def undo(count=1):
    return run(changes.undo_file_changes, count)


def write(home, *names):
    for name in names:
        path = home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name, "utf-8")


def tree(folder):
    """Tudo o que há na pasta, e o que cada arquivo diz."""
    return {
        path.relative_to(folder).as_posix(): path.read_text("utf-8")
        if path.is_file()
        else None
        for path in folder.rglob("*")
    }


def test_create_a_folder_and_the_missing_ones(home):
    assert run(changes.create_folder, "Documents/Contas/2026")[0]
    assert (home / "Documents/Contas/2026").is_dir()

    ok, content = run(changes.create_folder, "Documents/Contas")
    assert ok and "already existed" in content

    assert undo()[0]
    assert tree(home / "Documents") == {}


def test_undo_keeps_a_created_folder_that_is_in_use(home):
    run(changes.create_folder, "Documents/Contas")
    write(home, "Documents/Contas/a.txt")

    ok, problem = undo()

    assert not ok and "not empty" in problem
    assert (home / "Documents/Contas/a.txt").exists()


def test_move_and_undo(home):
    write(home, "Downloads/a.txt", "Downloads/fotos/b.txt")
    before = tree(home)

    ok, content = run(
        changes.move_files, ["Downloads/a.txt", "Downloads/fotos"], "Documents"
    )

    assert ok and content == {"moved": 2, "to": "Documents"}
    assert tree(home / "Documents") == {
        "a.txt": "Downloads/a.txt",
        "fotos": None,
        "fotos/b.txt": "Downloads/fotos/b.txt",
    }
    assert undo()[0]
    assert tree(home) == before


def test_what_is_inside_another_item_goes_with_it(home):
    write(home, "Downloads/fotos/b.txt")

    ok, content = run(
        changes.move_files,
        ["Downloads/fotos/b.txt", "Downloads/fotos", "downloads/FOTOS"],
        "Documents",
    )

    assert ok and content["moved"] == 1
    assert (home / "Documents/fotos/b.txt").exists()


def test_nothing_moves_if_one_of_them_cannot(home):
    write(home, "Downloads/a.txt", "Downloads/b.txt", "Documents/b.txt")
    write(home, "Downloads/x/c.txt", "Downloads/y/c.txt")
    before = tree(home)

    for paths, folder, reason in (
        (["Downloads/a.txt", "Downloads/b.txt"], "Documents", "already exists"),
        (["Downloads/a.txt", "Downloads/nada.txt"], "Documents", "does not exist"),
        (["Downloads/x/c.txt", "Downloads/y/c.txt"], "Documents", "same name"),
        (["Downloads/a.txt"], "Downloads", "already in this folder"),
        (["Downloads/x"], "Downloads/x", "into itself"),
        (["Downloads/a.txt"], "Documents/nova", "create_folder"),
        (["Downloads/a.txt"], "Documents/b.txt", "is a file"),
    ):
        ok, problem = run(changes.move_files, paths, folder)
        assert not ok and reason in problem, reason
        assert tree(home) == before


def test_replace_sends_the_old_file_to_the_recycle_bin(home, recycle_bin):
    write(home, "Downloads/b.txt", "Documents/b.txt")
    before = tree(home)

    assert run(changes.move_files, ["Downloads/b.txt"], "Documents", replace=True)[0]
    assert tree(home / "Documents") == {"b.txt": "Downloads/b.txt"}
    assert set(tree(recycle_bin).values()) == {"Documents/b.txt"}

    assert undo()[0]
    assert tree(home) == before


def test_a_folder_is_never_replaced(home):
    write(
        home, "Downloads/x/a.txt", "Documents/x/b.txt", "Downloads/y", "Documents/y/c"
    )
    before = tree(home)

    for item in ("Downloads/x", "Downloads/y"):
        ok, problem = run(changes.move_files, [item], "Documents", replace=True)
        assert not ok and "folders are never" in problem
    assert tree(home) == before


def test_a_file_in_use_does_not_lose_the_one_it_would_replace(home):
    write(home, "Downloads/a.txt", "Downloads/b.txt", "Documents/b.txt")

    with (home / "Downloads/b.txt").open():
        ok, problem = run(
            changes.move_files,
            ["Downloads/b.txt", "Downloads/a.txt"],
            "Documents",
            replace=True,
        )

    assert not ok and "1 of 2" in problem and "open in another program" in problem
    assert tree(home / "Documents") == {
        "a.txt": "Downloads/a.txt",
        "b.txt": "Documents/b.txt",
    }
    assert undo()[0]
    assert (home / "Downloads/a.txt").exists()


def test_rename(home):
    write(home, "Downloads/a.pdf", "Downloads/b.pdf")
    before = tree(home)

    # Sem a extensão, o Windows não saberia abrir.
    assert run(changes.rename_file, "Downloads/a.pdf", "conta de luz")[0]
    assert (home / "Downloads/conta de luz.pdf").exists()
    assert run(changes.rename_file, "Downloads/conta de luz.pdf", "Conta de Luz.pdf")[0]
    assert "Conta de Luz.pdf" in os.listdir(home / "Downloads")
    ok, problem = run(changes.rename_file, "Downloads/Conta de Luz.pdf", "b.pdf")
    assert not ok and "already exists" in problem

    assert undo(2)[0]
    assert tree(home) == before
    assert "a.pdf" in os.listdir(home / "Downloads")


@pytest.mark.parametrize(
    "name",
    ["", " ", "..", "a/b.txt", "..\\b.txt", "a:b", "a?", "a.", "a\nb", "CON", ".env"],
)
def test_a_bad_name_is_refused(home, name):
    write(home, "Downloads/a.txt")
    before = tree(home)

    assert not run(changes.rename_file, "Downloads/a.txt", name)[0]
    assert tree(home) == before


def test_the_recycle_bin_and_back(home):
    write(home, "Downloads/a.txt", "Downloads/fotos/b.txt")
    before = tree(home)

    ok, content = run(
        changes.move_to_recycle_bin, ["Downloads/a.txt", "Downloads/fotos"]
    )

    assert ok and content == {"in_recycle_bin": 2}
    assert tree(home / "Downloads") == {}
    assert undo()[0]
    assert tree(home) == before


def test_what_does_not_fit_in_the_recycle_bin_stays(home):
    write(home, "Downloads/grande.iso", "Downloads/a.txt")

    ok, problem = run(
        changes.move_to_recycle_bin, ["Downloads/grande.iso", "Downloads/a.txt"]
    )

    assert not ok and "never deletes forever" in problem
    assert set(tree(home / "Downloads")) == {"grande.iso"}


@pytest.mark.parametrize(
    "path", ["~", "Downloads", "~/..", "C:/", "~/AppData/x.txt", "Documents/.ssh"]
)
def test_the_main_folders_stay_in_their_place(home, path):
    write(home, "AppData/x.txt", "Documents/.ssh/id")
    before = tree(home)

    assert not run(changes.move_to_recycle_bin, [path])[0]
    assert not run(changes.move_files, [path], "Documents")[0]
    assert not run(changes.rename_file, path, "outro")[0]
    assert tree(home) == before


def test_nothing_goes_to_a_forbidden_folder(home):
    write(home, "AppData/x.txt", "Downloads/a.txt")
    before = tree(home)

    assert not run(changes.move_files, ["Downloads/a.txt"], "~/AppData")[0]
    assert not run(changes.create_folder, "~/AppData/nova")[0]
    assert not run(changes.create_folder, "Documents/.config/nova")[0]
    assert tree(home) == before


def test_a_link_is_not_changed_nor_where_it_leads(home):
    write(home, "Documents/a.txt")
    link = home / "Downloads/atalho"
    subprocess.run(
        ["cmd", "/c", "mklink", "/J", link, home / "Documents"],
        check=True,
        capture_output=True,
    )

    ok, problem = run(changes.move_to_recycle_bin, ["Downloads/atalho"])

    assert not ok and "link" in problem
    assert link.is_junction() and (home / "Documents/a.txt").exists()


def test_undo_goes_back_one_change_at_a_time(home):
    write(home, "Downloads/a.txt")
    before = tree(home)
    run(changes.create_folder, "Documents/Contas")
    run(changes.move_files, ["Downloads/a.txt"], "Documents/Contas")
    run(changes.rename_file, "Documents/Contas/a.txt", "b.txt")

    ok, content = undo()
    assert ok and content["older_changes_left"] == 2
    assert (home / "Documents/Contas/a.txt").exists()

    assert undo(10)[0]
    assert tree(home) == before
    assert "no change" in undo()[1]


def test_undo_never_replaces_what_came_later(home):
    write(home, "Downloads/a.txt")
    run(changes.move_files, ["Downloads/a.txt"], "Documents")
    (home / "Downloads/a.txt").write_text("outro")

    ok, problem = undo()

    assert not ok and "already an item" in problem
    assert (home / "Downloads/a.txt").read_text() == "outro"
    assert (home / "Documents/a.txt").exists()


def test_undo_can_be_tried_again_when_a_file_was_open(home):
    write(home, "Downloads/b.txt", "Documents/b.txt")
    before = tree(home)
    run(changes.move_files, ["Downloads/b.txt"], "Documents", replace=True)

    with (home / "Documents/b.txt").open():
        ok, problem = undo()
    assert not ok and "open in another program" in problem

    assert undo()[0]
    assert tree(home) == before


def test_the_changes_survive_a_restart(home, history, tmp_path):
    write(home, "Downloads/a.txt")
    path = tmp_path / "data" / "file_changes.json"
    history.load(path)
    run(changes.move_files, ["Downloads/a.txt"], "Documents")

    history.load(path)
    assert undo()[0]
    assert (home / "Downloads/a.txt").exists()

    history.load(path)
    assert not undo()[0]
    path.write_text("[{")
    history.load(path)
    assert len(history) == 0
    assert list(path.parent.glob("file_changes.corrupt-*.json"))


def test_stopping_in_the_middle_can_be_undone(home, monkeypatch):
    names = [f"Downloads/{number}.txt" for number in range(5)]
    write(home, *names)
    before = tree(home)
    real, moved = changes._move, threading.Event()

    def slow(source, target, cancelled):
        real(source, target, cancelled)
        moved.set()
        cancelled.wait(5)

    monkeypatch.setattr(changes, "_move", slow)

    async def stop():
        task = asyncio.create_task(changes.move_files(names, "Documents"))
        await asyncio.to_thread(moved.wait, 5)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(stop())
    with changes._lock:  # a thread já terminou
        assert len(tree(home / "Documents")) == 1
    monkeypatch.setattr(changes, "_move", real)
    assert undo()[0]
    assert tree(home) == before


def test_many_items_show_the_progress(home):
    names = [f"Downloads/{number}.txt" for number in range(4)]
    write(home, *names)
    seen = []

    with progress_listener(seen.append):
        run(changes.move_files, names, "Documents")

    assert seen == [0.25, 0.5, 0.75, 1]


@pytest.fixture
def other_disk(monkeypatch):
    """Só trocar o nome na mesma pasta funciona, como entre dois discos."""
    real = os.rename

    def rename(source, target):
        if os.path.dirname(source) != os.path.dirname(target):
            raise OSError(None, "outro disco", str(source), 17)
        real(source, target)

    monkeypatch.setattr(changes.os, "rename", rename)


def test_move_to_another_disk(home, other_disk):
    write(home, "Downloads/a.txt", "Downloads/fotos/x/b.txt")
    os.chmod(home / "Downloads/fotos/x/b.txt", 0o444)
    before = tree(home)

    ok, _ = run(changes.move_files, ["Downloads/a.txt", "Downloads/fotos"], "Documents")

    assert ok
    assert tree(home / "Downloads") == {}
    assert (home / "Documents/fotos/x/b.txt").exists()
    assert undo()[0]
    assert tree(home) == before


def test_a_move_to_another_disk_that_fails_leaves_everything(home, other_disk):
    write(home, "Downloads/a.txt", "Downloads/fotos/b.txt", "Downloads/fotos/c.txt")
    before = tree(home)

    with (home / "Downloads/a.txt").open(), (home / "Downloads/fotos/b.txt").open():
        ok, _ = run(
            changes.move_files, ["Downloads/a.txt", "Downloads/fotos"], "Documents"
        )

    assert not ok
    assert tree(home) == before


def test_stopping_a_copy_leaves_everything(home, other_disk):
    write(home, "Downloads/fotos/b.txt", "Downloads/fotos/c.txt")
    before = tree(home)
    stopped = threading.Event()
    stopped.set()

    with pytest.raises(changes._Stopped):
        changes._move(home / "Downloads/fotos", home / "Documents/fotos", stopped)

    assert tree(home) == before


def test_the_real_recycle_bin(tmp_path):
    path = tmp_path / f"ação {time.time_ns()}.txt"
    path.write_text("oi")

    trashed = trash.trash(path)
    assert trashed is not None and trashed.exists() and not path.exists()
    trash.restore(trashed, path)
    assert path.read_text() == "oi" and not trashed.exists()

    with path.open(), pytest.raises(OSError) as error:
        trash.trash(path)
    assert "open in another program" in changes._explain(error.value)
    with pytest.raises(FileNotFoundError):
        trash.trash(tmp_path / "nada.txt")
    assert path.exists()
