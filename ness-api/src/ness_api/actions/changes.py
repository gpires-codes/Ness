"""Cria, move, renomeia e manda para a Lixeira os arquivos do usuário, e desfaz.

Nada aqui apaga de vez, nem substitui sem que a chamada diga isso.
"""

import logging
import os
import re
import shutil
import stat
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4

from pydantic import Field

from ness_api.core.file_changes import Step, file_changes

from .files import FilePath, FolderPath, in_thread
from .folders import (
    Blocked,
    NotDone,
    check,
    check_movable,
    find_item,
    find_path,
    show_path,
)
from .progress import report_progress
from .registry import ActionResult
from .trash import CannotTrash, restore, trash

logger = logging.getLogger(__name__)

MAX_ITEMS = 200
MAX_REPORTED = 20
_NOT_SAME_DISK = 17
_NOT_EMPTY = 145
# ERROR_SHARING_VIOLATION, ERROR_LOCK_VIOLATION e o equivalente da Lixeira.
_IN_USE = {32, 33, -2144927705}

# Duas conversas não podem mexer nos arquivos, nem na lista de mudanças, juntas.
_lock = threading.Lock()

ItemPaths = Annotated[
    list[FilePath],
    Field(
        min_length=1,
        max_length=MAX_ITEMS,
        description="Arquivos ou pastas. Mande todos na mesma chamada.",
    ),
]
Replace = Annotated[
    bool,
    Field(
        description="Se já existir um arquivo com o mesmo nome, mandá-lo para a "
        "Lixeira e pôr este no lugar. Só use true se o usuário pediu para substituir."
    ),
]


class _Stopped(Exception):
    """A pessoa parou a resposta no meio."""


def _is_in_use(error: OSError) -> bool:
    return getattr(error, "winerror", None) in _IN_USE


def _explain(error: OSError) -> str:
    if isinstance(error, CannotTrash):
        return (
            "it cannot go to the Recycle Bin (too big, or its drive has none), and "
            "Ness never deletes forever"
        )
    if _is_in_use(error):
        return "it is open in another program"
    if getattr(error, "winerror", None) == _NOT_EMPTY:
        return "the folder is not empty"
    if isinstance(error, FileNotFoundError):
        return "it does not exist"
    if isinstance(error, FileExistsError):
        return "there is already an item with this name there"
    if isinstance(error, PermissionError):
        return "Windows did not allow it; something in it may be open in a program"
    return error.strerror or str(error)


def _listed(problems: list[str]) -> str:
    shown = "; ".join(problems[:MAX_REPORTED])
    more = len(problems) - MAX_REPORTED
    return f"{shown}; and {more} more" if more > 0 else shown


def _same(one: Path, other: Path) -> bool:
    return os.path.normcase(one) == os.path.normcase(other)


def _find_items(paths: list[str]) -> list[Path]:
    """Os itens, sem repetir. O que está dentro de outro da lista já vai com ele."""
    items: dict[str, Path] = {}
    problems = []
    for text in paths:
        try:
            item = find_item(text)
            check_movable(item)
        except (Blocked, FileNotFoundError) as error:
            reason = _explain(error) if isinstance(error, OSError) else str(error)
            problems.append(f"{text!r}: {reason}")
        else:
            items[os.path.normcase(item)] = item
    if problems:
        raise NotDone(f"Nothing was changed. {_listed(problems)}")
    return [
        item
        for item in items.values()
        if not any(os.path.normcase(parent) in items for parent in item.parents)
    ]


def _check_target(source: Path, target: Path, replace: bool) -> None:
    """Se dá para pôr o item ali. O motivo de não dar é para o modelo."""
    check(target)
    if not os.path.lexists(target) or _same(source, target):
        return
    if target.is_dir() or target.is_symlink() or target.is_junction():
        raise NotDone(
            "a folder with this name already exists there, and folders are never "
            "replaced"
        )
    if source.is_dir():
        raise NotDone("a file with this name already exists there")
    if not replace:
        raise NotDone(
            "a file with this name already exists there. Ask the user whether to "
            "replace it or use another name"
        )


def _check_name(name: str) -> None:
    if (
        not name.strip(" .")
        or name != name.rstrip(" .")
        or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
    ):
        raise NotDone(f"{name!r} is not a valid name on Windows.")


def _remove(path: Path) -> None:
    """Só para as cópias que a própria Ness fez."""

    def allow_and_retry(function: Callable, name: str, _error: BaseException) -> None:
        # O Windows não apaga um item somente leitura.
        os.chmod(name, stat.S_IWRITE)
        function(name)

    if path.is_dir():
        shutil.rmtree(path, onexc=allow_and_retry)
    elif path.exists():
        os.chmod(path, stat.S_IWRITE)
        path.unlink()


def _move(source: Path, target: Path, cancelled: threading.Event) -> None:
    try:
        os.rename(source, target)  # no Windows, nunca substitui
        return
    except OSError as error:
        if getattr(error, "winerror", None) != _NOT_SAME_DISK:
            raise

    # Para outro disco: copia ao lado, com outro nome, e só no fim tira o original.
    def copy(origin: str, destination: str) -> str:
        if cancelled.is_set():
            raise _Stopped
        return shutil.copy2(origin, destination)

    mark = uuid4().hex[:8]
    partial = target.with_name(f"{target.name}.{mark}.part")
    leftover = source.with_name(f"{source.name}.{mark}.moved")
    try:
        if source.is_dir():
            shutil.copytree(source, partial, symlinks=True, copy_function=copy)
        else:
            copy(str(source), str(partial))
        if cancelled.is_set():
            raise _Stopped
        # Falha se algo ali estiver aberto, e aí o original continua inteiro.
        os.rename(source, leftover)
        try:
            os.rename(partial, target)
        except BaseException:
            os.rename(leftover, source)
            raise
    except shutil.Error as error:
        _discard(partial)
        raise OSError("some of its files could not be copied") from error
    except BaseException:
        _discard(partial)
        raise
    _discard(leftover)


def _discard(copy: Path) -> None:
    try:
        _remove(copy)
    except OSError:
        logger.warning("Could not remove a leftover copy", exc_info=True)


def _place(
    source: Path, target: Path, steps: list[Step], cancelled: threading.Event
) -> None:
    """Move um item, já conferido. O que estava no lugar vai para a Lixeira."""
    replaced = None
    if os.path.lexists(target) and not _same(source, target):
        replaced = Step(kind="trashed", original=target, now=trash(target))
    try:
        _move(source, target, cancelled)
    except BaseException:
        if replaced is not None:
            if replaced.now is None:
                steps.append(replaced)
            else:
                restore(replaced.now, target)
        raise
    if replaced is not None:
        steps.append(replaced)
    steps.append(Step(kind="moved", original=source, now=target))


def _each(
    items: list[Path],
    work: Callable[[Path, list[Step]], None],
    cancelled: threading.Event,
) -> int:
    """Faz com cada item e anota para desfazer, mesmo se parar no meio."""
    steps: list[Step] = []
    problems: list[str] = []
    done = 0
    try:
        for number, item in enumerate(items):
            if cancelled.is_set():
                raise _Stopped
            try:
                work(item, steps)
                done += 1
            except OSError as error:
                logger.warning("Could not change an item", exc_info=True)
                problems.append(f"{show_path(item)!r}: {_explain(error)}")
            if len(items) > 1:
                report_progress((number + 1) / len(items))
    except _Stopped:
        raise NotDone(f"Stopped by the user after {done} of {len(items)}.") from None
    finally:
        file_changes.add(steps)
    if problems:
        raise NotDone(
            f"Done with {done} of {len(items)}. The others were not changed: "
            f"{_listed(problems)}"
        )
    return done


def _create(folder: str, _cancelled: threading.Event) -> Any:
    path = find_path(folder)
    if path.is_dir():
        return f"The folder {show_path(path)!r} already existed."
    missing = [path]
    while not os.path.lexists(missing[-1].parent):
        missing.append(missing[-1].parent)
    for new in missing:
        _check_name(new.name)
    steps = []
    with _lock:
        try:
            for new in reversed(missing):
                new.mkdir()
                steps.append(Step(kind="created", original=new))
        except OSError as error:
            raise NotDone(f"The folder was not created: {_explain(error)}.") from error
        finally:
            file_changes.add(steps)
    return {"created": show_path(path)}


async def create_folder(folder: FolderPath) -> ActionResult:
    """Cria uma pasta, e as que faltarem no caminho até ela."""
    return await in_thread(_create, folder)


def _move_items(
    paths: list[str], folder: str, replace: bool, cancelled: threading.Event
) -> Any:
    destination = find_path(folder)
    if not destination.exists():
        raise NotDone("The destination folder does not exist. Use create_folder first.")
    if not destination.is_dir():
        raise NotDone("The destination is a file, not a folder. Nothing was moved.")
    with _lock:
        items = _find_items(paths)
        problems, names = [], set()
        for item in items:
            try:
                if destination.is_relative_to(item):
                    raise NotDone("a folder cannot be moved into itself")
                if _same(item.parent, destination):
                    raise NotDone("it is already in this folder")
                if os.path.normcase(item.name) in names:
                    raise NotDone("another item of the list has the same name")
                names.add(os.path.normcase(item.name))
                _check_target(item, destination / item.name, replace)
            except (Blocked, NotDone) as error:
                problems.append(f"{show_path(item)!r}: {error}")
        if problems:
            raise NotDone(f"Nothing was moved. {_listed(problems)}")
        moved = _each(
            items,
            lambda item, steps: _place(item, destination / item.name, steps, cancelled),
            cancelled,
        )
    return {"moved": moved, "to": show_path(destination)}


async def move_files(
    paths: ItemPaths,
    folder: Annotated[
        FolderPath,
        Field(
            description="Pasta de destino, que já precisa existir. Exemplo: Documents/Contas"
        ),
    ],
    replace: Replace = False,
) -> ActionResult:
    """Move arquivos e pastas para outra pasta. Se um deles não puder ir, por exemplo
    por já existir outro com o mesmo nome, nada é movido e o resultado diz por quê."""
    return await in_thread(_move_items, paths, folder, replace)


def _rename(path: str, new_name: str, replace: bool, cancelled: threading.Event) -> Any:
    _check_name(new_name)
    with _lock:
        [item] = _find_items([path])
        # O modelo às vezes esquece a extensão, e sem ela o Windows não abre o arquivo.
        if item.is_file() and not Path(new_name).suffix:
            new_name += item.suffix
        target = item.with_name(new_name)
        if target.name == item.name:
            raise NotDone("It already has this name.")
        try:
            _check_target(item, target, replace)
        except NotDone as error:
            raise NotDone(f"Nothing was renamed: {error}.") from error
        _each(
            [item],
            lambda item, steps: _place(item, target, steps, cancelled),
            cancelled,
        )
    return {"renamed": show_path(target)}


async def rename_file(
    path: FilePath,
    new_name: Annotated[
        str, Field(description="Só o nome novo, com a extensão e sem a pasta")
    ],
    replace: Replace = False,
) -> ActionResult:
    """Muda o nome de um arquivo ou de uma pasta, sem tirar do lugar."""
    return await in_thread(_rename, path, new_name, replace)


def _trash_items(paths: list[str], cancelled: threading.Event) -> Any:
    def send(item: Path, steps: list[Step]) -> None:
        steps.append(Step(kind="trashed", original=item, now=trash(item)))

    with _lock:
        return {"in_recycle_bin": _each(_find_items(paths), send, cancelled)}


async def move_to_recycle_bin(paths: ItemPaths) -> ActionResult:
    """Manda arquivos e pastas para a Lixeira do Windows. É o único jeito de apagar:
    a Ness nunca apaga de vez."""
    return await in_thread(_trash_items, paths)


def _undo_step(step: Step, cancelled: threading.Event) -> str:
    """Desfaz e diz o que fez. FileNotFoundError ou FileExistsError se alguém mexeu
    ali depois."""
    original = show_path(step.original)
    if step.kind == "created":
        # Só apaga pasta vazia: o que a pessoa pôs nela fica.
        step.original.rmdir()
        return f"removed the empty folder {original!r}"
    if step.now is None or not os.path.lexists(step.now):
        raise FileNotFoundError
    if os.path.lexists(step.original) and not _same(step.original, step.now):
        raise FileExistsError
    # A pasta de onde ele saiu pode ter sido apagada.
    step.original.parent.mkdir(parents=True, exist_ok=True)
    if step.kind == "trashed":
        restore(step.now, step.original)
        return f"took {original!r} out of the Recycle Bin"
    _move(step.now, step.original, cancelled)
    return f"moved back to {original!r}"


def _undo(changes: int, cancelled: threading.Event) -> Any:
    undone: list[str] = []
    problems: list[str] = []
    with _lock:
        if not len(file_changes):
            raise NotDone("There is no change to undo.")
        for _ in range(changes):
            change = file_changes.last()
            if change is None or cancelled.is_set():
                break
            waiting: list[Step] = []
            left = list(change.steps)
            try:
                while left:
                    if cancelled.is_set():
                        break
                    step = left[-1]
                    try:
                        undone.append(_undo_step(step, cancelled))
                    except _Stopped:
                        break
                    except OSError as error:
                        problems.append(
                            f"{show_path(step.original)!r}: {_explain(error)}"
                        )
                        # Aberto em outro programa: dá para tentar de novo depois, e
                        # os passos anteriores podem depender deste. O resto não se
                        # resolve, e prenderia as mudanças anteriores.
                        if (
                            waiting
                            or _is_in_use(error)
                            or isinstance(error, PermissionError)
                        ):
                            waiting.insert(0, step)
                    left.pop()
            finally:
                file_changes.replace_last([*left, *waiting])
            if left or waiting:
                break
        remaining = len(file_changes)
    if problems:
        raise NotDone(
            f"Undone: {_listed(undone) or 'nothing'}. Not undone: {_listed(problems)}"
        )
    return {
        "undone": undone[:MAX_REPORTED],
        "total": len(undone),
        "older_changes_left": remaining,
    }


async def undo_file_changes(
    changes: Annotated[
        int,
        Field(
            ge=1,
            le=50,
            description="Quantas mudanças desfazer, da última para trás. Cada chamada "
            "que criou, moveu, renomeou ou mandou para a Lixeira é uma. Para desfazer "
            "um pedido inteiro, conte as chamadas dele.",
        ),
    ] = 1,
) -> ActionResult:
    """Desfaz as últimas mudanças que a Ness fez em arquivos, inclusive tirar da
    Lixeira o que ela mandou para lá."""
    return await in_thread(_undo, changes)
