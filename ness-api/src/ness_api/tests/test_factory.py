"""Os provedores só carregam quando são usados, e nunca com as chaves reais."""

import subprocess
import sys

import pytest

from ness_api.brain import factory


@pytest.fixture
def keys(monkeypatch):
    stored = {}
    monkeypatch.setattr(factory, "get_api_key", stored.get)
    return stored


@pytest.fixture
def loaded(monkeypatch):
    """Quais provedores foram carregados, sem carregá-los."""
    providers = []
    monkeypatch.setattr(factory, "_load_brain", providers.append)
    return providers


@pytest.fixture
def threads_run_now(monkeypatch):
    class Now:
        def __init__(self, target, args=(), daemon=False):
            self.run = lambda: target(*args)

        def start(self):
            self.run()

    monkeypatch.setattr(factory.threading, "Thread", Now)


def test_the_api_opens_without_the_providers():
    code = (
        "import sys, ness_api.main;"
        "print([name for name in ('openai', 'anthropic') if name in sys.modules])"
    )
    output = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout
    assert output.strip() == "[]"


def test_every_model_creates_its_brain(keys):
    keys.update(openai="test-key", anthropic="test-key")
    brains = {
        model: type(factory.create_brain(model)).__name__
        for model in factory.list_brains()
    }
    assert set(brains.values()) == {"OpenAIBrain", "AnthropicBrain"}
    for model, brain in brains.items():
        assert brain.removesuffix("Brain").lower() == model.split(":")[0]


def test_does_not_load_a_provider_without_a_key(keys, loaded):
    with pytest.raises(ValueError, match="anthropic"):
        factory.create_brain("anthropic:claude-sonnet-5")
    assert loaded == []


def test_preloads_only_the_providers_with_a_key(keys, loaded, threads_run_now):
    keys["anthropic"] = "test-key"
    factory.preload_configured_brains()
    assert loaded == ["anthropic"]


def test_a_failed_preload_does_not_stop_the_next(
    keys, loaded, threads_run_now, monkeypatch
):
    keys.update(openai="test-key", anthropic="test-key")

    def load(provider):
        loaded.append(provider)
        if provider == "openai":
            raise ImportError("broken")

    monkeypatch.setattr(factory, "_load_brain", load)
    factory.preload_configured_brains()
    assert loaded == ["openai", "anthropic"]
