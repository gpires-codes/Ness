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

    parameters = {"paths": ["a"], "path": "a"}
    actions = registry.ACTIONS
    # Clicar e escrever dependem do que está na tela: ver test_screen.
    on_screen = {"click_item", "type_text", "press_key"}
    assert {name for name, action in actions.items() if action.program} == on_screen
    assert {
        name: action.risk_of(parameters)
        for name, action in actions.items()
        if name not in on_screen
    } == {
        "open_website": "low",
        "download_file": "low",
        "search_web": "low",
        "read_website": "low",
        "find_files": "low",
        "list_folder": "low",
        "read_file": "low",
        "create_folder": "low",
        "move_files": "low",
        "rename_file": "low",
        "move_to_recycle_bin": "medium",
        "undo_file_changes": "low",
        "open_app": "low",
        "open_file": "low",
        "list_windows": "low",
        "change_window": "low",
        "change_volume": "low",
        "control_music": "low",
        "see_window": "low",
        "scroll_window": "low",
        "list_downloads": "none",
        "cancel_download": "none",
        "create_reminder": "none",
        "list_reminders": "none",
        "cancel_reminder": "none",
    }


def test_replacing_is_riskier_and_files_are_counted(monkeypatch):
    monkeypatch.setattr(registry, "ACTIONS", {})
    builtin.register_builtin_actions()
    parameters = {"paths": ["a", "b"], "replace": True}

    for name in ("move_files", "rename_file"):
        assert registry.ACTIONS[name].risk_of(parameters) == "medium"
        assert registry.ACTIONS[name].risk_of({"replace": False}) == "low"
    assert {
        name: a.changes(parameters) for name, a in registry.ACTIONS.items() if a.changes
    } == {
        "move_files": 2,
        "rename_file": 1,
        "move_to_recycle_bin": 2,
    }


def test_the_actions_that_could_carry_what_was_read_out(monkeypatch):
    monkeypatch.setattr(registry, "ACTIONS", {})
    builtin.register_builtin_actions()
    actions = registry.ACTIONS.values()

    assert {a.name for a in actions if a.reads_private} == {
        "read_file",
        "read_website",
        "list_windows",
        "change_window",
        "see_window",
        "click_item",
        "type_text",
        "press_key",
        "scroll_window",
    }
    assert {a.name: a.address for a in actions if a.address} == {
        "open_website": "url",
        "download_file": "url",
        "read_website": "url",
    }
    assert {a.name for a in actions if a.gives_addresses} == {
        "search_web",
        "read_website",
    }
