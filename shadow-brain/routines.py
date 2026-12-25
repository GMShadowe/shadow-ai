"""Routines: a message Shadow sends itself at a set time, each run a new chat.

They run only while the brain does. One missed because the computer was asleep
runs on waking if it is at most GRACE late, otherwise it waits for its next day.
Nobody is there to approve anything, so a tool set to Ask is refused.

A reminder ("remind") is kept here too: its name is what to say, no model runs,
and one with a "date" happens once, however late, and is then removed."""
import json
import os
import re
import subprocess
import sys
import threading
import uuid
from datetime import date, datetime, timedelta
from typing import Callable

import psutil

import assistants

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "routines.json")
MAX_ROUTINES = 10
MAX_REMINDERS = 50
MAX_NAME = 60
MAX_MESSAGE = 2000
# shortcut: a late run doesn't cross midnight; compare full datetimes if late-evening routines get missed.
GRACE = timedelta(hours=3)
CHECK_SECONDS = 30
LOW_BATTERY = 20
TIME_RE = re.compile(r"(?:[01]\d|2[0-3]):[0-5]\d")

_lock = threading.RLock()
_running: set[str] = set()


class RoutineError(ValueError):
    pass


def load() -> list[dict]:
    try:
        with open(PATH, "r", encoding="utf-8") as f:
            saved = json.load(f)
    except FileNotFoundError:
        return []
    except (json.JSONDecodeError, UnicodeDecodeError, OSError) as e:
        raise RoutineError(f"The routines file is damaged ({PATH}: {e}), so none will run. Fix it or move it aside.") from e
    if not isinstance(saved, list):
        raise RoutineError(f"The routines file should hold a list ({PATH}). Fix it or move it aside.")
    return saved


def _save(items: list[dict]) -> None:
    os.makedirs(os.path.dirname(PATH), exist_ok=True)
    assistants._write_json(PATH, items)
    os.chmod(PATH, 0o600)


def public() -> list[dict]:
    with _lock:
        return [{**r, "running": r["id"] in _running} for r in load()]


def _at(day: date, time: str) -> datetime:
    return datetime.combine(day, datetime.strptime(time, "%H:%M").time())


def _clean(new: dict, now: datetime) -> dict:
    name = " ".join(new["name"].split())[:MAX_NAME]
    message = new["message"].strip()
    if not name:
        raise RoutineError("Give the routine a name.")
    remind, once = bool(new.get("remind")), new.get("date") or ""
    if not remind and not message and not new["newspaper"]:
        raise RoutineError("Say what Shadow should do, or turn on the newspaper.")
    if len(message) > MAX_MESSAGE:
        raise RoutineError(f"Keep the message under {MAX_MESSAGE} characters.")
    if not TIME_RE.fullmatch(new["time"]):
        raise RoutineError("Pick a time, like 07:00.")
    days = sorted(set(new["days"]))
    if once:
        try:
            on = date.fromisoformat(once)
        except ValueError:
            raise RoutineError("Pick a date, like 2027-01-05.") from None
        if _at(on, new["time"]) <= now:
            raise RoutineError(f"{once} at {new['time']} has already passed. It is {now:%Y-%m-%d %H:%M} now.")
        once, days = on.isoformat(), [on.weekday()]
    if not days or any(d not in range(7) for d in days):
        raise RoutineError("Pick at least one day.")
    if new["aid"] not in assistants.list_ids():
        raise RoutineError("That assistant doesn't exist any more.")
    # Saved after today's time, it starts on its next day instead of at once.
    passed = now.strftime("%H:%M") >= new["time"]
    return {"id": new.get("id") or uuid.uuid4().hex[:8], "name": name, "message": message,
            "newspaper": new["newspaper"], "time": new["time"], "days": days, "aid": new["aid"],
            "enabled": new["enabled"], "remind": remind, "date": once,
            "last": now.date().isoformat() if passed else None}


def upsert(new: dict, now: datetime | None = None) -> dict:
    with _lock:
        items = load()
        at = next((i for i, r in enumerate(items) if r["id"] == new.get("id")), None)
        if new.get("id") and at is None:
            raise RoutineError("That routine doesn't exist any more.")
        remind = bool(new.get("remind"))
        most, what = (MAX_REMINDERS, "reminders") if remind else (MAX_ROUTINES, "routines")
        if at is None and sum(bool(r.get("remind")) == remind for r in items) >= most:
            raise RoutineError(f"You can have up to {most} {what}. Remove one first.")
        routine = _clean(new, now or datetime.now())
        if at is None:
            items.append(routine)
        else:
            items[at] = routine
        _save(items)
        return routine


def remove(rid: str) -> bool:
    with _lock:
        items = load()
        kept = [r for r in items if r["id"] != rid]
        if len(kept) == len(items):
            return False
        _save(kept)
        return True


def forget_assistant(aid: str) -> None:
    with _lock:
        items = load()
        kept = [r for r in items if r["aid"] != aid]
        if len(kept) != len(items):
            _save(kept)


def due(now: datetime) -> list[dict]:
    today = now.date().isoformat()
    ready = []
    for r in load():
        if r.get("date"):
            if r["enabled"] and now >= _at(date.fromisoformat(r["date"]), r["time"]):
                ready.append(r)
            continue
        late = now - _at(now.date(), r["time"])
        if (r["enabled"] and now.weekday() in r["days"] and r["last"] != today
                and timedelta(0) <= late <= GRACE):
            ready.append(r)
    return ready


def enough_power() -> bool:
    battery = psutil.sensors_battery()
    return battery is None or bool(battery.power_plugged) or battery.percent >= LOW_BATTERY


def _notify(text: str) -> None:
    if sys.platform != "darwin":
        return
    script = 'on run argv\ndisplay notification (item 1 of argv) with title "Shadow"\nend run'
    try:
        subprocess.run(["osascript", "-e", script, text],
                       capture_output=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError) as e:
        print(f"[routines] couldn't show a notification: {e}")


def run(routine: dict, turn: Callable[[dict], None]) -> bool:
    """Runs it here, on the caller's thread. False if it is already running."""
    with _lock:
        if routine["id"] in _running:
            return False
        _running.add(routine["id"])
    try:
        print(f"[routines] running {routine['name']!r}")
        turn(routine)
        # The name only: a notification can show on a locked screen.
        _notify(routine["name"] if routine.get("remind") else f"{routine['name']} has run. Open Shadow to see it.")
    except Exception as e:
        print(f"[routines] {routine['name']!r} failed: {type(e).__name__}: {e}")
    finally:
        with _lock:
            _running.discard(routine["id"])
    return True


def tick(turn: Callable[[dict], None], now: datetime | None = None) -> None:
    now = now or datetime.now()
    ready = due(now)
    if ready and not enough_power():
        ready = [r for r in ready if r.get("remind")]
    for routine in ready:
        with _lock:
            items = load()
            current = next((r for r in items if r["id"] == routine["id"]), None)
            if current is None or not current["enabled"]:
                continue
            # Marked first, so one that fails isn't tried again every 30 seconds.
            current["last"] = now.date().isoformat()
            _save([r for r in items if r is not current] if current.get("date") else items)
        run(current, turn)


def watch(turn: Callable[[dict], None], stop: threading.Event) -> None:
    while not stop.wait(CHECK_SECONDS):
        try:
            tick(turn)
        except Exception as e:
            print(f"[routines] couldn't check what is due: {e}")
