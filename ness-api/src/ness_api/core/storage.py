"""Arquivos de dados: gravação que resiste a quedas e cópia do que não abre."""

import logging
import os
from datetime import datetime
from pathlib import Path

logger = logging.getLogger(__name__)


def write_atomic(path: Path, data: bytes) -> None:
    """Grava ao lado e troca no fim: uma queda deixa o arquivo antigo inteiro."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    with temporary.open("wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())
    os.replace(temporary, path)


def set_aside(path: Path, now: datetime) -> bool:
    """Guarda uma cópia do arquivo ilegível, tirando-o do caminho.

    Devolve False se ele continua lá: salvar por cima apagaria o que ele tem.
    """
    copy = path.with_name(f"{path.stem}.corrupt-{now:%Y%m%d-%H%M%S}.json")
    try:
        os.replace(path, copy)
    except OSError:
        logger.exception("Could not set the unreadable file %s aside", path.name)
        return False
    return True
