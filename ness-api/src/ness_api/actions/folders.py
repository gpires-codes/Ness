"""Que pastas a Ness alcança, e como o modelo as chama."""

import os
import sys
import unicodedata
from collections.abc import Callable
from pathlib import Path

# Nome para o modelo: valor no registro do Windows, pasta padrão e outros nomes.
_FOLDERS = {
    "Desktop": ("Desktop", "Desktop", ("área de trabalho",)),
    "Documents": ("Personal", "Documents", ("documentos",)),
    "Downloads": ("{374DE290-123F-4565-9164-39C4925E467B}", "Downloads", ()),
    "Pictures": ("My Pictures", "Pictures", ("imagens", "fotos")),
    "Music": ("My Music", "Music", ("música", "músicas")),
    "Videos": ("My Video", "Videos", ("vídeos",)),
}

# Chaves e senhas, em qualquer pasta.
_SECRET_SUFFIXES = {
    ".jks",
    ".kdb",
    ".kdbx",
    ".key",
    ".keystore",
    ".p12",
    ".pem",
    ".pfx",
    ".ppk",
}


class Blocked(ValueError):
    """A Ness não alcança este caminho. O texto é para o modelo."""


class NotDone(ValueError):
    """Não deu para fazer. O texto diz ao modelo o motivo."""


def simplify(text: str) -> str:
    """Sem acentos nem maiúsculas, para comparar nomes."""
    if text.isascii():
        return text.lower()  # quase todos, e bem mais rápido
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(c for c in decomposed if not unicodedata.combining(c)).casefold()


def home() -> Path:
    return Path.home()


def known_folder(name: str) -> Path:
    """No Windows a pasta pode ter sido movida para outro disco."""
    value_name, default, _ = _FOLDERS[name]
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders",
            ) as key:
                value, _ = winreg.QueryValueEx(key, value_name)
            return Path(os.path.expandvars(value))
        except OSError:
            pass  # nunca foi movida
    return home() / default


def known_folders() -> dict[str, Path]:
    return {name: known_folder(name) for name in _FOLDERS}


def _named(name: str) -> Path | None:
    if name == "~":
        return home()
    wanted = simplify(name)
    for folder, (_, _, others) in _FOLDERS.items():
        if wanted in {simplify(other) for other in (folder, *others)}:
            return known_folder(folder)
    return None


def _absolute(text: str) -> Path:
    text = text.strip().strip('"')
    # Antes de tocar no disco: só de abrir uma pasta de rede, o Windows manda a ela
    # as credenciais da pessoa.
    if text.startswith(("\\\\", "//")):
        raise Blocked("Network paths cannot be used.")
    path = Path(text)
    if not path.is_absolute():
        folder = _named(path.parts[0]) if path.parts else None
        if folder is None:
            raise Blocked(
                "Use a full path or start with one of these folders: "
                f"{', '.join(_FOLDERS)} or ~ (the user's folder)."
            )
        path = folder.joinpath(*path.parts[1:])
    # "arquivo.txt:outro" é um conteúdo escondido dentro do arquivo.
    if "\0" in text or any(":" in part for part in path.parts[1:]):
        raise Blocked("This path is not valid.")
    return path


def find_path(text: str) -> Path:
    """O caminho real, já sem atalhos nem "..", ou `Blocked`."""
    real = Path(os.path.realpath(_absolute(text)))
    check(real)
    return real


def find_item(text: str) -> Path:
    """Como `find_path`, para mudar o próprio item. Um atalho é recusado: a mudança
    cairia em outro lugar, para onde ele aponta."""
    path = _absolute(text)
    if path.is_symlink() or path.is_junction():
        raise Blocked("This is a link to another place, and Ness does not change it.")
    item = find_path(text)
    if not os.path.lexists(item):
        raise FileNotFoundError(str(item))
    return item


def _off_limits() -> list[Path]:
    variables = (
        # Windows e programas.
        "SystemRoot",
        "ProgramFiles",
        "ProgramFiles(x86)",
        "ProgramW6432",
        "ProgramData",
        # Senhas e perfis dos navegadores, e os dados dos programas.
        "APPDATA",
        "LOCALAPPDATA",
        "NESS_DATA_DIR",
    )
    folders = [Path(os.environ[name]) for name in variables if os.environ.get(name)]
    if sys.platform != "win32":
        folders += [Path(name) for name in ("/dev", "/etc", "/proc", "/sys")]
    return [Path(os.path.realpath(folder)) for folder in (*folders, home() / "AppData")]


def _is_private_name(name: str) -> bool:
    """Pastas e arquivos de configuração (.ssh, .env) e os do próprio Windows."""
    return (
        name.startswith((".", "$"))
        or name.casefold() == "system volume information"
        or name.casefold().startswith("ntuser.")
        or os.path.splitext(name)[1].casefold() in _SECRET_SUFFIXES
    )


def check(path: Path) -> None:
    """`Blocked` se a Ness não puder alcançar um caminho já resolvido."""
    if str(path).startswith("\\\\"):
        raise Blocked("Network paths cannot be used.")
    # CON, NUL e parecidos são dispositivos no Windows, e ler um deles trava.
    if sys.platform == "win32" and os.path.isreserved(path):
        raise Blocked("This path is not valid.")
    if any(map(_is_private_name, path.parts[1:])) or any(
        path.is_relative_to(folder) for folder in _off_limits()
    ):
        raise Blocked(
            "Ness never opens this place: it belongs to the system or to other "
            "programs, or it may hold passwords and keys. Tell the user."
        )


def check_movable(path: Path) -> None:
    """`Blocked` se o item for, ou tiver dentro, uma pasta que não pode sair do lugar:
    a do usuário, Documentos, a do Windows..."""
    fixed = [home(), *known_folders().values()]
    if cloud := os.environ.get("OneDrive"):
        fixed.append(Path(cloud))
    fixed = [Path(os.path.realpath(folder)) for folder in fixed]
    if path == path.parent or any(
        folder.is_relative_to(path) for folder in (*fixed, *_off_limits())
    ):
        raise Blocked("This is a main folder of the computer, and it must stay there.")


def entry_filter() -> Callable[[os.DirEntry[str]], bool]:
    """Diz se a Ness alcança cada item de uma pasta que já passou por `check`. Os
    limites são calculados uma vez só: uma busca passa por centenas de milhares."""
    off_limits = {os.path.normcase(folder) for folder in _off_limits()}

    def is_reachable(entry: os.DirEntry[str]) -> bool:
        return not (
            _is_private_name(entry.name)
            # Um atalho poderia levar a uma pasta proibida, ou dar voltas.
            or entry.is_symlink()
            or entry.is_junction()
            or os.path.normcase(entry.path) in off_limits
        )

    return is_reachable


def show_path(path: Path) -> str:
    """O caminho como o modelo o escreve: curto e sem o nome de usuário."""
    for name, folder in (*known_folders().items(), ("~", home())):
        if path.is_relative_to(folder):
            return str(Path(name) / path.relative_to(folder))
    return str(path)
