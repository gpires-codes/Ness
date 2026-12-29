import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from starlette.testclient import TestClient

from ness_api.core import conversations as core
from ness_api.core.conversations import (
    Conversations,
    ConversationTooLarge,
    UnreadableConversation,
)
from ness_api.main import app

START = datetime(2026, 1, 30, 12, 0, tzinfo=UTC)
HEADERS = {"Authorization": "Bearer token"}


class Clock:
    def __init__(self):
        self.time = START

    def __call__(self):
        # Cada gravação em um minuto diferente, para a ordem ser clara.
        self.time += timedelta(minutes=1)
        return self.time


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def folder(tmp_path):
    return tmp_path / "data" / "conversations"


@pytest.fixture
def store(clock, folder):
    return reopen(clock, folder)


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("NESS_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("NESS_TOKEN", "token")
    with TestClient(app, headers=HEADERS) as client:
        yield client


def reopen(clock, folder) -> Conversations:
    store = Conversations(now=clock)
    store.open(folder)
    return store


def said(text: str, role: str = "user") -> dict:
    return {"id": text, "role": role, "parts": [{"type": "text", "content": text}]}


def titles(store) -> list[str]:
    return [summary.title for summary in store.all()]


def deny(*_args, **_kwargs):
    raise PermissionError("in use")


# Salvar e reler


def test_survives_closing_the_app_exactly_as_it_came(store, clock, folder):
    conversation_id = uuid4()
    messages = [
        said("Baixa o relatório ☕"),
        {
            "id": "2",
            "role": "assistant",
            "createdAt": "2026-01-30T12:00:00Z",
            "parts": [
                {
                    "type": "tool-call",
                    "name": "download_file",
                    "output": {"outcome": "done"},
                    "campo_novo": [1, None, 2.5],
                }
            ],
        },
    ]
    store.save(conversation_id, messages)

    reopened = reopen(clock, folder)

    assert reopened.get(conversation_id).messages == messages
    assert reopened.all() == store.all()
    assert [file.name for file in folder.iterdir()] == [f"{conversation_id}.json"]


def test_saving_again_keeps_when_it_started(store, clock, folder):
    conversation_id = uuid4()
    first = store.save(conversation_id, [said("Oi")])

    # Também depois de reabrir, quando a data vem do arquivo.
    second = reopen(clock, folder).save(
        conversation_id, [said("Oi"), said("Olá!", "assistant")]
    )

    assert second.created_at == first.created_at == START + timedelta(minutes=1)
    assert second.updated_at > first.updated_at


def test_the_file_says_its_format(store, folder):
    conversation_id = uuid4()
    store.save(conversation_id, [said("Oi")])

    saved = json.loads((folder / f"{conversation_id}.json").read_bytes())

    assert saved == {
        "id": str(conversation_id),
        "title": "Oi",
        "created_at": "2026-01-30T12:01:00Z",
        "updated_at": "2026-01-30T12:01:00Z",
        "version": 1,
        "messages": [said("Oi")],
    }


def test_without_a_folder_nothing_is_saved():
    store = Conversations()
    conversation_id = uuid4()

    assert store.save(conversation_id, [said("Oi")]).title == "Oi"
    assert store.all() == []
    assert store.get(conversation_id) is None


# Lista


def test_lists_the_most_recent_first(store, clock, folder):
    oldest, newest = uuid4(), uuid4()
    store.save(oldest, [said("bolo")])
    store.save(newest, [said("chá")])
    assert titles(store) == ["chá", "bolo"]

    store.save(oldest, [said("bolo"), said("e café")])

    assert titles(store) == ["bolo", "chá"]
    assert titles(reopen(clock, folder)) == ["bolo", "chá"]


@pytest.mark.parametrize(
    "messages, title",
    [
        ([said("Olá", "assistant"), said("  Que\n horas  são? ")], "Que horas são?"),
        ([said("a" * 80)], "a" * 80),
        ([said("a" * 81)], "a" * 79 + "…"),
        ([said("Olá", "assistant")], ""),
        ([{"role": "user"}], ""),
        ([{"role": "user", "parts": "texto"}], ""),
        ([{"role": "user", "parts": [None, {"type": "text"}]}], ""),
        ([{}], ""),
    ],
)
def test_the_title_is_the_start_of_the_first_question(store, messages, title):
    assert store.save(uuid4(), messages).title == title


# Arquivos com problema


@pytest.mark.parametrize("content", [b"", b"[{", b"\xff\xfe", b"[]", b'{"version": 2}'])
def test_an_unreadable_file_does_not_hide_the_others(store, clock, folder, content):
    store.save(uuid4(), [said("bolo")])
    broken = uuid4()
    (folder / f"{broken}.json").write_bytes(content)

    reopened = reopen(clock, folder)
    assert titles(reopened) == ["bolo"]

    copies = list(folder.glob(f"{broken}.corrupt-*.json"))
    assert [copy.read_bytes() for copy in copies] == [content]
    assert titles(reopen(clock, folder)) == ["bolo"]


def test_reading_an_unreadable_file_says_so(store, folder):
    broken = uuid4()
    folder.mkdir(parents=True)
    (folder / f"{broken}.json").write_bytes(b"[{")

    with pytest.raises(UnreadableConversation):
        store.get(broken)

    assert len(list(folder.glob(f"{broken}.corrupt-*.json"))) == 1


def test_a_file_that_broke_with_the_app_open_leaves_the_list(store, folder):
    broken = uuid4()
    store.save(broken, [said("bolo")])
    store.save(uuid4(), [said("chá")])
    (folder / f"{broken}.json").write_bytes(b"[{")

    with pytest.raises(UnreadableConversation):
        store.get(broken)

    assert titles(store) == ["chá"]


def test_never_overwrites_an_unreadable_file_it_could_not_move(
    store, folder, monkeypatch
):
    broken = uuid4()
    folder.mkdir(parents=True)
    path = folder / f"{broken}.json"
    path.write_bytes(b"[{")
    with monkeypatch.context() as patch:
        patch.setattr("os.replace", deny)
        assert store.all() == []

    with pytest.raises(OSError):
        store.save(broken, [said("Oi")])

    assert path.read_bytes() == b"[{"


def test_a_file_in_use_comes_back_to_the_list(store, clock, folder, monkeypatch):
    conversation_id = uuid4()
    store.save(conversation_id, [said("bolo")])
    reopened = reopen(clock, folder)
    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_bytes", deny)
        assert reopened.all() == []
        with pytest.raises(OSError):
            reopened.save(conversation_id, [said("outra")])

    assert titles(reopened) == ["bolo"]


def test_failing_to_save_keeps_the_previous_version(store, monkeypatch):
    conversation_id = uuid4()
    before = store.save(conversation_id, [said("Oi")])
    with monkeypatch.context() as patch:
        patch.setattr("os.replace", deny)
        with pytest.raises(OSError):
            store.save(conversation_id, [said("Oi"), said("Olá!", "assistant")])

    assert store.all() == [before]
    assert store.get(conversation_id).messages == [said("Oi")]


def test_refuses_a_conversation_that_is_too_large(store, folder, monkeypatch):
    monkeypatch.setattr(core, "MAX_BYTES", 500)

    with pytest.raises(ConversationTooLarge):
        store.save(uuid4(), [said("a" * 500)])

    assert store.all() == []
    assert not folder.exists()


# Apagar


def test_a_late_save_does_not_bring_back_a_removed_conversation(store, folder):
    conversation_id = uuid4()
    store.save(conversation_id, [said("Oi")])
    # O que sobra quando a API cai no meio de uma gravação.
    (folder / f"{conversation_id}.tmp").write_bytes(b"Oi")

    assert store.remove(conversation_id) is True
    assert store.save(conversation_id, [said("Oi")]) is None
    assert store.remove(conversation_id) is False

    assert store.all() == []
    assert list(folder.iterdir()) == []


def test_failing_to_remove_keeps_the_conversation(store, monkeypatch):
    conversation_id = uuid4()
    store.save(conversation_id, [said("Oi")])
    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", deny)
        with pytest.raises(OSError):
            store.remove(conversation_id)

    assert titles(store) == ["Oi"]
    assert store.save(conversation_id, [said("Oi")]) is not None


# Rotas


def test_routes_from_saving_to_removing(client, tmp_path):
    url = f"/conversations/{uuid4()}"
    assert client.get("/conversations").json() == []
    assert client.get(url).status_code == 404

    saved = client.put(url, json={"messages": [said("Olá ☕")]})
    assert saved.status_code == 200
    assert saved.json()["title"] == "Olá ☕"
    assert client.get("/conversations").json() == [saved.json()]
    assert client.get(url).json()["messages"] == [said("Olá ☕")]
    assert len(list((tmp_path / "conversations").iterdir())) == 1

    assert client.delete(url).status_code == 204
    assert client.delete(url).status_code == 404
    assert client.put(url, json={"messages": [said("Oi")]}).status_code == 404
    assert client.get("/conversations").json() == []


@pytest.mark.parametrize("method", ["get", "put", "delete"])
@pytest.mark.parametrize("bad_id", ["1", "..%5Creminders", "%2e%2e%5creminders"])
def test_the_id_must_be_a_uuid(client, tmp_path, method, bad_id):
    outside = tmp_path / "reminders.json"
    outside.write_bytes(b"[]")
    body = {"json": {"messages": [said("Oi")]}} if method == "put" else {}

    response = client.request(method, f"/conversations/{bad_id}", **body)

    assert response.status_code == 422
    assert outside.read_bytes() == b"[]"


def test_another_way_to_write_the_id_is_the_same_conversation(client):
    conversation_id = UUID("0198c0de-0000-7000-8000-00000000abcd")
    client.put(f"/conversations/{conversation_id}", json={"messages": [said("Oi")]})

    assert client.get(f"/conversations/{conversation_id.hex.upper()}").is_success
    assert len(client.get("/conversations").json()) == 1


def test_routes_explain_what_went_wrong(client, tmp_path, monkeypatch):
    url = f"/conversations/{uuid4()}"
    assert client.put(url, json={"messages": []}).status_code == 422
    with monkeypatch.context() as patch:
        patch.setattr("os.replace", deny)
        failed = client.put(url, json={"messages": [said("Oi")]})
        assert failed.status_code == 503
    with monkeypatch.context() as patch:
        patch.setattr(core, "MAX_BYTES", 10)
        assert client.put(url, json={"messages": [said("Oi")]}).status_code == 413

    broken = uuid4()
    (tmp_path / "conversations" / f"{broken}.json").write_bytes(b"[{")
    assert client.get(f"/conversations/{broken}").status_code == 500


def test_the_app_window_may_save(client):
    """O navegador pergunta antes de um PUT; sem isso, ele nem sai da janela."""
    response = client.options(
        f"/conversations/{uuid4()}",
        headers={
            "Origin": "http://tauri.localhost",
            "Access-Control-Request-Method": "PUT",
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )

    assert response.status_code == 200


def test_routes_need_the_token(client):
    response = client.get("/conversations", headers={"Authorization": "Bearer outro"})

    assert response.status_code == 401
