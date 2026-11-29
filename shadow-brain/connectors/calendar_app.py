"""Reading the Mac's Calendar app: every account added to the Mac (iCloud,
Google, Exchange) with no address or password of Shadow's, and nothing
leaves the computer, so offline mode doesn't stop it.

Calendar's scripting returns a repeating event once, as its first
occurrence with its rule ("FREQ=WEEKLY;BYDAY=MO"), so asked for Monday it
would miss the weekly standup. So the reader takes each calendar's events in
bulk and works out the occurrences here, with dateutil, skipping the dates
the event excludes. An occurrence moved by hand comes back as an event of
its own with the same uid; the regular one on that day is then dropped.

The scripts are fixed JavaScript for Automation; what comes from outside
arrives as argv.
"""

import json
import platform
import re
import subprocess
from datetime import date, datetime, timedelta, timezone

from dateutil.rrule import rrulestr

TIMEOUT_S = 45
NOT_ALLOWED = ("macOS hasn't let Shadow use the Calendar app yet. Allow it in the prompt macOS shows, or in "
               "System Settings - Privacy & Security - Automation, then try again.")

LIST = """
function run(argv) {
  const app = Application('Calendar');
  return JSON.stringify(app.calendars().map(c => ({name: c.name(), writable: c.writable()})));
}
"""

READ = """
function grab(specifier, name, count) {
  try { return specifier[name](); } catch (e) { return new Array(count).fill(null); }
}
function run(argv) {
  const app = Application('Calendar');
  const wanted = argv[0] ? argv[0].split('\\n') : null;
  const from = new Date(argv[1]), to = new Date(argv[2]);
  const out = [];
  for (const c of app.calendars()) {
    const name = c.name();
    if (wanted && !wanted.includes(name)) continue;
    const ev = c.events;
    const starts = ev.startDate(), n = starts.length;
    if (!n) continue;
    const ends = grab(ev, 'endDate', n), rules = grab(ev, 'recurrence', n);
    const titles = grab(ev, 'summary', n), places = grab(ev, 'location', n), allDay = grab(ev, 'alldayEvent', n);
    const uids = grab(ev, 'uid', n), notes = grab(ev, 'description', n), skipped = grab(ev, 'excludedDates', n);
    const status = grab(ev, 'status', n);
    for (let i = 0; i < n; i++) {
      const rule = rules[i] || '';
      const end = ends[i] || starts[i];
      if (starts[i] >= to) continue;
      if (!rule && end <= from) continue;
      out.push({calendar: name, uid: uids[i] || '', title: titles[i] || '', start: starts[i].toISOString(),
                end: end.toISOString(), all_day: !!allDay[i], location: places[i] || '',
                notes: String(notes[i] || '').slice(0, 400), rule: rule, status: String(status[i] || ''),
                excluded: (skipped[i] || []).map(d => d.toISOString())});
    }
  }
  return JSON.stringify(out);
}
"""


class AppError(Exception):
    """Something the user can act on, worded for them."""


def available() -> bool:
    return platform.system() == "Darwin"


def _run(script: str, args: list[str]) -> str:
    try:
        done = subprocess.run(["osascript", "-l", "JavaScript", "-", *args], input=script, capture_output=True,
                              text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired as e:
        raise AppError(f"the Calendar app didn't answer within {TIMEOUT_S} seconds.") from e
    except OSError as e:
        raise AppError(f"couldn't run osascript: {e}") from e
    if done.returncode != 0:
        said = (done.stderr or done.stdout).strip()
        if "-1743" in said or "Not authorized" in said or "not allowed" in said.lower():
            raise AppError(NOT_ALLOWED)
        raise AppError(f"the Calendar app answered: {said or 'no reason given'}")
    return done.stdout.strip()


def list_calendars() -> list[dict]:
    """Every calendar in the app, with whether it can be changed."""
    if not available():
        return []
    try:
        found = json.loads(_run(LIST, []) or "[]")
    except ValueError as e:
        raise AppError(f"the Calendar app's answer couldn't be read: {e}") from e
    return [{"name": str(c.get("name") or ""), "writable": bool(c.get("writable"))}
            for c in found if isinstance(c, dict) and c.get("name")]


def _local(iso: str) -> datetime:
    """A naive local time, which is what the rules are expanded in."""
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)


def _rule(text: str) -> str:
    """Calendar's rule, made safe for a naive start: an UNTIL in UTC is
    turned into local time, or dateutil refuses to mix them."""
    text = re.sub(r"^RRULE:", "", text.strip(), flags=re.I)

    def local_until(found: re.Match) -> str:
        value = found.group(1)
        if value.endswith("Z"):
            moment = datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
            return "UNTIL=" + moment.astimezone().strftime("%Y%m%dT%H%M%S")
        return found.group(0)

    return re.sub(r"UNTIL=(\d{8}T\d{6}Z?)", local_until, text)


def _flat(text: str, limit: int) -> str:
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    return text[:limit] + ("…" if len(text) > limit else "")


def _event(raw: dict, begins: datetime, ends: datetime) -> dict:
    return {"calendar": raw["calendar"], "title": _flat(raw["title"], 120) or "(no title)",
            "start": begins.astimezone(), "end": ends.astimezone(), "all_day": bool(raw["all_day"]),
            "location": _flat(raw["location"], 120), "notes": _flat(raw["notes"], 200)}


def expand(raw_events: list[dict], start: date, end: date) -> list[dict]:
    """Occurrences between two days, from Calendar's events."""
    first = datetime.combine(start, datetime.min.time())
    last = datetime.combine(end, datetime.min.time())
    single = [e for e in raw_events if not e.get("rule")]
    moved = {(e["uid"], _local(e["start"]).date()) for e in single if e.get("uid")}
    out = []
    for raw in raw_events:
        if str(raw.get("status", "")).lower() == "cancelled":
            continue
        begins, ends = _local(raw["start"]), _local(raw["end"])
        if not raw.get("rule"):
            if begins < last and ends > first:
                out.append(_event(raw, begins, ends))
            continue
        length = ends - begins
        try:
            rule = rrulestr(_rule(raw["rule"]), dtstart=begins)
        except (ValueError, TypeError) as e:
            print(f"[calendar] couldn't read the repeat rule {raw['rule']!r} of {raw['title']!r}: {e}")
            if begins < last and ends > first:
                out.append(_event(raw, begins, ends))
            continue
        skipped = {_local(d).replace(second=0, microsecond=0) for d in raw.get("excluded") or []}
        for when in rule.between(first - length, last, inc=True):
            if when.replace(second=0, microsecond=0) in skipped:
                continue
            if when + length <= first and length:
                continue
            if raw.get("uid") and (raw["uid"], when.date()) in moved and when != begins:
                continue
            out.append(_event(raw, when, when + length))
    return out


def read(names: list[str] | None, start: date, end: date) -> list[dict]:
    if not available():
        return []
    window = [datetime.combine(start, datetime.min.time()).astimezone(),
              datetime.combine(end, datetime.min.time()).astimezone()]
    text = _run(READ, ["\n".join(names) if names else "", *(w.isoformat() for w in window)])
    try:
        raw = json.loads(text or "[]")
    except ValueError as e:
        raise AppError(f"the Calendar app's answer couldn't be read: {e}") from e
    return expand(raw, start, end)
