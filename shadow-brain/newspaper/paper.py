"""Making the paper: gather, edit, find photos, print. It takes minutes on a
small model, so it runs as a background task the user can watch in the tray,
and the finished issue opens in the reader.

Ported from The Daily 4B (github.com/GMShadowe/THE-DAILY-4B). Issues live in
data/newspaper: latest.json, and the earlier ones in archive/.
"""

import json
import os
import re
import shutil
import threading
from datetime import datetime, timezone

import tasks
from newspaper import curate, feeds, images

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data", "newspaper")
COMMANDS = {"!newspaper", "/newspaper", "!paper", "!news"}
RECENT_DAYS = 3
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

_lock = threading.Lock()
_running: dict = {"tid": None}


def is_command(text: str) -> bool:
    return (text or "").strip().lower() in COMMANDS


def _paths() -> tuple[str, str]:
    return os.path.join(DATA_DIR, "latest.json"), os.path.join(DATA_DIR, "archive")


def _read(path: str) -> dict | None:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        print(f"[newspaper] couldn't read {path}: {e}")
        return None


def _write(path: str, value) -> None:
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def latest() -> dict | None:
    return _read(_paths()[0])


def issue(date: str) -> dict | None:
    if not DATE_RE.match(date or ""):
        return None
    current = latest()
    if current and current.get("date") == date:
        return current
    return _read(os.path.join(_paths()[1], f"{date}.json"))


def archive() -> list[str]:
    folder = _paths()[1]
    dates = [n[:-5] for n in os.listdir(folder) if DATE_RE.match(n[:-5])] if os.path.isdir(folder) else []
    current = latest()
    if current and current.get("date"):
        dates.append(current["date"])
    return sorted(set(dates), reverse=True)


def recent_links(today=None) -> set[str]:
    """Stories that ran in the last few issues, so they aren't printed again."""
    today = today or datetime.now().date()
    links = set()
    for date in archive():
        try:
            age = (today - datetime.strptime(date, "%Y-%m-%d").date()).days
        except ValueError:
            continue
        if 0 < age <= RECENT_DAYS:
            links.update(a["link"] for a in (issue(date) or {}).get("articles", []) if a.get("link"))
    return links


def print_issue(curated: dict, meta: dict, now=None) -> dict:
    now = now or datetime.now()
    latest_path, archive_dir = _paths()
    os.makedirs(archive_dir, exist_ok=True)
    today = now.strftime("%Y-%m-%d")
    previous = latest()
    if previous and previous.get("date") and previous["date"] != today:
        shutil.copy(latest_path, os.path.join(archive_dir, f"{previous['date']}.json"))
    paper = {"date": today, "generated_at": now.astimezone(timezone.utc).isoformat(), **meta, **curated}
    _write(latest_path, paper)
    return paper


def _model(profile: dict) -> str:
    """The assistant's own model when it runs here; the Default tier when it
    is one that sends conversations out. The paper never needs to leave."""
    from config import load_tier_config
    try:
        cfg = load_tier_config(profile.get("model"))
    except ValueError:
        cfg = load_tier_config("default")
    if cfg.get("kind") == "byok":
        cfg = load_tier_config("default")
    import providers
    return providers.in_use_or(cfg["base_model"])


def _make(log: list[str], cancelled: threading.Event, profile: dict) -> dict | None:
    from awareness import _weather_now
    place = (profile.get("location") or "").strip()

    def say(line: str) -> None:
        log.append(line)
        print(f"[newspaper] {line}")

    say(f"Reading the news{f' for {place}' if place else ''}")
    pool = feeds.gather(place, exclude=recent_links())
    say(f"{len(pool)} candidate stories from {len(feeds.sources(place))} feeds")
    if not pool:
        raise curate.EditorError("no stories came back from the feeds; check the internet connection")
    if cancelled.is_set():
        return None
    model = _model(profile)
    say(f"Editing with {model}; this is the slow part")
    curated = curate.curate(pool, model)
    say(f"Kept {len(curated['articles'])} stories")
    if cancelled.is_set():
        return None
    say(f"Found {images.enrich(curated['articles'])} more photos")
    weather = _weather_now(place) if place else None
    paper = print_issue(curated, {"place": place, "model": model, "name": profile.get("name") or "Shadow",
                                  "weather": weather})
    say(f"Printed the {paper['date']} issue")
    return paper


def start(chat: str | None, profile: dict) -> tuple[str | None, str]:
    """Starts making today's paper in the background. Returns the task id and
    a sentence for the chat."""
    from tools.state import offline
    if offline():
        return None, ("Offline mode is on, so I can't fetch the news for your paper. Turn it off in Settings - "
                      "Privacy and ask again.")
    with _lock:
        running = _running["tid"]
        if running and (tasks.get(running) or {}).get("status") == "running":
            return running, "Your paper is already being made. It's in the tray below; it opens when it's ready."
        log: list[str] = []
        cancelled = threading.Event()

        def stop() -> str:
            cancelled.set()
            tasks.finish(tid, "stopped", None, "\n".join(log + ["Stopped before it was printed"]))
            return "Stopped making the paper."

        tid = tasks.register("newspaper", "Today's paper", chat, read=lambda n: "\n".join(log)[-n:], stop=stop)
        _running["tid"] = tid

    def work() -> None:
        try:
            paper = _make(log, cancelled, profile)
        except Exception as e:
            log.append(f"Couldn't make the paper: {e}")
            print(f"[newspaper] failed: {e!r}")
            tasks.finish(tid, "failed", 1, "\n".join(log))
            return
        if paper and not cancelled.is_set():
            tasks.finish(tid, "exited", 0, "\n".join(log))

    threading.Thread(target=work, name="newspaper", daemon=True).start()
    return tid, ("Making today's paper. It takes a few minutes on this computer: you can watch it in the tray "
                 "below, and it opens in the reader when it's ready.")
