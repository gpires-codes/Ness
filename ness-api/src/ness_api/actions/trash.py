"""A Lixeira do Windows. Nada aqui apaga de vez: onde não há Lixeira, o arquivo fica."""

import ctypes
import os
import sys
import uuid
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
    from ctypes import HRESULT, WINFUNCTYPE

    _ABORT = -2147467260  # E_ABORT
    _CHANGED_MODE = -2147417850  # RPC_E_CHANGED_MODE
    _RECYCLE_IF_POSSIBLE = 0x80
    _FILE_PATH = 0x80058000  # SIGDN_FILESYSPATH
    _FLAGS = (
        0x0040  # FOF_ALLOWUNDO
        | 0x0614  # sem janelas nem perguntas
        | 0x2000  # sem levar junto a pasta "_files" de uma página salva
        | 0x00080000  # FOFX_RECYCLEONDELETE
        | 0x00100000  # FOFX_EARLYFAILURE
    )

    _ole32, _shell32 = ctypes.WinDLL("ole32"), ctypes.OleDLL("shell32")
    _create_object = ctypes.OleDLL("ole32").CoCreateInstance

    def _guid(text: str) -> ctypes.Array:
        return (ctypes.c_byte * 16)(*uuid.UUID(text).bytes_le)

    _FILE_OPERATION = _guid("3ad05575-8857-4850-9277-11b85bdb8e09")
    _I_FILE_OPERATION = _guid("947aab5f-0a5c-4c13-b4d6-4bf7836fc9f8")
    _I_SHELL_ITEM = _guid("43826d1e-e718-42ee-bc55-a1e261c37bfe")

    # Métodos COM, pela posição deles na interface. Um erro vira OSError.
    _release = WINFUNCTYPE(c_ulong)(2, "Release")
    _advise = WINFUNCTYPE(HRESULT, c_void_p, POINTER(c_ulong))(3, "Advise")
    _set_flags = WINFUNCTYPE(HRESULT, c_ulong)(5, "SetOperationFlags")
    _delete_item = WINFUNCTYPE(HRESULT, c_void_p, c_void_p)(18, "DeleteItem")
    _perform = WINFUNCTYPE(HRESULT)(21, "PerformOperations")
    _display_name = WINFUNCTYPE(HRESULT, c_ulong, POINTER(c_void_p))(
        5, "GetDisplayName"
    )

    def _path_of(item: int) -> Path:
        name = c_void_p()
        _display_name(c_void_p(item), _FILE_PATH, byref(name))
        try:
            return Path(ctypes.wstring_at(name.value))
        finally:
            _ole32.CoTaskMemFree(name)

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
                    self.trashed = _path_of(created)
                except OSError:
                    pass
            return 0

    def trash(path: Path) -> Path | None:
        """Manda um arquivo ou uma pasta para a Lixeira e devolve onde ele ficou, ou
        None se o Windows não disser."""
        started = _ole32.CoInitializeEx(None, 2)  # a thread só para este objeto
        if started < 0 and started != _CHANGED_MODE:
            raise ctypes.WinError(started)
        operation, item = c_void_p(), c_void_p()
        sink = _Sink()
        try:
            _create_object(
                _FILE_OPERATION, None, 1, _I_FILE_OPERATION, byref(operation)
            )
            _shell32.SHCreateItemFromParsingName(
                c_wchar_p(str(path)), None, _I_SHELL_ITEM, byref(item)
            )
            _set_flags(operation, _FLAGS)
            _advise(operation, sink.pointer, byref(c_ulong()))
            _delete_item(operation, item, None)
            try:
                _perform(operation)
            except OSError as error:
                if sink.refused:
                    raise CannotTrash("It does not fit in the Recycle Bin") from error
                raise
        finally:
            for pointer in (item, operation):
                if pointer:
                    _release(pointer)
            if started >= 0:
                _ole32.CoUninitialize()
        if sink.refused:
            raise CannotTrash("It does not fit in the Recycle Bin")
        if os.path.lexists(path):
            raise PermissionError(f"Windows did not move {path.name!r}")
        return sink.trashed
