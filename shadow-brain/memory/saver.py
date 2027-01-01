"""Saves facts to long-term memory after the reply instead of before it.

Extraction is a whole extra model call. Run before the reply's "done", it
kept the chat busy for it; run between two messages, it also pushed the
conversation out of Ollama's cache, so the next message was read from the
start. So a "remember…" is saved once the reply is written, and auto-memory
waits until the chat has been quiet for a while. The reply to a "remember…"
does wait for it, and says what was kept: a save that failed in silence looked
exactly like one that worked.
"""

import threading
from concurrent.futures import Future, ThreadPoolExecutor

from memory import extract, long_term

QUIET_SECONDS = 45

_worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="memory")
_lock = threading.Lock()
_waiting: list[tuple[str, str | None, str]] = []
_timer: threading.Timer | None = None


def remember(text: str, tier: str | None, aid: str) -> Future:
    return _worker.submit(_save_asked, text, tier, aid)


def name(name: str, tier: str | None, aid: str) -> Future:
    """Saved the moment they say it, with auto-memory off too: an assistant that
    has to be told to remember a name called the user by a friend's."""
    fact = extract.Fact(f"The user's name is {name}")
    fact.core = True
    return _worker.submit(_save_name, fact, tier, aid)


def _save_name(fact: str, tier: str | None, aid: str) -> None:
    try:
        if _save(fact, "asked", tier, aid):
            print("[memory] saved the user's name")
    except Exception as e:
        print(f"[memory] couldn't save the user's name: {e}")


def later(text: str, tier: str | None, aid: str, quiet: float | None = None) -> None:
    global _timer
    with _lock:
        _waiting.append((text, tier, aid))
        if _timer is not None:
            _timer.cancel()
        if quiet is None:
            import cool
            quiet = cool.quiet_seconds(QUIET_SECONDS)
        _timer = threading.Timer(quiet, flush)
        _timer.daemon = True
        _timer.start()


def flush() -> Future:
    global _timer
    with _lock:
        batch = list(_waiting)
        _waiting.clear()
        if _timer is not None:
            _timer.cancel()
            _timer = None
    return _worker.submit(_save_auto, batch)


def settle(timeout: float | None = None) -> None:
    """Returns once everything already handed to the worker has run."""
    _worker.submit(lambda: None).result(timeout)


def waiting() -> int:
    with _lock:
        return len(_waiting)


def _save(fact: str, source: str, tier: str | None, aid: str) -> bool:
    """A fact that corrects an older one takes its place, and its core pin:
    "Moved to Pune" replaces "Lives in Ahmedabad" rather than sitting beside it."""
    replaced = extract.outdated(fact, long_term.close(fact, aid), tier)
    for old in replaced:
        long_term.delete(old["id"], aid)
    core = getattr(fact, "core", False) or any(old["core"] for old in replaced)
    if long_term.add(fact, source=source, aid=aid, core=core):
        for old in replaced:
            print(f"[memory] {fact!r} replaced {old['text']!r}")
        return True
    for old in replaced:
        long_term.add(old["text"], source=old["source"], aid=aid, core=old["core"])
    return False


def _save_asked(text: str, tier: str | None, aid: str) -> list[str]:
    """What is now remembered because of this message, which the reply shows."""
    try:
        facts = extract.asked_facts(text, tier)
        # A near-duplicate isn't added again, but it is remembered.
        kept = [str(f) for f in facts if _save(f, "asked", tier, aid) or long_term.known(f, aid)]
        print(f"[memory] remember matched, {len(kept)} of {len(facts)} facts kept")
        return kept
    except Exception as e:
        print(f"[memory] save failed: {e}")
        return []


def _save_auto(batch: list[tuple[str, str | None, str]]) -> None:
    for text, tier, aid in batch:
        try:
            for fact in extract.extract_facts(text, tier):
                _save(fact, "auto", tier, aid)
        except Exception as e:
            print(f"[memory] auto-memory save failed: {e}")
