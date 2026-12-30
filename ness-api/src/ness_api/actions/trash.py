"""A Lixeira do Windows. Nada aqui apaga de vez: onde não há Lixeira, o arquivo fica."""

import ctypes
import os
import sys
from ctypes import POINTER, byref, c_long, c_ulong, c_void_p, c_wchar_p
from pathlib import Path


class CannotTrash(OSError):
    """O item não cabe na Lixeira, ou o disco dele não tem uma."""


def restore(trashed: Path, original: Path) -> None:
    """Devolve ao lugar algo que `trash` tirou."""
    os.rename(trashed, original)
    # Cada item tem ao lado um "$I" com o nome antigo dele. Sozinho, ele continuaria
    # aparecendo na Lixeira.
    if trashed.name.startswith("$R"):
        try:
            trashed.with_name(f"$I{trashed.name[2:]}").unlink(missing_ok=True)
        except OSError:
            pass


if sys.platform != "win32":

    def trash(path: Path) -> Path | None:
        raise CannotTrash("The Recycle Bin only exists on Windows")

else:
    from ctypes import WINFUNCTYPE

    from .com import (
        I_SHELL_ITEM,
        apartment,
        create_object,
        guid,
        item_name,
        method,
        release,
        shell32,
    )

    _ABORT = -2147467260  # E_ABORT
    _RECYCLE_IF_POSSIBLE = 0x80
    _FILE_PATH = 0x80058000  # SIGDN_FILESYSPATH
    _FLAGS = (
        0x0040  # FOF_ALLOWUNDO
        | 0x0614  # sem janelas nem perguntas
        | 0x2000  # sem levar junto a pasta "_files" de uma página salva
        | 0x00080000  # FOFX_RECYCLEONDELETE
        | 0x00100000  # FOFX_EARLYFAILURE
    )

    _FILE_OPERATION = guid("3ad05575-8857-4850-9277-11b85bdb8e09")
    _I_FILE_OPERATION = guid("947aab5f-0a5c-4c13-b4d6-4bf7836fc9f8")

    _advise = method(3, "Advise", c_void_p, POINTER(c_ulong))
    _set_flags = method(5, "SetOperationFlags", c_ulong)
    _delete_item = method(18, "DeleteItem", c_void_p, c_void_p)
    _perform = method(21, "PerformOperations")

    class _Sink:
        """Um IFileOperationProgressSink: o Windows o consulta antes de apagar e conta
        a ele para onde o item foi."""

        # Os parâmetros de cada método, na ordem da interface.
        _METHODS = (
            ("QueryInterface", (c_void_p, POINTER(c_void_p))),
            ("AddRef", ()),
            ("Release", ()),
            ("StartOperations", ()),
            ("FinishOperations", (c_long,)),
            ("PreRenameItem", (c_ulong, c_void_p, c_void_p)),
            ("PostRenameItem", (c_ulong, c_void_p, c_void_p, c_long, c_void_p)),
            ("PreMoveItem", (c_ulong, c_void_p, c_void_p, c_void_p)),
            ("PostMoveItem", (c_ulong, *(c_void_p,) * 3, c_long, c_void_p)),
            ("PreCopyItem", (c_ulong, c_void_p, c_void_p, c_void_p)),
            ("PostCopyItem", (c_ulong, *(c_void_p,) * 3, c_long, c_void_p)),
            ("PreDeleteItem", (c_ulong, c_void_p)),
            ("PostDeleteItem", (c_ulong, c_void_p, c_long, c_void_p)),
            ("PreNewItem", (c_ulong, c_void_p, c_void_p)),
            (
                "PostNewItem",
                (c_ulong, *(c_void_p,) * 3, c_ulong, c_long, c_void_p),
            ),
            ("UpdateProgress", (ctypes.c_uint, ctypes.c_uint)),
            ("ResetTimer", ()),
            ("PauseTimer", ()),
            ("ResumeTimer", ()),
        )

        def __init__(self) -> None:
            self.refused = False
            self.trashed: Path | None = None
            special = {
                "QueryInterface": self._query,
                # Quem segura o objeto é o Python, até `trash` terminar.
                "AddRef": lambda _this: 1,
                "Release": lambda _this: 1,
                "PreDeleteItem": self._before,
                "PostDeleteItem": self._after,
            }
            self._functions = [
                WINFUNCTYPE(c_long, c_void_p, *types)(special.get(name, lambda *_: 0))
                for name, types in self._METHODS
            ]
            self._table = (c_void_p * len(self._functions))(
                *(ctypes.cast(function, c_void_p) for function in self._functions)
            )
            self._object = c_void_p(ctypes.addressof(self._table))
            self.pointer = c_void_p(ctypes.addressof(self._object))

        def _query(self, this: int, _wanted: int, result) -> int:
            result[0] = this
            return 0

        def _before(self, _this: int, flags: int, _item: int) -> int:
            if flags & _RECYCLE_IF_POSSIBLE:
                return 0
            # Sem esta recusa, o Windows apagaria de vez.
            self.refused = True
            return _ABORT

        def _after(
            self, _this: int, _flags: int, _item: int, result: int, created: int | None
        ) -> int:
            if result >= 0 and created:
                try:
                    self.trashed = Path(item_name(c_void_p(created), _FILE_PATH))
                except OSError:
                    pass
            return 0

    def trash(path: Path) -> Path | None:
        """Manda um arquivo ou uma pasta para a Lixeira e devolve onde ele ficou, ou
        None se o Windows não disser."""
        operation, item = c_void_p(), c_void_p()
        sink = _Sink()
        with apartment():
            try:
                create_object(
                    _FILE_OPERATION, None, 1, _I_FILE_OPERATION, byref(operation)
                )
                shell32.SHCreateItemFromParsingName(
                    c_wchar_p(str(path)), None, I_SHELL_ITEM, byref(item)
                )
                _set_flags(operation, _FLAGS)
                _advise(operation, sink.pointer, byref(c_ulong()))
                _delete_item(operation, item, None)
                try:
                    _perform(operation)
                except OSError as error:
                    if sink.refused:
                        raise CannotTrash(
                            "It does not fit in the Recycle Bin"
                        ) from error
                    raise
            finally:
                release(item, operation)
        if sink.refused:
            raise CannotTrash("It does not fit in the Recycle Bin")
        if os.path.lexists(path):
            raise PermissionError(f"Windows did not move {path.name!r}")
        return sink.trashed
