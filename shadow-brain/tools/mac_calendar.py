"""Adding, moving and deleting events through the Mac's Calendar app, so any
account added to the Mac (Google, iCloud, Exchange) can be changed without a
password or a sign-in of Shadow's own.

Like the media tool it runs outside run_command's sandbox, which refuses
Apple Events. The scripts are fixed: everything the model sends arrives as
osascript's argv and is only ever compared or stored, never run.

Reading stays with connectors/calendars.py: Calendar's AppleScript finds only
the first occurrence of a repeating event, so "what's on Monday" would miss a
weekly meeting. For the same reason a single occurrence of a repeating event
can't be moved or deleted here.
"""

import platform
import re
import subprocess
from datetime import date, datetime, timedelta

from tools.agenda import _day

TIMEOUT_S = 30
DEFAULT_MINUTES = 60
NOT_ALLOWED = ("macOS hasn't let Shadow control Calendar yet. Tell the user to allow it in the prompt macOS shows, "
               "or in System Settings - Privacy & Security - Automation, then try again.")
TIME_RE = re.compile(r"^(\d{1,2})(?::(\d{2}))?\s*(am|pm)?$", re.I)

HELPERS = """
on mkdate(y, m, d, secs)
  set dt to current date
  set day of dt to 1
  set year of dt to (y as integer)
  set month of dt to (m as integer)
  set day of dt to (d as integer)
  set time of dt to (secs as integer)
  return dt
end mkdate

on clock(dt)
  set h to hours of dt
  set mi to minutes of dt
  set mm to mi as text
  if mi < 10 then set mm to "0" & mm
  return (h as text) & ":" & mm
end clock

on pickCalendars(calName)
  tell application "Calendar"
    if calName is "" then return every calendar whose writable is true
    set found to every calendar whose name is calName
    if found is {} then error "NOCAL"
    return found
  end tell
end pickCalendars

on findEvents(calName, t, dayStart, secs)
  set dayEnd to dayStart + 86400
  set matches to {}
  tell application "Calendar"
    repeat with c in my pickCalendars(calName)
      set matches to matches & (every event of c whose summary contains t and start date ≥ dayStart and start date < dayEnd)
    end repeat
  end tell
  if (secs as integer) ≥ 0 then
    set exact to {}
    repeat with ev in matches
      tell application "Calendar" to set s to start date of ev
      if (time of s) = (secs as integer) then set end of exact to ev
    end repeat
    set matches to exact
  end if
  if (count of matches) = 0 then error "NOTFOUND"
  if (count of matches) > 1 then
    set listed to ""
    repeat with ev in matches
      tell application "Calendar" to set listed to listed & my clock(start date of ev) & " " & (summary of ev) & "; "
    end repeat
    error "MANY " & listed
  end if
  return item 1 of matches
end findEvents
"""

ADD = HELPERS + """
on run argv
  set {calName, t, y1, m1, d1, s1, y2, m2, d2, s2, allDay, loc, notes} to argv
  set startAt to mkdate(y1, m1, d1, s1)
  set endAt to mkdate(y2, m2, d2, s2)
  tell application "Calendar"
    if calName is "" then
      set target to first calendar whose writable is true
    else
      set cals to every calendar whose name is calName
      if cals is {} then error "NOCAL"
      set target to item 1 of cals
      if writable of target is false then error "READONLY"
    end if
    make new event at end of events of target with properties {summary:t, start date:startAt, end date:endAt, allday event:(allDay is "1"), location:loc, description:notes}
    return name of target
  end tell
end run
"""

MOVE = HELPERS + """
on run argv
  set {calName, t, y, m, d, secs, y1, m1, d1, s1, y2, m2, d2, s2} to argv
  set ev to findEvents(calName, t, mkdate(y, m, d, 0), secs)
  set newStart to mkdate(y1, m1, d1, s1)
  tell application "Calendar"
    set oldStart to start date of ev
    if (s2 as integer) < 0 then
      set newEnd to newStart + ((end date of ev) - oldStart)
    else
      set newEnd to mkdate(y2, m2, d2, s2)
    end if
    if newStart ≥ oldStart then
      set end date of ev to newEnd
      set start date of ev to newStart
    else
      set start date of ev to newStart
      set end date of ev to newEnd
    end if
    return (summary of ev) & " now " & my clock(newStart) & "-" & my clock(newEnd)
  end tell
end run
"""

DELETE = HELPERS + """
on run argv
  set {calName, t, y, m, d, secs} to argv
  set ev to findEvents(calName, t, mkdate(y, m, d, 0), secs)
  tell application "Calendar"
    set said to (summary of ev) & " at " & my clock(start date of ev)
    delete ev
  end tell
  return said
end run
"""

NAMES = """
set AppleScript's text item delimiters to linefeed
tell application "Calendar" to set found to name of every calendar whose writable is true
return found as text
"""


class Unclear(Exception):
    pass


def _clock(text: str) -> int | None:
    """Seconds after midnight for '15:00', '3pm' or '3:30 pm'."""
    found = TIME_RE.match(str(text or "").strip())
    if not found:
        return None
    hours, minutes, half = int(found.group(1)), int(found.group(2) or 0), (found.group(3) or "").lower()
    if half:
        if not 1 <= hours <= 12:
            return None
        hours = hours % 12 + (12 if half == "pm" else 0)
    if hours > 23 or minutes > 59:
        return None
    return hours * 3600 + minutes * 60


def _moment(text: str, today: date) -> tuple[date, int | None]:
    """A day and, if one was given, a time: '2026-12-02 15:00',
    '2026-12-02T15:00', 'tomorrow 3pm', 'friday', '2026-12-02'."""
    text = str(text or "").strip()
    if re.match(r"\d{4}-\d\d-\d\dT", text):
        text = text.replace("T", " ", 1)
    text = re.sub(r"\s+", " ", text)
    if not text:
        raise Unclear("a day is needed")
    parts = text.rsplit(" ", 1)
    if len(parts) == 2 and parts[1].lower() in ("am", "pm"):
        parts = text.rsplit(" ", 2)
        parts = [parts[0], parts[1] + parts[2]] if len(parts) == 3 else [text]
    if len(parts) == 2 and _clock(parts[1]) is not None:
        day = _day(parts[0], today)
        if day is not None:
            return day, _clock(parts[1])
    day = None if re.search(r"\d:\d|\d\s*(?:am|pm)\b", text, re.I) else _day(text, today)
    if day is None:
        raise Unclear(f"couldn't read '{text}' as a day: use YYYY-MM-DD HH:MM, or like 'tomorrow 15:00'")
    return day, None


def _parts(day: date, secs: int) -> list[str]:
    return [str(day.year), str(day.month), str(day.day), str(secs)]


def _flat(text: str, limit: int) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def _run(script: str, args: list[str]) -> tuple[bool, str]:
    try:
        done = subprocess.run(["osascript", "-", *args], input=script, capture_output=True, text=True,
                              timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return False, f"Calendar didn't answer within {TIMEOUT_S} seconds."
    except OSError as e:
        return False, f"couldn't run osascript: {e}"
    if done.returncode != 0:
        return False, (done.stderr or done.stdout).strip() or "no reason given"
    return True, done.stdout.strip()


def _calendar_names() -> str:
    ok, said = _run(NAMES, [])
    return ", ".join(said.splitlines()) if ok else "(couldn't list them)"


class NoTarget(Exception):
    pass


def app_names() -> list[str]:
    ok, said = _run(NAMES, [])
    if not ok:
        raise NoTarget(_explain(said, "", "").removeprefix("Error: "))
    return [n for n in said.splitlines() if n.strip()]


def match(entry: dict, names: list[str]) -> str | None:
    """The Calendar app's name for a calendar Shadow reads. Google's feed is
    named the way Calendar shows that calendar, so the feed's own name is
    tried first, then the name the user gave it."""
    lowered = {n.strip().lower(): n for n in names}
    for wanted in (entry.get("source"), entry.get("name")):
        if wanted and wanted.strip().lower() in lowered:
            return lowered[wanted.strip().lower()]
    return None


def _targets(calendar: str) -> list[str]:
    """Only the calendars Shadow reads can be changed, so what it writes is
    what it reads back. Writing anywhere else (the Mac's default calendar is
    often iCloud) made an event the user's calendar never showed."""
    from connectors import calendars
    held = calendars.calendars()
    if not held:
        raise NoTarget("no calendar is added in Settings - Connectors, so Shadow couldn't read back what it "
                       "writes. Tell the user to add their calendar there first.")
    wanted = str(calendar or "").strip().lower()
    if wanted:
        chosen = [c for c in held if wanted in (c["name"].lower(), str(c.get("source") or "").lower())]
        if not chosen:
            raise NoTarget(f"'{calendar}' isn't one of the user's calendars. They are: "
                           f"{', '.join(c['name'] for c in held)}. Leave calendar out to use {held[0]['name']}.")
        held = chosen
    names = app_names()
    found = [m for m in (match(c, names) for c in held) if m]
    if not found:
        which = ", ".join(c["name"] for c in held)
        raise NoTarget(f"{which} isn't in the Mac's Calendar app, so Shadow can't change it. Tell the user to add "
                       "that account in System Settings - Internet Accounts, or to make the change in their "
                       f"calendar app. The Calendar app has: {', '.join(names) or 'no calendars that can be changed'}.")
    return found


def _explain(said: str, calendar: str, title: str) -> str:
    if "-1743" in said or "Not authorized" in said:
        return "Error: " + NOT_ALLOWED
    if "NOCAL" in said:
        return f"Error: the Calendar app has no calendar called '{calendar}'. It has: {_calendar_names()}."
    if "READONLY" in said:
        return f"Error: '{calendar}' can't be changed (it's read-only). The ones that can: {_calendar_names()}."
    if "NOTFOUND" in said:
        return (f"Error: no event with '{title}' in its title on that day. Read the calendar with calendar_events "
                "and use the title and day exactly as it gives them. A repeating event can't be changed here: "
                "tell the user to change it in the Calendar app.")
    many = re.search(r"MANY (.*)", said)
    if many:
        return (f"Error: more than one event matches: {many.group(1).strip('; ')}. Call again with at set to "
                "the start time of the one meant.")
    return f"Error: Calendar answered: {said}"


def _mac_only() -> str | None:
    if platform.system() != "Darwin":
        return ("Error: changing a calendar works on macOS only, through the Calendar app. Tell the user to "
                "change it in their calendar app.")
    return None


def _forget_cached() -> None:
    from connectors import calendars
    calendars._cache.clear()


def _window(start: str, end: str, today: date) -> tuple[date, int, date, int, bool]:
    day, secs = _moment(start, today)
    if secs is None:
        last = _moment(end, today)[0] if str(end or "").strip() else day
        if last < day:
            raise Unclear("the end is before the start")
        return day, 0, last + timedelta(days=1), 0, True
    begins = datetime.combine(day, datetime.min.time()) + timedelta(seconds=secs)
    if not str(end or "").strip():
        ends = begins + timedelta(minutes=DEFAULT_MINUTES)
    else:
        end_secs = _clock(end)
        if end_secs is not None:
            ends = datetime.combine(day, datetime.min.time()) + timedelta(seconds=end_secs)
        else:
            end_day, end_secs = _moment(end, today)
            ends = datetime.combine(end_day, datetime.min.time()) + timedelta(seconds=end_secs or 0)
    if ends <= begins:
        raise Unclear("the end must be after the start")
    return (begins.date(), begins.hour * 3600 + begins.minute * 60, ends.date(),
            ends.hour * 3600 + ends.minute * 60, False)


def _when(first: date, s1: int, last: date, s2: int, all_day: bool) -> str:
    if all_day:
        final = last - timedelta(days=1)
        return first.strftime("%a %d %b") + ("" if final == first else f" to {final.strftime('%a %d %b')}") + ", all day"
    hm = lambda s: f"{s // 3600:02d}:{s % 3600 // 60:02d}"
    tail = hm(s2) if last == first else f"{last.strftime('%a %d %b')} {hm(s2)}"
    return f"{first.strftime('%a %d %b')} {hm(s1)}-{tail}"


def _in_turn(script: str, calendar: str, args: list[str]) -> tuple[bool, str]:
    """Runs a find-then-change script on each calendar Shadow reads until
    one holds the event."""
    try:
        targets = _targets(calendar)
    except NoTarget as e:
        return False, f"Error: {e}"
    said = "NOTFOUND"
    for target in targets:
        ok, said = _run(script, [target, *args])
        if ok:
            return True, said
        if "NOTFOUND" not in said:
            break
    return False, _explain(said, targets[-1], args[0])


def calendar_add(title: str, start: str, end: str = "", calendar: str = "", location: str = "", notes: str = "") -> str:
    refused = _mac_only()
    if refused:
        return refused
    title = _flat(title, 200)
    if not title:
        return "Error: give the event a title."
    try:
        first, s1, last, s2, all_day = _window(start, end, date.today())
    except Unclear as e:
        return f"Error: {e}."
    try:
        target = _targets(calendar)[0]
    except NoTarget as e:
        return f"Error: {e}"
    ok, said = _run(ADD, [target, title, *_parts(first, s1), *_parts(last, s2),
                          "1" if all_day else "0", _flat(location, 200), str(notes or "")[:2000]])
    if not ok:
        return _explain(said, target, title)
    _forget_cached()
    return (f"Added '{title}' to {said or 'the calendar'}: {_when(first, s1, last, s2, all_day)}. "
            "It can take a few minutes to show in calendar_events.")


def calendar_move(title: str, day: str, new_start: str, new_end: str = "", at: str = "", calendar: str = "") -> str:
    refused = _mac_only()
    if refused:
        return refused
    title = _flat(title, 200)
    today = date.today()
    try:
        on = _moment(day, today)[0]
        exact = _clock(at) if str(at or "").strip() else -1
        if exact is None:
            raise Unclear("at must be a time like 15:00")
        start_day, start_secs = _moment(new_start, today)
        if start_secs is None:
            raise Unclear("new_start needs a time, like 'friday 15:00'")
        if str(new_end or "").strip():
            end_secs = _clock(new_end)
            end_day = start_day
            if end_secs is None:
                end_day, end_secs = _moment(new_end, today)
            end = _parts(end_day, end_secs or 0)
        else:
            end = _parts(start_day, -1)
    except Unclear as e:
        return f"Error: {e}."
    if not title:
        return "Error: give the title of the event to move."
    ok, said = _in_turn(MOVE, calendar, [title, *_parts(on, exact), *_parts(start_day, start_secs), *end])
    if not ok:
        return said
    _forget_cached()
    return f"Moved: {said}, {start_day.strftime('%a %d %b')}."


def calendar_delete(title: str, day: str, at: str = "", calendar: str = "") -> str:
    refused = _mac_only()
    if refused:
        return refused
    title = _flat(title, 200)
    if not title:
        return "Error: give the title of the event to delete."
    try:
        on = _moment(day, date.today())[0]
        exact = _clock(at) if str(at or "").strip() else -1
        if exact is None:
            raise Unclear("at must be a time like 15:00")
    except Unclear as e:
        return f"Error: {e}."
    ok, said = _in_turn(DELETE, calendar, [title, *_parts(on, exact)])
    if not ok:
        return said
    _forget_cached()
    return f"Deleted {said} on {on.strftime('%a %d %b')}."


def _first_calendar() -> str:
    from connectors import calendars
    try:
        held = calendars.calendars()
    except calendars.CalendarError:
        held = []
    return f"your {held[0]['name']} calendar" if held else "your calendar"


def describe_add(title: str = "", start: str = "", end: str = "", calendar: str = "", location: str = "",
                 notes: str = "") -> str:
    try:
        when = _when(*_window(start, end, date.today()))
    except Unclear as e:
        return f"This can't run as written: {e}."
    where = f" at {_flat(location, 80)}" if str(location or "").strip() else ""
    return f"Adds \"{_flat(title, 120)}\" to {calendar or _first_calendar()}: {when}{where}."


def describe_move(title: str = "", day: str = "", new_start: str = "", new_end: str = "", at: str = "",
                  calendar: str = "") -> str:
    to = f"{new_start}" + (f" to {new_end}" if new_end else " (same length)")
    return f"Moves \"{_flat(title, 120)}\" on {day}{f' at {at}' if at else ''} to {to}."


def describe_delete(title: str = "", day: str = "", at: str = "", calendar: str = "") -> str:
    return (f"Deletes \"{_flat(title, 120)}\" on {day}{f' at {at}' if at else ''} from "
            f"{calendar or 'the calendars Shadow reads'}. Anyone invited may be told it was cancelled.")
