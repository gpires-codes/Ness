import asyncio
import os
import secrets
import socket
import sys
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import JSONResponse, Response

from ness_api.actions.builtin import register_builtin_actions
from ness_api.brain.factory import preload_configured_brains
from ness_api.core.conversations import conversations
from ness_api.core.downloads import downloads
from ness_api.core.file_changes import file_changes
from ness_api.core.reminders import reminders
from ness_api.routes import router as api_router

# Origens do front: Vite em dev e o webview do Tauri em produção (varia por SO).
ALLOWED_ORIGINS = [
    "http://localhost:1420",
    "http://127.0.0.1:1420",
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
]


register_builtin_actions()


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    # Sem a pasta (testes, API aberta à mão), os lembretes e as mudanças em
    # arquivos ficam só na memória, e as conversas não são salvas.
    data_dir = os.environ.get("NESS_DATA_DIR")
    reminders.load(Path(data_dir) / "reminders.json" if data_dir else None)
    file_changes.load(Path(data_dir) / "file_changes.json" if data_dir else None)
    downloads.load(Path(data_dir) / "partial_downloads.json" if data_dir else None)
    conversations.open(Path(data_dir) / "conversations" if data_dir else None)
    # A variável segura a tarefa: o asyncio sozinho deixaria o Python apagá-la.
    scheduler = asyncio.create_task(reminders.run())
    try:
        yield
    finally:
        scheduler.cancel()


app = FastAPI(title="Ness API", lifespan=lifespan)

app.include_router(api_router)


@app.middleware("http")
async def require_bearer_token(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    if request.url.path == "/health" or request.method == "OPTIONS":
        return await call_next(request)

    expected = getattr(app.state, "token", None) or os.environ.get("NESS_TOKEN")
    if not expected:
        return JSONResponse(
            status_code=503,
            content={"detail": "API token is not configured"},
        )

    parts = request.headers.get("authorization", "").split()
    if (
        len(parts) != 2
        or parts[0].lower() != "bearer"
        or not secrets.compare_digest(
            parts[1].encode("utf-8"), expected.encode("utf-8")
        )
    ):
        return JSONResponse(
            status_code=401,
            content={"detail": "Invalid or missing bearer token"},
            headers={"WWW-Authenticate": "Bearer"},
        )

    return await call_next(request)


# Depois do middleware de auth: o último registrado fica por fora, e assim as
# respostas 401/503 também levam os headers de CORS.
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=False,  # usamos Bearer token, não cookie
    allow_methods=["GET", "POST", "PUT", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Run-Id"],
)


@app.get("/health")
async def health():
    """Sem auth de propósito: o Tauri usa pra saber se o sidecar já subiu."""
    return {
        "ok": True,
        "brain_ready": getattr(app.state, "orchestrator", None) is not None,
    }


def _exit_when_stdin_closes() -> None:
    """O Tauri segura o outro lado do pipe: se ele morrer, a API sai junto."""
    sys.stdin.buffer.read()
    os._exit(0)


def start():
    """Entrada do script `ness-api` do pyproject e do executável empacotado."""
    if os.environ.get("NESS_EXIT_WITH_PARENT") == "1":
        threading.Thread(target=_exit_when_stdin_closes, daemon=True).start()

    host = "127.0.0.1"  # nunca 0.0.0.0: só este PC fala com o assistente
    port = int(os.environ.get("NESS_PORT", "8000"))
    if os.environ.get("NESS_DEV") == "1":
        uvicorn.run("ness_api.main:app", host=host, port=port, reload=True)
        return

    # Os programas que a Ness abre herdam as variáveis, e não podem ter esta chave.
    app.state.token = os.environ.pop("NESS_TOKEN", None)

    # Com a porta 0, o sistema escolhe uma livre, e o app a lê desta linha. A
    # porta já é nossa ao ser anunciada: nenhum programa pode ocupá-la antes.
    listener = socket.create_server((host, port))
    print(f"NESS_PORT={listener.getsockname()[1]}", flush=True)
    preload_configured_brains()
    uvicorn.Server(uvicorn.Config(app)).run(sockets=[listener])


if __name__ == "__main__":
    start()
