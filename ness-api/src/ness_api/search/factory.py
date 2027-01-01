import asyncio
from contextvars import ContextVar
from typing import Literal, get_args

from keyring.errors import KeyringError

from ness_api.core.credentials import get_api_key

from . import brave, exa, tavily
from .base import Found, SearchError

SearchService = Literal["openai", "anthropic", "tavily", "exa", "brave"]
_NAMES: dict[SearchService, str] = {
    "openai": "OpenAI",
    "anthropic": "Anthropic",
    "tavily": "Tavily",
    "exa": "Exa",
    "brave": "Brave",
}
# Os que têm uma parte grátis, na ordem em que o automático os procura.
_FREE: tuple[SearchService, ...] = ("tavily", "exa", "brave")

_MODULES = {"tavily": tavily, "exa": exa, "brave": brave}

# O que a pessoa escolheu e o provedor do modelo da conversa.
_choice: ContextVar[tuple[object, str]] = ContextVar("search", default=("auto", ""))


def use_search(choice: object, provider: str) -> None:
    """Vale para as ações desta resposta."""
    _choice.set((choice, provider))


def _pick() -> tuple[SearchService, str]:
    """O serviço e a chave dele. No automático, um dos que têm uma parte grátis;
    sem a chave de nenhum, o provedor da conversa, que já tem uma."""
    choice, provider = _choice.get()
    try:
        if choice not in get_args(SearchService):
            choice = next((name for name in _FREE if get_api_key(name)), provider)
        service = next((name for name in _NAMES if name == choice), None)
        key = get_api_key(service) if service else None
    except KeyringError as error:
        raise SearchError("The system credential vault is unavailable.") from error
    if service is None or not key:
        name = _NAMES[service] if service else "search"
        raise SearchError(
            f"There is no {name} key. Tell the user to add one, or to choose another "
            "service, in Settings > Internet search."
        )
    return service, key


async def search(query: str) -> Found:
    service, key = await asyncio.to_thread(_pick)
    if service in _MODULES:
        return await _MODULES[service].search(query, key)

    from ness_api.brain.factory import load_brain

    # Pela mesma fila dos modelos: as bibliotecas não podem carregar juntas.
    await asyncio.to_thread(load_brain, service)
    if service == "openai":
        from . import openai_search

        return await openai_search.search(query, key)
    from . import anthropic_search

    return await anthropic_search.search(query, key)
