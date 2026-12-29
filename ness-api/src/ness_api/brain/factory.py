import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from ness_api.core.credentials import get_api_key

from .base import Brain

logger = logging.getLogger(__name__)

Capability = Literal["chat", "stt", "tts"]


@dataclass(frozen=True)
class ModelDefinition:
    id: str
    label: str
    provider: str
    capabilities: tuple[Capability, ...]
    brain_factory: Callable[[], Brain] | None = None


def _get_required_key(provider: str) -> str:
    key = get_api_key(provider)
    if not key:
        raise ValueError(
            f"The API key for provider '{provider}' was not found in the system vault."
        )
    return key


# Uma por vez: as duas dividem módulos, e carregadas juntas uma poderia
# encontrar os da outra pela metade.
_loading = threading.Lock()


def _load_brain(provider: str) -> type[Brain]:
    """As bibliotecas dos provedores levam segundos para carregar. No topo do
    arquivo, a API só abriria depois das duas."""
    with _loading:
        if provider == "openai":
            from .openai_brain import OpenAIBrain

            return OpenAIBrain
        from .anthropic_brain import AnthropicBrain

        return AnthropicBrain


def _create(provider: str, model: str) -> Brain:
    # A chave primeiro: sem ela, não há por que esperar a biblioteca.
    api_key = _get_required_key(provider)
    return _load_brain(provider)(api_key=api_key, model=model)


def preload_brain(provider: str) -> None:
    """Carrega em segundo plano, para a primeira mensagem não esperar."""
    threading.Thread(target=_load_brain, args=(provider,), daemon=True).start()


def preload_configured_brains() -> None:
    """Só os provedores com chave: os outros não vão ser usados."""

    def load() -> None:
        for provider in dict.fromkeys(m.provider for m in MODEL_REGISTRY.values()):
            try:
                if get_api_key(provider):
                    _load_brain(provider)
            except Exception:
                # A primeira mensagem tenta de novo e mostra o erro.
                logger.exception("Could not preload the provider %s", provider)

    threading.Thread(target=load, daemon=True).start()


MODEL_REGISTRY: dict[str, ModelDefinition] = {
    "openai:gpt-4o-mini": ModelDefinition(
        id="openai:gpt-4o-mini",
        label="OpenAI · GPT-4o mini",
        provider="openai",
        capabilities=("chat",),
        brain_factory=lambda: _create("openai", "gpt-4o-mini"),
    ),
    "openai:gpt-4o": ModelDefinition(
        id="openai:gpt-4o",
        label="OpenAI · GPT-4o",
        provider="openai",
        capabilities=("chat",),
        brain_factory=lambda: _create("openai", "gpt-4o"),
    ),
    "anthropic:claude-sonnet-5": ModelDefinition(
        id="anthropic:claude-sonnet-5",
        label="Anthropic · Claude Sonnet 5",
        provider="anthropic",
        capabilities=("chat",),
        brain_factory=lambda: _create("anthropic", "claude-sonnet-5"),
    ),
    "anthropic:claude-haiku-4-5": ModelDefinition(
        id="anthropic:claude-haiku-4-5",
        label="Anthropic · Claude Haiku 4.5",
        provider="anthropic",
        capabilities=("chat",),
        brain_factory=lambda: _create("anthropic", "claude-haiku-4-5-20251001"),
    ),
}


def create_brain(chave: str) -> Brain:
    model = MODEL_REGISTRY.get(chave)
    if not model or "chat" not in model.capabilities or model.brain_factory is None:
        raise ValueError(f"Brain desconhecido: {chave}")
    return model.brain_factory()


def list_models(capability: Capability) -> list[ModelDefinition]:
    return [
        model
        for model in MODEL_REGISTRY.values()
        if capability in model.capabilities
    ]


def list_brains() -> list[str]:
    return [model.id for model in list_models("chat")]
