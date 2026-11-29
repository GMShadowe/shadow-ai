"""Calendars, read through their private iCal addresses (Google's "secret
address in iCal format", Outlook's published ICS link, any .ics feed).

Read-only on purpose: an iCal address can't change anything, so nothing here
can move a meeting. But the address is a credential, since anyone holding it
reads the calendar, so it lives in data/calendar.json at 0600 and public()
shows only its host.
"""

import json
import os
import re
import secrets
import tempfile
import threading
import time
from datetime import date, datetime, timedelta

import icalendar
import recurring_ical_events

import netguard
from connectors import calendar_app

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(BASE_DIR, "data", "calendar.json")
MAX_CALENDARS = 5
MAX_BYTES = 8 * 1024 * 1024
TIMEOUT = 20
CACHE_S = 10 * 60
NAME_MAX = 40

HELP = {
    "google": "Google Calendar on the web - Settings - pick the calendar - Integrate calendar - "
              "Secret address in iCal format.",
    "outlook": "Outlook on the web - Settings - Calendar - Shared calendars - Publish a calendar - "
               "Can view all details - the ICS link.",
    "icloud": "iCloud can only share a calendar publicly (Calendar - share - Public Calendar), which "
              "anyone with the link can read. Use it only if that's fine.",
}

_cache: dict[str, tuple[float, icalendar.Calendar]] = {}
_lock = threading.Lock()


class CalendarError(Exception):
    """Something the user can act on, worded for them."""


def _file() -> dict:
    if not os.path.exists(PATH):
        return {}
    try:
        with open(PATH, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise CalendarError(f"Couldn't read {os.path.basename(PATH)}: {e}. Remove the calendars and add them again.") from e
    return data if isinstance(data, dict) else {}


def _load() -> list[dict]:
    found = _file().get("calendars")
    return [c for c in found if isinstance(c, dict) and c.get("url")] if isinstance(found, list) else []


def app_config() -> dict:
    """The Mac's Calendar app as a source: on unless turned off, every
    calendar unless some were picked (names), and where new events go."""
    raw = _file().get("app")
    raw = raw if isinstance(raw, dict) else {}
    names = raw.get("names")
    return {"on": calendar_app.available() and raw.get("on", True) is not False,
            "names": [str(n) for n in names] if isinstance(names, list) else None,
            "default": str(raw.get("default") or "")}


def set_app(on: bool, names: list[str] | None, default: str) -> dict:
    if names is not None:
        names = [re.sub(r"\s+", " ", str(n)).strip()[:200] for n in names if str(n).strip()][:50]
    _write(_load(), {"on": bool(on), "names": names, "default": str(default or "").strip()[:200]})
    return app_config()


def _save(calendars: list[dict]) -> None:
    _write(calendars, _file().get("app"))


def _write(calendars: list[dict], app: dict | None) -> None:
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(PATH), prefix=".calendar-", suffix=".json")
    data = {"calendars": calendars}
    if app is not None:
        data["app"] = app
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        # The addresses read the calendars, so only this user may read them.
        os.chmod(tmp, 0o600)
        os.replace(tmp, PATH)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def calendars() -> list[dict]:
    """Full entries, addresses included. Internal use only."""
    return _load()


def configured() -> bool:
    try:
        return bool(_load()) or app_config()["on"]
    except CalendarError as e:
        print(f"[calendar] {e}")
        return False


def _host(url: str) -> str:
    return re.sub(r"^https://([^/:]+).*$", r"\1", url)


def public() -> list[dict]:
    return [{"id": c["id"], "name": c["name"], "host": _host(c["url"])} for c in _load()]


def hosts() -> list[str]:
    try:
        return sorted({_host(c["url"]) for c in _load()})
    except CalendarError:
        return []


def clean_url(url: str) -> str:
    url = str(url or "").strip()
    if url.lower().startswith("webcal://"):
        url = "https://" + url[len("webcal://"):]
    if not url.lower().startswith("https://"):
        raise CalendarError("Paste the calendar's iCal address. It starts with https:// or webcal://.")
    if re.search(r"\s", url):
        raise CalendarError("That address has spaces in it. Copy it again in one piece.")
    if "calendar.google.com" in url and "/ical/" not in url:
        raise CalendarError("That's a Google Calendar page, not its iCal address. In the calendar's settings, "
                            "copy 'Secret address in iCal format' instead.")
    return url


def _fetch(url: str) -> icalendar.Calendar:
    try:
        resp = netguard.request("GET", url, headers={"User-Agent": "Shadow", "Accept": "text/calendar"},
                                max_bytes=MAX_BYTES, timeout=TIMEOUT)
    except netguard.Blocked as e:
        raise CalendarError(f"Shadow won't fetch that address: {e}.") from e
    except Exception as e:
        raise CalendarError(f"Couldn't reach {_host(url)}: {e}") from e
    if resp.status in (401, 403, 404):
        raise CalendarError(f"{_host(url)} answered {resp.status}: the address is wrong or was reset. "
                            "Copy it again from the calendar's settings.")
    if resp.status != 200:
        raise CalendarError(f"{_host(url)} answered {resp.status}.")
    if resp.truncated:
        raise CalendarError(f"That calendar is over {MAX_BYTES // (1024 * 1024)} MB, too big to read.")
    if b"BEGIN:VCALENDAR" not in resp.body[:4096]:
        raise CalendarError("That address gave back a web page, not a calendar. Copy the iCal (.ics) address.")
    try:
        return icalendar.Calendar.from_ical(resp.body)
    except Exception as e:
        raise CalendarError(f"Couldn't read that calendar: {e}") from e


def _calendar(entry: dict, fresh: bool = False) -> icalendar.Calendar:
    with _lock:
        held = _cache.get(entry["id"])
    if held and not fresh and time.monotonic() - held[0] < CACHE_S:
        return held[1]
    cal = _fetch(entry["url"])
    with _lock:
        _cache[entry["id"]] = (time.monotonic(), cal)
    return cal


def _local(value) -> tuple[datetime, bool]:
    if isinstance(value, datetime):
        return value.astimezone(), False
    return datetime(value.year, value.month, value.day).astimezone(), True


def _text(component, key: str, limit: int) -> str:
    raw = component.get(key)
    if raw is None:
        return ""
    text = re.sub(r"\s+", " ", str(raw)).strip()
    return text[:limit] + ("…" if len(text) > limit else "")


def _events_of(cal: icalendar.Calendar, name: str, start: date, end: date) -> list[dict]:
    out = []
    for e in recurring_ical_events.of(cal).between(start, end):
        if str(e.get("STATUS", "")).upper() == "CANCELLED":
            continue
        begins, all_day = _local(e.DTSTART)
        ends = _local(e.DTEND)[0] if e.get("DTEND") else begins
        out.append({"calendar": name, "title": _text(e, "SUMMARY", 120) or "(no title)",
                    "start": begins, "end": ends, "all_day": all_day,
                    "location": _text(e, "LOCATION", 120), "notes": _text(e, "DESCRIPTION", 200)})
    return out


def events(start: date, end: date) -> tuple[list[dict], list[str]]:
    """Every event between two days across the calendars, soonest first, and
    a line for each calendar that couldn't be read."""
    from tools.state import offline
    found, problems, read_in_app = [], [], []
    app = app_config()
    if app["on"] and app["names"] != []:
        try:
            names = calendar_app.list_calendars()
            read_in_app = [c["name"] for c in names if app["names"] is None or c["name"] in app["names"]]
            found += calendar_app.read(app["names"], start, end)
        except calendar_app.AppError as e:
            problems.append(f"the Calendar app: {e}")
    for entry in _load():
        if _matching(entry, read_in_app):
            continue
        if offline():
            problems.append(f"{entry['name']}: offline mode is on, and this calendar is read from its server")
            continue
        try:
            found += _events_of(_calendar(entry), entry["name"], start, end)
        except CalendarError as e:
            problems.append(f"{entry['name']}: {e}")
    found.sort(key=lambda e: (e["start"], not e["all_day"], e["title"]))
    return found, problems


def _name(name: str, cal: icalendar.Calendar) -> str:
    name = re.sub(r"\s+", " ", str(name or "")).strip()
    if not name:
        name = re.sub(r"\s+", " ", str(cal.get("X-WR-CALNAME") or "")).strip() or "Calendar"
    return name[:NAME_MAX]


def _upcoming(cal: icalendar.Calendar) -> int:
    today = date.today()
    return len(_events_of(cal, "", today, today + timedelta(days=7)))


def add(name: str, url: str) -> tuple[list[dict], dict]:
    """Reads the calendar first and stores nothing that can't be read."""
    url = clean_url(url)
    held = _load()
    if any(c["url"] == url for c in held):
        raise CalendarError("That calendar is already added.")
    if len(held) >= MAX_CALENDARS:
        raise CalendarError(f"Shadow reads up to {MAX_CALENDARS} calendars. Remove one first.")
    cal = _fetch(url)
    entry = {"id": secrets.token_hex(4), "name": _name(name, cal), "url": url,
             "source": re.sub(r"\s+", " ", str(cal.get("X-WR-CALNAME") or "")).strip()[:200]}
    _save(held + [entry])
    with _lock:
        _cache[entry["id"]] = (time.monotonic(), cal)
    return public(), {"id": entry["id"], "name": entry["name"], "next_week": _upcoming(cal), **_on_this_mac(entry)}


def _matching(entry: dict, names: list[str]) -> str | None:
    """The Calendar app's name for a calendar added by link. Google's feed is
    named the way Calendar shows that calendar, so the feed's own name is
    tried first, then the name the user gave it. A calendar read both ways
    is read once, from the app."""
    lowered = {n.strip().lower(): n for n in names}
    for wanted in (entry.get("source"), entry.get("name")):
        if wanted and wanted.strip().lower() in lowered:
            return lowered[wanted.strip().lower()]
    return None


def _on_this_mac(entry: dict) -> dict:
    """Whether the Calendar app holds this calendar, so Shadow can change it.
    Asking makes macOS show its Automation prompt, which is the moment to."""
    if not calendar_app.available():
        return {}
    try:
        names = [c["name"] for c in calendar_app.list_calendars() if c["writable"]]
    except calendar_app.AppError as e:
        return {"app_calendar": None, "app_problem": str(e)}
    found = _matching(entry, names)
    return {"app_calendar": found,
            "app_problem": None if found else "Not in the Mac's Calendar app, so Shadow can only read it. Add the "
                                              "account in System Settings - Internet Accounts to change it here."}


def check(cid: str) -> dict:
    entry = next((c for c in _load() if c["id"] == cid), None)
    if not entry:
        raise CalendarError("That calendar isn't added any more.")
    return {"id": cid, "name": entry["name"], "next_week": _upcoming(_calendar(entry, fresh=True)),
            **_on_this_mac(entry)}


def remove(cid: str) -> list[dict]:
    held = _load()
    _save([c for c in held if c["id"] != cid])
    with _lock:
        _cache.pop(cid, None)
    return public()
