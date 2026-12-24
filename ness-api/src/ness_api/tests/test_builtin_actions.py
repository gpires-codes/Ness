import asyncio

import pytest

from ness_api.actions import builtin, registry


@pytest.fixture
def opened(monkeypatch):
    urls = []
    monkeypatch.setattr(
        builtin.webbrowser, "open", lambda url: urls.append(url) or True
    )
    return urls


def test_open_website_uses_the_browser(opened):
    result = asyncio.run(builtin.open_website("https://ness.app/a?b=1"))

    assert result.status is True
    assert opened == ["https://ness.app/a?b=1"]


@pytest.mark.parametrize(
    "url",
    ["file:///C:/Windows/System32/calc.exe", "ms-settings:", "ness.app", "https://"],
)
def test_open_website_opens_only_web_addresses(opened, url):
    result = asyncio.run(builtin.open_website(url))

    assert result.status is False
    assert opened == []


def test_open_website_always_asks_first(monkeypatch):
    monkeypatch.setattr(registry, "ACTIONS", {})
    builtin.register_builtin_actions()

    assert registry.ACTIONS["open_website"].confirm == "ask"
    assert registry.ACTIONS["download_file"].confirm == "ask"
