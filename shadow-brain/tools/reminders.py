"""Reminders and repeating tasks, set from a chat and kept with the routines.

Dates are worked out here, not by the model: a small one gets "next Friday" or
"in 90 minutes" wrong. Each result says the day and time it really set."""
import re
from datetime import date, datetime, timedelta

import assistants
import routines

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
TIME_RE = re.compile(r"(\d{1,2})(?:[:.](\d{2}))?\s*([ap])?\.?(?:m\.?)?", re.I)
NAMED_TIMES = {"noon": "12:00", "midday": "12:00", "midnight": "00:00"}


class When(ValueError):
    pass


def _aid(session) -> str:
    return (session or {}).get("aid") or assistants.active_id()


def _time(text) -> str:
    words = str(text).strip().lower()
    if words in NAMED_TIMES:
        return NAMED_TIMES[words]
    found = TIME_RE.fullmatch(words)
    if not found:
        raise When(f"'{text}' isn't a time. Give one like 19:00 or 7pm")
    hour, minute, half = int(found[1]), int(found[2] or 0), found[3]
    if half:
        if not 1 <= hour <= 12:
            raise When(f"'{text}' isn't a time. Give one like 19:00 or 7pm")
        hour = hour % 12 + (12 if half == "p" else 0)
    elif found[2] is None:
        raise When(f"'{text}' could be morning or evening. Ask the user which, then give it like 7am or 19:00")
    if hour > 23 or minute > 59:
        raise When(f"'{text}' isn't a time. Give one like 19:00 or 7pm")
    return f"{hour:02d}:{minute:02d}"


def _weekday(word: str) -> int | None:
    return next((i for i, d in enumerate(DAYS) if len(word) >= 3 and d.startswith(word.rstrip("s") if word != d else d)), None)


def _day(text, time: str, now: datetime) -> date:
    words = re.sub(r"^(?:on|this|next|coming)\s+", "", str(text or "").strip().lower())
    today = now.date()
    if not words:
        return today if time > now.strftime("%H:%M") else today + timedelta(days=1)
    if words in ("today", "tonight"):
        return today
    if words == "tomorrow":
        return today + timedelta(days=1)
    wanted = _weekday(words)
    if wanted is not None:
        ahead = (wanted - today.weekday()) % 7
        return today + timedelta(days=ahead if ahead or time > now.strftime("%H:%M") else 7)
    try:
        return date.fromisoformat(words)
    except ValueError:
        raise When(f"'{text}' isn't a day. Give today, tomorrow, a weekday, or a date as YYYY-MM-DD") from None


def _repeat(text) -> list[int]:
    words = str(text).strip().lower()
    if re.fullmatch(r"(?:every ?day|daily|(?:every )?(?:morning|evening|night|afternoon))", words):
        return list(range(7))
    if words in ("weekdays", "every weekday", "weekday"):
        return [0, 1, 2, 3, 4]
    if words in ("weekends", "every weekend", "weekend"):
        return [5, 6]
    names = [w for w in re.split(r"[\s,/&]+", words) if w not in ("", "and", "every", "on", "weekly")]
    days = [_weekday(w) for w in names]
    if not days or None in days:
        raise When(f"'{text}' isn't something I can repeat. Give every day, weekdays, weekends, or days like 'mon, thu'")
    return sorted(set(days))


def _said(routine: dict, now: datetime) -> str:
    if routine.get("date"):
        on = date.fromisoformat(routine["date"])
        near = {0: "today, ", 1: "tomorrow, "}.get((on - now.date()).days, "")
        year = f" {on.year}" if on.year != now.year else ""
        return f"{near}{on:%A} {on.day} {on:%B}{year} at {routine['time']}"
    days = routine["days"]
    named = ("every day" if len(days) == 7 else "every weekday" if days == [0, 1, 2, 3, 4]
             else "every " + ", ".join(DAYS[d].capitalize() for d in days))
    return f"{named} at {routine['time']}"


def _off_note(routine: dict) -> str:
    return "" if routine["enabled"] else " (turned off)"


def _save(session, now: datetime, **fields) -> dict:
    return routines.upsert({"message": "", "newspaper": False, "days": [], "date": "", "remind": False,
                            "enabled": True, "aid": _aid(session), **fields}, now)


def remind(text: str, time: str = "", day: str = "", in_minutes: int | None = None, repeat: str = "",
           session=None, now: datetime | None = None) -> str:
    now = now or datetime.now()
    try:
        if in_minutes not in (None, "", 0):
            try:
                at = now + timedelta(minutes=int(in_minutes))
            except (TypeError, ValueError, OverflowError):
                raise When("in_minutes must be a whole number of minutes") from None
            # Kept to the minute, so round up: never early, never already passed.
            at = (at + timedelta(seconds=59)).replace(second=0, microsecond=0)
            when = {"time": at.strftime("%H:%M"), "date": at.date().isoformat()}
        elif not str(time or "").strip():
            raise When("there is no time. Ask the user what time")
        elif str(repeat or "").strip():
            when = {"time": _time(time), "days": _repeat(repeat)}
        else:
            clock = _time(time)
            when = {"time": clock, "date": _day(day, clock, now).isoformat()}
        saved = _save(session, now, name=text, remind=True, **when)
    except (When, routines.RoutineError) as e:
        return f"Error: {e}. Nothing was set."
    return f"Set. Shadow will remind the user \"{saved['name']}\" {_said(saved, now)}."


def repeat_task(name: str, task: str, time: str, repeat: str, session=None, now: datetime | None = None) -> str:
    now = now or datetime.now()
    try:
        saved = _save(session, now, name=name, message=task, time=_time(time), days=_repeat(repeat))
    except (When, routines.RoutineError) as e:
        return f"Error: {e}. Nothing was set."
    return (f"Set. Shadow will do \"{saved['name']}\" {_said(saved, now)}, and save each one as a new chat. "
            "Tools that need approval are skipped then, because nobody is there to approve them.")


def _mine(session) -> list[dict]:
    return [r for r in routines.load() if r["aid"] == _aid(session)]


def reminders_list(session=None) -> str:
    try:
        mine = _mine(session)
    except routines.RoutineError as e:
        return f"Error: {e}"
    if not mine:
        return "No reminders or repeating tasks are set."
    now = datetime.now()
    return "\n".join(f"- {r['name']}: {'reminder' if r.get('remind') else 'repeating task'}, {_said(r, now)}{_off_note(r)}"
                     for r in mine)


def reminders_remove(name: str, session=None) -> str:
    try:
        wanted = " ".join(str(name).lower().split())
        mine = _mine(session)
        found = [r for r in mine if r["name"].lower() == wanted] or [r for r in mine if wanted and wanted in r["name"].lower()]
        if not found:
            return f"Error: nothing called '{name}' is set. Call reminders_list for the names."
        if len(found) > 1:
            return ("Error: several match, so none was removed: "
                    + "; ".join(f"{r['name']} ({_said(r, datetime.now())})" for r in found) + ". Ask which one.")
        routines.remove(found[0]["id"])
    except routines.RoutineError as e:
        return f"Error: {e}"
    return f"Removed \"{found[0]['name']}\" ({_said(found[0], datetime.now())})."
