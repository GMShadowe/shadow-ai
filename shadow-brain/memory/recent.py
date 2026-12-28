"""Short-term memory: a few sentences about each of the user's last chats,
so a new chat knows what they were just doing.

Written by a local model once a chat has been quiet, like auto-memory, since
a summary call between two messages would push the conversation out of
Ollama's cache. A BYOK assistant's summaries are written by the Default tier:
sending a chat out and paying for it just to summarise it isn't worth it.
The user can't edit these, only turn them off (profile.recent_chats), which
also deletes them. A deleted chat's summary goes with it. The same quiet timer
writes the chat's own notes (memory/chat_notes.py), which have no off switch.
"""

import json
import os
import re
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone

import assistants
import providers
import storage
from config import load_tier_config

KEEP = 2                 # chats a new chat is told about
QUIET_SECONDS = 45
MIN_USER_WORDS = 8
MAX_TRANSCRIPT = 6000
MAX_SUMMARY = 400
MAX_JUST_SAID = 700

PROMPT = """Below is a conversation between a user and their assistant. Write at most
three short sentences for the assistant to read at the start of the user's
next chat: what the user was working on or asking about, anything decided, and
anything left unfinished. Write in third person ("The user..."). Leave out
greetings and small talk. If there was nothing but small talk, reply NOTHING.

{transcript}"""

_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="recent")
_lock = threading.Lock()
_timers: dict[tuple[str, str], threading.Timer] = {}


def _path(aid: str) -> str:
    return os.path.join(assistants._assistant_dir(aid), "recent.json")


def enabled(aid: str) -> bool:
    return assistants.get_profile(aid).get("recent_chats", True) is not False


def load(aid: str) -> list[dict]:
    try:
        with open(_path(aid)) as f:
            items = json.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        print(f"[recent] couldn't read the last chats' summaries, leaving them out: {e}")
        return []
    return [i for i in items if isinstance(i, dict) and i.get("chat") and i.get("summary")]


def _save(aid: str, items: list[dict]) -> None:
    path = _path(aid)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(items, f, indent=2)
    os.replace(tmp, path)


def for_chat(aid: str, cid: str | None) -> list[dict]:
    if not enabled(aid):
        return []
    waiting = [i for i in (_not_yet(c, aid) for c in _waiting_chats(aid) if c != cid) if i]
    fresh = {i["chat"] for i in waiting}
    return (waiting + [i for i in load(aid) if i["chat"] != cid and i["chat"] not in fresh])[:KEEP]


def _waiting_chats(aid: str) -> list[str]:
    with _lock:
        return [c for a, c in reversed(_timers) if a == aid]


def _not_yet(cid: str, aid: str) -> dict | None:
    """A chat left a moment ago has no summary yet, so its last words stand in for one."""
    title, messages = _history(cid, aid)
    said = [" ".join(m["content"].split()) for m in messages if m["role"] == "user"]
    if sum(len(s.split()) for s in said) < MIN_USER_WORDS:
        return None
    return {"chat": cid, "title": title, "summary": f"The user said: {' / '.join(said)}"[:MAX_JUST_SAID]}


def prompt_block(items: list[dict]) -> str:
    if not items:
        return ""
    lines = "\n".join(f"- {i['title']}: {i['summary']}" for i in items)
    return ("Your last chats with the user, most recent first (background: bring them up only if this "
            f"chat is about them, or the user says \"carry on\" or \"like before\"). A name in them is someone the user "
            f"talked about, never the user's own name:\n{lines}")


def forget(aid: str) -> None:
    try:
        os.remove(_path(aid))
    except FileNotFoundError:
        pass
    from memory import past_chats
    past_chats.forget(aid)


def forget_chat(aid: str, cid: str) -> None:
    with _lock:
        timer = _timers.pop((aid, cid), None)
        if timer:
            timer.cancel()
    items = load(aid)
    kept = [i for i in items if i["chat"] != cid]
    if len(kept) != len(items):
        _save(aid, kept)


def later(cid: str | None, aid: str, tier: str | None, quiet: float | None = None) -> None:
    if not cid:
        return
    if quiet is None:
        import cool
        quiet = cool.quiet_seconds(QUIET_SECONDS)
    with _lock:
        old = _timers.pop((aid, cid), None)
        if old:
            old.cancel()
        timer = threading.Timer(quiet, lambda: _worker.submit(_quiet, cid, aid, tier))
        timer.daemon = True
        _timers[(aid, cid)] = timer
        timer.start()


def _quiet(cid: str, aid: str, tier: str | None) -> None:
    from memory import chat_notes, past_chats
    past_chats.index_quietly(aid)
    summarise(cid, aid, tier)
    chat_notes.write(cid, aid, tier)


def settle() -> None:
    _worker.submit(lambda: None).result()


def _history(cid: str, aid: str) -> tuple[str, list[dict]]:
    with storage._db(aid) as conn:
        title = conn.execute("SELECT title FROM conversations WHERE id = ?", (cid,)).fetchone()
        rows = conn.execute(
            "SELECT role, content FROM messages WHERE conversation_id = ? AND role IN ('user', 'assistant') "
            "ORDER BY seq DESC LIMIT 20", (cid,)).fetchall()
    return (title["title"] if title else "A chat"), [dict(r) for r in reversed(rows)]


def _exists(cid: str, aid: str) -> bool:
    with storage._db(aid) as conn:
        return conn.execute("SELECT 1 FROM conversations WHERE id = ?", (cid,)).fetchone() is not None


def _transcript(messages: list[dict]) -> str:
    lines = [f"{m['role'].capitalize()}: {' '.join(m['content'].split())[:600]}" for m in messages]
    text = "\n".join(lines)
    return text[-MAX_TRANSCRIPT:]


def _model(tier: str | None) -> str:
    cfg = load_tier_config(tier)
    if cfg.get("kind") == "byok" or not cfg.get("base_model"):
        cfg = load_tier_config("default")
    return cfg["base_model"]


def summarise(cid: str, aid: str, tier: str | None) -> dict | None:
    with _lock:
        _timers.pop((aid, cid), None)
    if not enabled(aid):
        return None
    try:
        title, messages = _history(cid, aid)
        said = sum(len(m["content"].split()) for m in messages if m["role"] == "user")
        if said < MIN_USER_WORDS:
            return None
        resp = providers.ollama_chat(_model(tier), [
            {"role": "user", "content": PROMPT.format(transcript=_transcript(messages))}], temperature=0)
        summary = re.sub(r"\s+", " ", resp.message.content or "").strip()[:MAX_SUMMARY]
    except Exception as e:
        print(f"[recent] couldn't summarise chat {cid}: {type(e).__name__}: {e}")
        return None
    if not summary or summary.strip(" .").upper() == "NOTHING":
        print(f"[recent] chat {cid} was small talk, nothing kept")
        return None
    item = {"chat": cid, "title": title, "summary": summary,
            "updated_at": datetime.now(timezone.utc).isoformat()}
    if not enabled(aid) or not _exists(cid, aid):
        return None
    _save(aid, [item] + [i for i in load(aid) if i["chat"] != cid])
    print(f"[recent] summarised chat {cid}")
    return item
