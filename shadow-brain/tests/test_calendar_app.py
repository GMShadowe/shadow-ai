"""The Mac's Calendar app as a calendar source: repeating events worked out
here because Calendar's scripting only returns the first one, picked
calendars only, read offline, and never read twice when a calendar is also
added by link. The Calendar app itself is never touched."""
import os
import json
from datetime import date

import pytest

from connectors import calendar_app, calendars
from tools import agenda

REAL_RUN = calendar_app._run


def raw(title, start, end, rule="", excluded=(), uid="", calendar="Home", all_day=False, status=""):
    return {"calendar": calendar, "uid": uid, "title": title, "start": start, "end": end, "all_day": all_day,
            "location": "", "notes": "", "rule": rule, "status": status, "excluded": list(excluded)}


@pytest.fixture(autouse=True)
def ist(monkeypatch):
    import time
    if os.name == "nt":
        pytest.skip("Windows can't be given another timezone for one test")
    monkeypatch.setenv("TZ", "Asia/Kolkata")
    time.tzset()
    yield
    monkeypatch.delenv("TZ")
    time.tzset()


def titles(found):
    return [(e["start"].strftime("%a %d %H:%M"), e["title"]) for e in found]


def test_a_weekly_event_shows_every_week():
    standup = raw("Standup", "2026-11-02T04:30:00.000Z", "2026-11-02T05:00:00.000Z", "FREQ=WEEKLY;INTERVAL=1;BYDAY=MO")
    found = calendar_app.expand([standup], date(2026, 11, 30), date(2026, 12, 15))
    assert titles(found) == [("Mon 30 10:00", "Standup"), ("Mon 07 10:00", "Standup"), ("Mon 14 10:00", "Standup")]
    assert found[0]["end"].strftime("%H:%M") == "10:30"


def test_skipped_moved_ended_and_cancelled():
    standup = raw("Standup", "2026-11-02T04:30:00.000Z", "2026-11-02T05:00:00.000Z",
                  "FREQ=WEEKLY;BYDAY=MO;UNTIL=20261214T235959Z", excluded=["2026-12-07T04:30:00.000Z"], uid="s1")
    moved = raw("Standup", "2026-11-30T05:30:00.000Z", "2026-11-30T06:00:00.000Z", uid="s1")
    off = raw("Called off", "2026-12-01T09:30:00.000Z", "2026-12-01T10:30:00.000Z", status="cancelled")
    found = calendar_app.expand([standup, moved, off], date(2026, 11, 30), date(2026, 12, 31))
    assert sorted(titles(found)) == sorted([("Mon 30 11:00", "Standup"), ("Mon 14 10:00", "Standup")])


def test_all_day_and_long_events_overlapping_the_window():
    trip = raw("Goa trip", "2026-11-27T18:30:00.000Z", "2026-12-01T18:30:00.000Z", all_day=True)
    yearly = raw("Riya's birthday", "2020-12-01T18:30:00.000Z", "2020-12-02T18:30:00.000Z", "FREQ=YEARLY", all_day=True)
    found = calendar_app.expand([trip, yearly], date(2026, 11, 30), date(2026, 12, 3))
    assert titles(found) == [("Sat 28 00:00", "Goa trip"), ("Wed 02 00:00", "Riya's birthday")]


def test_a_rule_it_cant_read_still_shows_the_event(capsys):
    odd = raw("Odd", "2026-11-30T04:30:00.000Z", "2026-11-30T05:00:00.000Z", "FREQ=SOMETIMES")
    assert titles(calendar_app.expand([odd], date(2026, 11, 30), date(2026, 12, 1))) == [("Mon 30 10:00", "Odd")]
    assert "couldn't read the repeat rule" in capsys.readouterr().out


@pytest.fixture
def mac(monkeypatch):
    sent = []
    events = [raw("Dentist", "2026-11-30T03:30:00.000Z", "2026-11-30T04:00:00.000Z", calendar="Home"),
              raw("Standup", "2026-11-30T04:30:00.000Z", "2026-11-30T05:00:00.000Z", calendar="me@gmail.com")]

    def run(script, args):
        sent.append((script, args))
        if script == calendar_app.LIST:
            return json.dumps([{"name": "Home", "writable": True}, {"name": "me@gmail.com", "writable": True}])
        wanted = args[0].split("\n") if args[0] else None
        return json.dumps([e for e in events if not wanted or e["calendar"] in wanted])

    monkeypatch.setattr(calendar_app, "available", lambda: True)
    monkeypatch.setattr(calendar_app, "_run", run)
    return sent


def test_the_app_is_on_by_default_on_a_mac_and_read_offline(mac, monkeypatch):
    monkeypatch.setattr("tools.state.offline", lambda: True)
    monkeypatch.setattr(agenda, "date", type("D", (date,), {"today": classmethod(lambda c: date(2026, 11, 30))}))
    out = agenda.calendar_events("today")
    assert "09:00-09:30  Dentist  [Home]" in out and "10:00-10:30  Standup  [me@gmail.com]" in out


def test_only_the_picked_calendars_are_read(mac):
    calendars.set_app(True, ["Home"], "")
    found, _ = calendars.events(date(2026, 11, 30), date(2026, 12, 1))
    assert [e["title"] for e in found] == ["Dentist"]
    assert mac[-1][1][0] == "Home"
    calendars.set_app(False, None, "")
    assert not calendars.configured()


def test_a_calendar_added_by_link_too_is_read_once(mac, monkeypatch):
    calendars._save([{"id": "a1", "name": "Work", "url": "https://e.com/a.ics", "source": "me@gmail.com"}])
    monkeypatch.setattr(calendars, "_calendar", lambda entry, fresh=False: pytest.fail("fetched a calendar the app holds"))
    found, problems = calendars.events(date(2026, 11, 30), date(2026, 12, 1))
    assert [e["title"] for e in found] == ["Dentist", "Standup"] and problems == []


def test_a_mac_that_says_no_is_explained(monkeypatch):
    import types
    monkeypatch.setattr(calendar_app, "_run", REAL_RUN)
    monkeypatch.setattr(calendar_app, "available", lambda: True)
    monkeypatch.setattr(calendar_app.subprocess, "run", lambda *a, **k: types.SimpleNamespace(
        returncode=1, stdout="", stderr="execution error: Error: Not authorized to send Apple events to Calendar. (-1743)"))
    found, problems = calendars.events(date(2026, 11, 30), date(2026, 12, 1))
    assert found == [] and "Automation" in problems[0]


def test_settings_lists_and_picks(client, mac):
    r = client.get("/connectors/calendar-app")
    assert r.json()["calendars"] == [{"name": "Home", "writable": True}, {"name": "me@gmail.com", "writable": True}]
    r = client.put("/connectors/calendar-app", json={"on": True, "names": ["Home"], "default": "Home"})
    assert r.json()["calendar_app"] == {"on": True, "names": ["Home"], "default": "Home", "available": True}
    assert client.get("/connectors").json()["calendar_app"]["names"] == ["Home"]
