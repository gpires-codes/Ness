"""A lista de downloads em segundo plano, sem baixar nada."""

import asyncio
import json

import pytest
from fastapi import HTTPException

from ness_api.core import downloads as core
from ness_api.core.downloads import Downloads
from ness_api.routes import downloads as routes


def nothing():
    pass


def test_deletes_only_its_own_unfinished_files(tmp_path):
    partial, other = tmp_path / "ness-abc.part", tmp_path / "trabalho.docx"
    partial.write_text("metade")
    other.write_text("meu")
    saved = tmp_path / "partial.json"
    before = Downloads()
    before.load(saved)
    before.add_partial(partial)
    before.add_partial(other)

    Downloads().load(saved)  # a Ness fechou no meio e abriu de novo

    assert not partial.exists() and other.read_text() == "meu"
    assert json.loads(saved.read_bytes()) == []


def test_a_finished_download_is_not_deleted_later(tmp_path):
    partial, saved = tmp_path / "ness-abc.part", tmp_path / "partial.json"
    partial.write_text("x")
    downloads = Downloads()
    downloads.load(saved)
    downloads.add_partial(partial)
    downloads.remove_partial(partial)

    Downloads().load(saved)
    assert partial.exists()


@pytest.mark.parametrize("content", [b"{", b'{"a": 1}'])
def test_opens_with_an_unreadable_file(tmp_path, content):
    (tmp_path / "partial.json").write_bytes(content)
    Downloads().load(tmp_path / "partial.json")


def test_removing_cancels_only_what_is_running():
    cancelled = []
    downloads = Downloads()
    running = downloads.add("a", None, lambda: cancelled.append("a"))
    done = downloads.add("b", 0.5, lambda: cancelled.append("b"))
    downloads.finish(done, "b (1)")

    assert [(item.name, item.state) for item in downloads.all()] == [
        ("a", "running"),
        ("b (1)", "done"),
    ]
    assert downloads.remove(running) and downloads.remove(done)
    assert cancelled == ["a"] and downloads.all() == []
    downloads.advance(running, 0.9)  # a última notícia de um cancelado
    assert downloads.all() == [] and not downloads.remove(running)


def test_keeps_only_the_last_finished(monkeypatch):
    monkeypatch.setattr(core, "MAX_FINISHED", 2)
    downloads = Downloads()
    downloads.add("running", None, nothing)
    for name in "abc":
        downloads.finish(downloads.add(name, None, nothing), name)
    assert [item.name for item in downloads.all()] == ["running", "b", "c"]


def test_the_screen_follows_and_removes(monkeypatch):
    downloads = Downloads()
    monkeypatch.setattr(routes, "downloads", downloads)

    async def scenario():
        response = await routes.stream_downloads()
        events = response.body_iterator
        first = await anext(events)
        downloads.fail(downloads.add("a.zip", None, nothing), "secret reason")
        second = await anext(events)
        await routes.remove_download(downloads.all()[0].id)
        third = await anext(events)
        with pytest.raises(HTTPException) as error:
            await routes.remove_download("x")
        await events.aclose()
        return first, second, third, error.value.status_code

    first, second, third, status = asyncio.run(scenario())
    assert first == third == 'data: {"downloads": []}\n\n'
    (item,) = json.loads(second.removeprefix("data: "))["downloads"]
    assert (item["name"], item["state"]) == ("a.zip", "failed")
    assert "secret" not in second and status == 404
