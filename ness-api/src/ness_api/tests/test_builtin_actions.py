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


def test_only_reminders_never_ask(monkeypatch):
    monkeypatch.setattr(registry, "ACTIONS", {})
    builtin.register_builtin_actions()

    assert {name: action.risk for name, action in registry.ACTIONS.items()} == {
        "open_website": "low",
        "download_file": "low",
        "find_files": "low",
        "list_folder": "low",
        "read_file": "low",
        "create_reminder": "none",
        "list_reminders": "none",
        "cancel_reminder": "none",
    }


def test_the_actions_that_could_carry_what_was_read_out(monkeypatch):
    monkeypatch.setattr(registry, "ACTIONS", {})
    builtin.register_builtin_actions()
    actions = registry.ACTIONS.values()

    assert {a.name for a in actions if a.reads_private} == {"read_file"}
    assert {a.name: a.address for a in actions if a.address} == {
        "open_website": "url",
        "download_file": "url",
    }
