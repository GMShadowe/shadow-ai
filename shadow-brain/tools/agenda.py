"""calendar_events: what's on the user's calendars, read through
connectors/calendars.py.

An invitation can be sent by anyone, so its title and notes were written by
strangers: calendar_events counts as untrusted content
(tools.state.UNTRUSTED_TOOLS), like an email.
"""

import re
from datetime import date, datetime, timedelta

from connectors import calendars
from tools.state import offline

OFFLINE = ("Blocked: offline mode is on, and the calendars are read from their servers. "
           "Tell the user they can turn offline mode off in Settings - Privacy.")
MAX_DAYS = 31
MAX_EVENTS = 60
WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def _day(value: str, today: date) -> date | None:
    value = re.sub(r"^(?:next|this|on)\s+", "", str(value or "today").strip().lower())
    if value in ("", "today", "now"):
        return today
    if value == "tomorrow":
        return today + timedelta(days=1)
    if value == "yesterday":
        return today - timedelta(days=1)
    for i, name in enumerate(WEEKDAYS):
        if value in (name, name[:3]):
            return today + timedelta(days=(i - today.weekday()) % 7 or 7)
    try:
        return datetime.strptime(value[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _clock(moment: datetime) -> str:
    return moment.strftime("%H:%M")


def _line(e: dict, many: bool) -> str:
    if e["all_day"]:
        when = "all day"
    else:
        when = f"{_clock(e['start'])}-{_clock(e['end'])}"
        if e["end"].date() != e["start"].date():
            when += f" (ends {e['end'].strftime('%a %d %b')})"
    line = f"- {when}  {e['title']}"
    if many:
        line += f"  [{e['calendar']}]"
    if e["location"]:
        line += f"  · {e['location']}"
    if e["notes"]:
        line += f"\n  notes: {e['notes']}"
    return line


def _matches(e: dict, query: str) -> bool:
    words = query.lower().split()
    text = " ".join([e["title"], e["location"], e["notes"]]).lower()
    return all(w in text for w in words)


def calendar_events(start: str = "today", days: int = 1, query: str = "") -> str:
    if offline():
        return OFFLINE
    if not calendars.configured():
        return "Error: no calendar is added. Tell the user to add one in Settings - Connectors."
    today = date.today()
    first = _day(start, today)
    if first is None:
        return "Error: start must be today, tomorrow, a weekday name or YYYY-MM-DD."
    try:
        days = max(1, min(MAX_DAYS, int(days or 1)))
    except (TypeError, ValueError):
        return "Error: days must be a number from 1 to 31."
    found, problems = calendars.events(first, first + timedelta(days=days))
    if query.strip():
        found = [e for e in found if _matches(e, query)]
    last = first + timedelta(days=days - 1)
    span = first.strftime("%A %d %B %Y") + ("" if days == 1 else f" to {last.strftime('%A %d %B %Y')}")
    zone = datetime.now().astimezone().tzname()
    head = f"Calendar for {span}" + (f", matching '{query.strip()}'" if query.strip() else "") + f". Times are {zone}."
    lines = [head]
    if problems:
        lines.append("Couldn't read: " + "; ".join(problems))
    if not found:
        lines.append("Nothing on the calendar." if not problems else "Nothing found on the calendars that could be read.")
        return "\n".join(lines)
    many = len({e["calendar"] for e in found}) > 1
    current = None
    for e in found[:MAX_EVENTS]:
        day = max(e["start"].date(), first)
        if day != current:
            current = day
            lines.append("\n" + day.strftime("%A %d %B"))
        lines.append(_line(e, many))
    if len(found) > MAX_EVENTS:
        lines.append(f"\n{len(found) - MAX_EVENTS} more not shown. Ask for fewer days.")
    return "\n".join(lines)
