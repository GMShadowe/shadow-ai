from datetime import date

import pytest

from memory import extract, long_term, saver
from memory.short_term import ShortTermMemory
from tests.helpers import quiet_turn


def test_the_reply_says_what_was_remembered(monkeypatch):
    from orchestrator import stream_turn
    _, saved = quiet_turn(monkeypatch, "Got it.", facts=["Uses vim"])
    events = list(stream_turn("remember that I use vim", ShortTermMemory()))
    assert [s[0] for s in saved] == ["Uses vim"] and events[-1]["remembered"] == ["Uses vim"]


def test_a_save_that_failed_is_said(monkeypatch):
    from orchestrator import stream_turn
    monkeypatch.setattr(long_term, "known", lambda text, aid=None: False)
    quiet_turn(monkeypatch, "Got it.", facts=[])
    assert list(stream_turn("remember that thing", ShortTermMemory()))[-1]["remembered"] == []
    quiet_turn(monkeypatch, "Hi.")
    assert list(stream_turn("hello there", ShortTermMemory()))[-1]["remembered"] is None


def test_what_they_asked_to_keep_is_not_judged(monkeypatch):
    prompts = []
    monkeypatch.setattr(extract, "_ask", lambda cfg, prompt, fmt=None: prompts.append(prompt) or '[{"fact": "Physics exam on 5 January 2027"}]')
    assert extract.asked_facts("remember my physics exam is on the 5th") == ["Physics exam on 5 January 2027"]
    monkeypatch.setattr(extract, "_ask", lambda cfg, prompt, fmt=None: "[]")
    assert extract.asked_facts("remember my locker code is 4471") == ["The user asked to remember: my locker code is 4471"]
    assert extract.asked_facts("remember when we met?") == extract.asked_facts("remember this") == []
    assert "durable" not in prompts[0]


def test_auto_memory_waits_for_a_quiet_chat_and_saves_everything(monkeypatch):
    seen = []
    monkeypatch.setattr(extract, "extract_facts", lambda text, tier=None: [text.upper()])
    monkeypatch.setattr(long_term, "add", lambda text, source="user", aid=None, core=False: seen.append((text, source)) or True)

    saver.later("i use vim", None, "a", quiet=60)
    saver.later("i live in pune", None, "a", quiet=60)
    assert saver.waiting() == 2 and seen == []

    saver.flush().result()
    assert seen == [("I USE VIM", "auto"), ("I LIVE IN PUNE", "auto")]
    assert saver.waiting() == 0


@pytest.mark.parametrize("said, has", [
    ("physics on the 5th, chem on the 30th", ["on Tuesday 5 January 2027", "on Wednesday 30 December 2026"]),
    ("fifa on sunday and gym tomorrow", ["on Sunday 3 January 2027", "gym on Tuesday 29 December 2026"]),
    ("i parked in b4 today", ["on Monday 28 December 2026"]),
])
def test_days_get_their_date_from_code(said, has):
    assert all(h in extract._with_dates(said, date(2026, 12, 28)) for h in has)


@pytest.mark.parametrize("said", ["the 5th of march", "january the 5th", "gym every sunday", "we met last sunday", "football on sundays"])
def test_days_that_need_no_date_are_left_alone(said):
    assert extract._with_dates(said, date(2026, 12, 28)) == said
