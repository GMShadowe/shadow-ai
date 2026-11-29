"""Changing a calendar through the Mac's Calendar app: fixed scripts with the
model's words as arguments, every change asked first, and nothing offered on
a system without the Calendar app. No real Calendar is touched."""
import types
from datetime import date

import pytest

import orchestrator
from memory.short_term import ShortTermMemory
from orchestrator import gate_for_web, handle_turn
from router.classifier import _explicit_routes
from tests.helpers import quiet_turn
from connectors import calendar_app, calendars
from tools import mac_calendar as cal
from tools.state import DANGEROUS_DEFAULT_ASK

TODAY = date(2026, 11, 29)
REAL_RUN = cal._run


@pytest.fixture
def mac_app(monkeypatch):
    runs = []
    answer = {"code": 0, "out": "Work", "err": ""}

    def run(args, input=None, **kwargs):
        runs.append({"args": args, "script": input})
        return types.SimpleNamespace(returncode=answer["code"], stdout=answer["out"], stderr=answer["err"])

    answer["names"] = ["Calendar", "me@gmail.com", "Home"]
    monkeypatch.setattr(cal, "_run", REAL_RUN)
    monkeypatch.setattr(calendar_app, "available", lambda: True)
    monkeypatch.setattr(calendar_app, "list_calendars",
                        lambda: [{"name": n, "writable": True} for n in answer["names"]] + [{"name": "Holidays", "writable": False}])
    calendars._save([{"id": "a1", "name": "Work", "url": "https://e.com/a.ics", "source": "me@gmail.com"}])
    calendars.set_app(False, None, "")

    monkeypatch.setattr(cal.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(cal.subprocess, "run", run)
    monkeypatch.setattr(cal, "date", type("D", (date,), {"today": classmethod(lambda c: TODAY)}))
    return runs, answer


def test_times_are_read_the_ways_the_model_writes_them():
    assert cal._moment("2026-12-02 15:00", TODAY) == (date(2026, 12, 2), 54000)
    assert cal._moment("2026-12-02T09:30", TODAY) == (date(2026, 12, 2), 34200)
    assert cal._moment("tomorrow 3 pm", TODAY) == (date(2026, 11, 30), 54000)
    assert cal._moment("next friday 10am", TODAY) == (date(2026, 12, 4), 36000)
    assert cal._moment("2026-12-02", TODAY) == (date(2026, 12, 2), None)
    with pytest.raises(cal.Unclear):
        cal._moment("2026-12-02 25:00", TODAY)


def test_the_models_words_are_arguments_never_script(mac_app):
    runs, _ = mac_app
    title = 'Lunch" & (do shell script "id") & "'
    said = cal.calendar_add(title, "tomorrow 13:00", calendar="Work")
    assert said.startswith("Added") and "Mon 30 Nov 13:00-14:00" in said
    sent = runs[0]
    assert sent["script"] == cal.ADD and sent["args"][:2] == ["osascript", "-"]
    assert sent["args"][2:] == ["me@gmail.com", title, "2026", "11", "30", "46800", "2026", "11", "30", "50400", "0", "", ""]


def test_a_day_alone_is_an_all_day_event(mac_app):
    runs, _ = mac_app
    said = cal.calendar_add("Holiday", "2026-12-24", end="2026-12-25")
    assert "Thu 24 Dec to Fri 25 Dec, all day" in said
    assert runs[0]["args"][2:] == ["me@gmail.com", "Holiday", "2026", "12", "24", "0", "2026", "12", "26", "0", "1", "", ""]


def test_bad_times_never_reach_calendar(mac_app):
    runs, _ = mac_app
    assert cal.calendar_add("x", "tomorrow 15:00", end="14:00").startswith("Error: the end must be after")
    assert cal.calendar_add("", "tomorrow 15:00").startswith("Error")
    assert cal.calendar_move("x", "today", "friday").startswith("Error: new_start needs a time")
    assert runs == []


def test_calendars_answers_are_explained(mac_app):
    _, answer = mac_app
    answer.update(code=1, err="execution error: NOTFOUND (-2700)")
    assert "calendar_events" in cal.calendar_delete("Dentist", "tuesday")
    answer.update(err="execution error: MANY 10:00 Standup; 15:00 Standup;  (-2700)")
    assert "10:00 Standup; 15:00 Standup" in cal.calendar_move("Standup", "monday", "monday 11:00")
    answer.update(err="Not authorized to send Apple events to Calendar. (-1743)")
    assert "Automation" in cal.calendar_add("x", "tomorrow 9:00")


def test_moving_keeps_the_length_unless_told(mac_app):
    runs, answer = mac_app
    answer["out"] = "Standup now 11:00-11:30"
    assert cal.calendar_move("Standup", "monday", "monday 11:00", at="10:00").startswith("Moved: Standup now 11:00")
    assert runs[0]["script"] == cal.MOVE
    assert runs[0]["args"][2:] == ["me@gmail.com", "Standup", "2026", "11", "30", "36000", "2026", "11", "30", "39600",
                                   "2026", "11", "30", "-1"]


def test_writes_go_only_to_a_calendar_shadow_reads(mac_app):
    runs, answer = mac_app
    answer["names"] = ["Calendar", "Home"]
    said = cal.calendar_add("Lunch", "tomorrow 13:00")
    assert "Internet Accounts" in said and runs == []
    calendars.set_app(True, ["Home"], "")
    assert "isn't a calendar Shadow can change" in cal.calendar_add("Lunch", "tomorrow 13:00", calendar="Calendar")
    assert cal.calendar_add("Lunch", "tomorrow 13:00").startswith("Added")
    assert runs[-1]["args"][2] == "Home"


def test_new_events_go_to_the_default_picked(mac_app):
    runs, _ = mac_app
    calendars.set_app(True, None, "Home")
    assert cal.changeable() == ["Home", "Calendar", "me@gmail.com"]
    cal.calendar_add("Lunch", "tomorrow 13:00")
    assert runs[-1]["args"][2] == "Home"
    cal.calendar_add("Lunch", "tomorrow 13:00", calendar="Work")
    assert runs[-1]["args"][2] == "me@gmail.com"


def test_the_card_says_what_allow_would_do(mac_app):
    assert cal.describe_add("Dentist", "2026-12-01 09:00", "09:30", location="Clinic") == \
        'Adds "Dentist" to your me@gmail.com calendar: Tue 01 Dec 09:00-09:30 at Clinic.'
    assert "may be told it was cancelled" in cal.describe_delete("Dentist", "tuesday")


def test_every_change_asks():
    assert {"calendar_add", "calendar_move", "calendar_delete"} <= DANGEROUS_DEFAULT_ASK
    assert set(gate_for_web(["calendar_events", "calendar_add", "calendar_delete"], [])) == \
        {"calendar_add", "calendar_delete"}


def test_adding_phrases_route_to_calendar():
    for text in ["add dentist at 3pm friday to my calendar", "schedule a meeting with riya tomorrow",
                 "reschedule my 10am", "cancel my meeting on monday"]:
        assert "calendar" in _explicit_routes(text), text


def test_no_calendar_app_no_writing_tools(monkeypatch):
    monkeypatch.setattr(orchestrator.platform, "system", lambda: "Linux")
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": ["calendar"], "method": "test", "probabilities": None, "ms": 0})
    seen = []
    real_stream = orchestrator.stream_model

    def spy(messages, tool_names=None, *args, **kwargs):
        seen.append(list(tool_names or []))
        return real_stream(messages, tool_names, *args, **kwargs)

    monkeypatch.setattr(orchestrator, "stream_model", spy)
    quiet_turn(monkeypatch, "ok")
    handle_turn("add lunch to my calendar", ShortTermMemory())
    assert "calendar_events" in seen[0] and not {"calendar_add", "calendar_move", "calendar_delete"} & set(seen[0])
