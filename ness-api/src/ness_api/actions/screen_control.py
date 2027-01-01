"""O que a conversa precisa dizer ao controle de tela, que só existe no Windows."""

import os
import sys
from pathlib import Path

LOG_FILE = "screen_log.txt"


def start_task(is_saved: bool) -> None:
    """Começa uma resposta. Se a conversa é salva, o que a Ness vê e faz na tela fica em
    `LOG_FILE`, para descobrir por que uma tarefa deu errado."""
    if sys.platform == "win32":
        from . import screen

        folder = os.environ.get("NESS_DATA_DIR")
        screen.start_task(Path(folder) / LOG_FILE if folder and is_saved else None)


def expect_mouse() -> None:
    """A pessoa vai usar o mouse para responder a um pedido, e não para interromper."""
    if sys.platform == "win32":
        from . import screen

        screen.expect_mouse()
