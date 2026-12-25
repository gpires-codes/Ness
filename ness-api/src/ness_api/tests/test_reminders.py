"""Lembretes com relógio falso: nenhum teste espera o tempo passar."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from starlette.testclient import TestClient

from ness_api.actions import reminders as actions
from ness_api.actions.registry import ACTIONS
from ness_api.core import reminders as core
from ness_api.core.reminders import Reminders
from ness_api.main import app
from ness_api.routes import reminders as routes

START = datetime(2026, 1, 30, 12, 0, tzinfo=UTC)


class Clock:
    def __init__(self):
        self.time = START

    def __call__(self):
        return self.time

    def advance(self, **delta):
        self.time += timedelta(**delta)


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def path(tmp_path):
    return tmp_path / "data" / "reminders.json"


@pytest.fixture
def store(clock, path, monkeypatch):
    store = Reminders(now=clock)
    store.load(path)
    monkeypatch.setattr(actions, "reminders", store)
    monkeypatch.setattr(routes, "reminders", store)
    return store


def reopen(clock, path) -> Reminders:
    store = Reminders(now=clock)
    store.load(path)
    return store


def states(store) -> list[tuple[str, str]]:
    return [(reminder.text, reminder.state) for reminder in store.all()]


def in_minutes(minutes: int) -> datetime:
    return START + timedelta(minutes=minutes)


def fail_to_save(monkeypatch):
    def replace(*_):
        raise PermissionError("in use")

    monkeypatch.setattr(core.os, "replace", replace)


# Vencer, adiar e cancelar


def test_fires_only_what_is_due(store, clock):
    store.create("chá", in_minutes(30))
    store.create("bolo", in_minutes(20))

    clock.advance(minutes=20)
    store.fire_due()

    assert states(store) == [("bolo", "fired"), ("chá", "pending")]


def test_snoozing_counts_from_now(store, clock):
    reminder = store.create("bolo", in_minutes(20))
    clock.advance(minutes=50)
    store.fire_due()

    assert store.snooze(reminder.id) is True

    assert states(store) == [("bolo", "pending")]
    assert store.all()[0].due_at == in_minutes(55)


def test_only_a_fired_reminder_can_be_snoozed(store):
    reminder = store.create("bolo", in_minutes(20))

    assert store.snooze(reminder.id) is False
    assert store.snooze("outro") is False
    assert store.all() == [reminder]


def test_removes_a_reminder_once(store):
    reminder = store.create("bolo", in_minutes(20))

    assert store.remove(reminder.id) is True
    assert store.remove(reminder.id) is False
    assert store.all() == []


# Agendador


def test_sleeps_until_the_next_reminder_but_never_for_long(store, clock):
    assert store._sleep_seconds() == core.MAX_SLEEP_SECONDS
    store.create("bolo", START + timedelta(seconds=90))
    assert store._sleep_seconds() == core.MAX_SLEEP_SECONDS
    clock.advance(seconds=80)
    assert store._sleep_seconds() == 10
    clock.advance(hours=1)
    assert store._sleep_seconds() == 0


def test_scheduler_notices_a_jump_of_the_clock(store, clock, monkeypatch):
    """Como ao voltar da suspensão: o tempo passou sem o sono terminar."""
    monkeypatch.setattr(core, "MAX_SLEEP_SECONDS", 0.001)

    async def scenario():
        scheduler = asyncio.create_task(store.run())
        updates = store.watch()
        assert await anext(updates) == []
        store.create("bolo", in_minutes(20))
        assert [item.state for item in await anext(updates)] == ["pending"]
        clock.advance(hours=8)
        assert [item.state for item in await anext(updates)] == ["fired"]
        assert not scheduler.done()
        scheduler.cancel()

    asyncio.run(asyncio.wait_for(scenario(), timeout=5))


def test_scheduler_wakes_up_for_a_new_reminder(store, clock, monkeypatch):
    monkeypatch.setattr(core, "MAX_SLEEP_SECONDS", 60)

    async def scenario():
        scheduler = asyncio.create_task(store.run())
        updates = store.watch()
        await anext(updates)
        # Já vencido quando o agendador olhar: só acordando antes dos 60 s.
        store.create("bolo", in_minutes(0))
        while (await anext(updates))[0].state != "fired":
            pass
        scheduler.cancel()

    asyncio.run(asyncio.wait_for(scenario(), timeout=5))


# Arquivo


def test_survives_closing_the_app(store, clock, path):
    store.create("chá ☕", in_minutes(30))
    fired = store.create("bolo", in_minutes(20))
    clock.advance(minutes=20)
    store.fire_due()

    assert reopen(clock, path).all() == store.all()

    store.remove(fired.id)
    assert states(reopen(clock, path)) == [("chá ☕", "pending")]
    assert [file.name for file in path.parent.iterdir()] == ["reminders.json"]


def test_fires_on_opening_what_was_missed_with_its_original_time(store, clock, path):
    store.create("bolo", in_minutes(20))
    clock.advance(days=2)

    reopened = reopen(clock, path)
    reopened.fire_due()

    assert states(reopened) == [("bolo", "fired")]
    assert reopened.all()[0].due_at == in_minutes(20)


@pytest.mark.parametrize(
    "content",
    [
        b"",
        b"[{",
        b"\xff\xfe",
        b'{"a": 1}',
        b'[{"id": "1", "text": "sem fuso", "due_at": "2026-01-30T12:00:00"}]',
    ],
)
def test_an_unreadable_file_is_kept_aside(clock, path, content):
    path.parent.mkdir()
    path.write_bytes(content)

    store = reopen(clock, path)
    assert store.all() == []
    store.create("bolo", in_minutes(20))

    copies = list(path.parent.glob("reminders.corrupt-*.json"))
    assert [copy.read_bytes() for copy in copies] == [content]
    assert states(reopen(clock, path)) == [("bolo", "pending")]


def test_never_overwrites_an_unreadable_file_it_could_not_move(
    clock, path, monkeypatch
):
    path.parent.mkdir()
    path.write_bytes(b"[{")
    with monkeypatch.context() as patch:
        fail_to_save(patch)
        store = reopen(clock, path)

    with pytest.raises(OSError):
        store.create("bolo", in_minutes(20))

    assert path.read_bytes() == b"[{"


def test_a_reminder_that_was_not_saved_does_not_exist(store, monkeypatch):
    fail_to_save(monkeypatch)

    with pytest.raises(OSError):
        store.create("bolo", in_minutes(20))

    assert store.all() == []


def test_fires_even_without_being_able_to_save(store, clock, monkeypatch):
    store.create("bolo", in_minutes(20))
    fail_to_save(monkeypatch)
    clock.advance(minutes=20)

    store.fire_due()

    assert states(store) == [("bolo", "fired")]


# Ações


def create(**parameters):
    return asyncio.run(actions.create_reminder(**parameters))


def test_creates_from_a_delay(store):
    result = create(text=" Tirar o bolo ", in_seconds=1200)

    [reminder] = store.all()
    assert (reminder.text, reminder.due_at) == ("Tirar o bolo", in_minutes(20))
    assert result.status is True
    assert result.content["id"] == reminder.id
    assert datetime.fromisoformat(result.content["due_at"]) == in_minutes(20)


def test_creates_from_a_local_time(store):
    create(text="Reunião", at="2026-01-31T09:00")

    assert store.all()[0].due_at == datetime(2026, 1, 31, 9).astimezone()


def test_respects_a_time_zone_sent_by_the_model(store):
    create(text="Reunião", at="2026-01-31T09:00-03:00")

    assert store.all()[0].due_at == datetime(2026, 1, 31, 12, tzinfo=UTC)


@pytest.mark.parametrize(
    "parameters, problem",
    [
        ({"text": "  ", "in_seconds": 60}, "text is empty"),
        ({"text": "a"}, "only one"),
        ({"text": "a", "at": " "}, "only one"),
        ({"text": "a", "in_seconds": 60, "at": "2026-01-31T09:00"}, "only one"),
        ({"text": "a", "in_seconds": 0}, "in the future"),
        ({"text": "a", "in_seconds": -60}, "in the future"),
        ({"text": "a", "at": "2026-01-01T09:00"}, "in the future"),
        ({"text": "a", "in_seconds": 10**30}, "Invalid date"),
        ({"text": "a", "at": "amanhã às 9h"}, "Invalid date"),
        ({"text": "a", "at": "2026-02-30T09:00"}, "Invalid date"),
        ({"text": "a", "at": "2026-01-31"}, "Invalid date"),
        ({"text": "a", "at": "0001-01-01T00:00"}, "Invalid date"),
        ({"text": "a", "at": "9999-12-31T23:59"}, "Invalid date"),
    ],
)
def test_refuses_with_a_reason_the_model_can_fix(store, parameters, problem):
    result = create(**parameters)

    assert result.status is False
    assert result.type == "requires_response"
    assert problem in result.content
    assert store.all() == []


def test_lists_and_cancels(store):
    create(text="chá", in_seconds=1800)
    create(text="bolo", in_seconds=1200)

    listed = asyncio.run(actions.list_reminders()).content
    assert [(item["text"], item["state"]) for item in listed] == [
        ("bolo", "pending"),
        ("chá", "pending"),
    ]

    assert asyncio.run(actions.cancel_reminder(listed[0]["id"])).status is True
    assert asyncio.run(actions.cancel_reminder(listed[0]["id"])).status is False
    assert states(store) == [("chá", "pending")]


def test_reminder_actions_do_not_ask_for_permission():
    for name in ("create_reminder", "list_reminders", "cancel_reminder"):
        assert ACTIONS[name].confirm == "auto"


def test_accepts_a_delay_sent_as_text():
    parsed = ACTIONS["create_reminder"].parse({"text": "a", "in_seconds": "1200"})

    assert parsed == {"text": "a", "in_seconds": 1200}


# Rotas


def test_events_send_the_whole_list_on_every_change(store):
    async def scenario():
        response = await routes.stream_reminders()
        body = response.body_iterator
        first = await anext(body)
        reminder = store.create("chá", in_minutes(20))
        second = await anext(body)
        await body.aclose()
        return first, second, reminder

    first, second, reminder = asyncio.run(scenario())

    assert first == 'data: {"reminders": []}\n\n'
    assert json.loads(second.removeprefix("data: ")) == {
        "reminders": [
            {
                "id": reminder.id,
                "text": "chá",
                "due_at": "2026-01-30T12:20:00Z",
                "state": "pending",
            }
        ]
    }


def test_snooze_and_remove_routes(store, clock):
    reminder = store.create("bolo", in_minutes(20))
    clock.advance(minutes=20)
    store.fire_due()

    asyncio.run(routes.snooze_reminder(reminder.id))
    assert states(store) == [("bolo", "pending")]
    asyncio.run(routes.remove_reminder(reminder.id))
    assert store.all() == []

    for route in (routes.snooze_reminder, routes.remove_reminder):
        with pytest.raises(HTTPException) as error:
            asyncio.run(route(reminder.id))
        assert error.value.status_code == 404


def test_the_api_loads_and_fires_when_it_opens(tmp_path, monkeypatch):
    """Do arquivo à rota, com o `lifespan` e o relógio de verdade."""
    saved = Reminders()
    saved.load(tmp_path / "reminders.json")
    missed = saved.create("bolo", START)
    monkeypatch.setenv("NESS_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("NESS_TOKEN", "token")
    headers = {"Authorization": "Bearer token"}

    with TestClient(app) as client:
        assert client.post(f"/reminders/{missed.id}/snooze").status_code == 401
        snoozed = client.post(f"/reminders/{missed.id}/snooze", headers=headers)
        assert snoozed.status_code == 204  # só um vencido pode ser adiado
        removed = client.delete(f"/reminders/{missed.id}", headers=headers)
        assert removed.status_code == 204

    assert json.loads((tmp_path / "reminders.json").read_bytes()) == []
