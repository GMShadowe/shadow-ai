from datetime import datetime

import pytest

import assistants
import routines
import storage
from router.classifier import _explicit_routes
from tools import reminders
from tools.registry import call_tool

FRIDAY_10 = datetime(2026, 12, 25, 10, 0, 30)


@pytest.mark.parametrize("asked, said", [
    ({"in_minutes": 20}, "today, Friday 25 December at 10:21"),
    ({"in_minutes": 60 * 24}, "tomorrow, Saturday 26 December at 10:01"),
    ({"time": "7pm"}, "today, Friday 25 December at 19:00"),
    ({"time": "09:30"}, "tomorrow, Saturday 26 December at 09:30"),
    ({"time": "12 am", "day": "tomorrow"}, "tomorrow, Saturday 26 December at 00:00"),
    ({"time": "18:00", "day": "next Monday"}, "Monday 28 December at 18:00"),
    ({"time": "8am", "day": "friday"}, "Friday 1 January 2027 at 08:00"),
    ({"time": "8.15 a.m.", "day": "2027-02-03"}, "Wednesday 3 February 2027 at 08:15"),
    ({"time": "7am", "repeat": "every day"}, "every day at 07:00"),
    ({"time": "17:00", "repeat": "every mon and thursdays"}, "every Monday, Thursday at 17:00"),
])
def test_the_day_and_time_are_worked_out_here(asked, said):
    assert reminders.remind("call mum", now=FRIDAY_10, **asked) == f'Set. Shadow will remind the user "call mum" {said}.'


@pytest.mark.parametrize("asked, why", [
    ({}, "Ask the user what time"), ({"time": "7"}, "morning or evening"), ({"time": "25:00"}, "isn't a time"),
    ({"time": "7am", "day": "someday"}, "isn't a day"), ({"time": "8am", "day": "today"}, "already passed"),
    ({"time": "7am", "repeat": "now and then"}, "can repeat"), ({"in_minutes": -5}, "already passed"),
])
def test_what_cant_be_set_says_why_and_sets_nothing(asked, why):
    out = reminders.remind("call mum", now=FRIDAY_10, **asked)
    assert out.startswith("Error:") and why in out and "Nothing was set" in out
    assert routines.load() == []


def test_a_one_time_reminder_runs_once_however_late_and_without_a_model(client, monkeypatch):
    import server

    said = []
    monkeypatch.setattr(routines, "_notify", said.append)
    monkeypatch.setattr(routines, "enough_power", lambda: False)
    monkeypatch.setattr(server, "handle_turn", lambda *a, **k: pytest.fail("a reminder called the model"))
    reminders.remind("call mum", time="7pm", now=FRIDAY_10)
    routines.tick(server._routine_turn, datetime(2026, 12, 25, 18, 59))
    assert said == []
    for _ in range(2):
        routines.tick(server._routine_turn, datetime(2026, 12, 27, 8, 0))
    assert said == ["call mum"] and routines.load() == []
    (chat,) = storage.list_conversations()
    assert storage.get_conversation(chat["id"])["messages"][0]["content"] == "Reminder: call mum"


def test_listing_and_removing_only_touch_this_assistant(client):
    call_tool("remind", {"text": "stretch", "time": "7am", "repeat": "weekdays"})
    call_tool("repeat_task", {"name": "Morning", "task": "what's on my calendar today?", "time": "8am", "repeat": "every day"})
    client.post("/assistants", json={"name": "Nova"})
    other = next(i for i in assistants.list_ids() if i != "default")
    session = {"aid": other}
    assert call_tool("reminders_list", {}).count("\n") == 1
    assert reminders.reminders_list(session=session) == "No reminders or repeating tasks are set."
    assert reminders.reminders_remove("stretch", session=session).startswith("Error:")
    assert call_tool("reminders_remove", {"name": "Stretch"}) == 'Removed "stretch" (every weekday at 07:00).'
    assert [r["message"] for r in routines.load()] == ["what's on my calendar today?"]


@pytest.mark.parametrize("text, wanted", [
    ("remind me to call mum at 7", True), ("Set a reminder for the dentist", True), ("what are my reminders", True),
    ("what reminders do i have?", True), ("cancel my reminder to stretch", True), ("delete that reminder", True),
    ("kal subah 8 baje yaad dilana", True), ("build me a reminder app in python", False),
    ("write a reminder email to the class", False),
    ("every morning at 7 tell me what's on my calendar", True), ("remind me what osmosis is", False),
])
def test_asking_for_one_brings_the_tools(text, wanted):
    assert ("reminders" in _explicit_routes(text)) is wanted


def test_a_page_or_an_email_cant_set_one_quietly():
    from orchestrator import CHANGES_THINGS
    from tools.state import PRIVATE_TOOLS

    assert {"remind", "repeat_task", "reminders_remove"} <= set(CHANGES_THINGS)
    assert {"remind", "repeat_task", "reminders_list", "reminders_remove"} <= set(PRIVATE_TOOLS)
