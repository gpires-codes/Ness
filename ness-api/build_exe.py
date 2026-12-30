"""Gera `dist/ness-api/`, a API com o Python junto, para o instalador.

Uso: uv run --group build python build_exe.py
"""

from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).parent

PyInstaller.__main__.run(
    [
        str(ROOT / "src" / "ness_api" / "__main__.py"),
        "--name=ness-api",
        "--onedir",
        # Com console para ter stdin e stdout; o app esconde a janela dele.
        "--console",
        "--noconfirm",
        f"--paths={ROOT / 'src'}",
        # Carregado por nome, então o PyInstaller não o encontra sozinho.
        "--hidden-import=keyring.backends.Windows",
        "--copy-metadata=keyring",
        # Os módulos do Windows carregam uns aos outros por dentro do C++.
        "--collect-submodules=winrt",
        f"--distpath={ROOT / 'dist'}",
        f"--workpath={ROOT / 'build'}",
        f"--specpath={ROOT / 'build'}",
    ]
)
