from datetime import datetime, timedelta, timezone

from ness_api.brain.prompt import system_prompt


def test_prompt_has_the_weekday_time_and_offset():
    now = datetime(2026, 1, 31, 9, 5, tzinfo=timezone(timedelta(hours=-3)))

    assert system_prompt(now).endswith("sábado, 2026-01-31T09:05:00-03:00")


def test_prompt_uses_the_clock_of_the_computer():
    before = datetime.now().astimezone().replace(microsecond=0)
    sent = datetime.fromisoformat(system_prompt().rsplit(", ", 1)[1])

    assert before <= sent <= datetime.now().astimezone()
    assert sent.utcoffset() == before.utcoffset()
