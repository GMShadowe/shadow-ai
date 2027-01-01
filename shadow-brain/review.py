"""Quiz questions the user got wrong, asked again after 1, 3, 7 and 16 days.

A right answer moves a question to its next gap and a wrong one starts it over;
right after the last gap, it is done. They belong to the chat the quiz was in
and are deleted with it."""
import hashlib
import json
import os
import threading
from datetime import date, timedelta

import assistants

GAPS = [1, 3, 7, 16]
MAX_QUESTIONS = 500
_lock = threading.RLock()


class ReviewError(ValueError):
    pass


def path(aid: str) -> str:
    return os.path.join(assistants._assistant_dir(aid), "review.json")


def load(aid: str) -> list[dict]:
    try:
        with open(path(aid), encoding="utf-8") as f:
            saved = json.load(f)
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as e:
        raise ReviewError(f"The review questions file is damaged ({path(aid)}: {e}). Fix it or move it aside.") from e
    if not isinstance(saved, list):
        raise ReviewError(f"The review questions file should hold a list ({path(aid)}). Fix it or move it aside.")
    return saved


def _save(aid: str, items: list[dict]) -> None:
    assistants._write_json(path(aid), items)
    os.chmod(path(aid), 0o600)


def _id(question: dict) -> str:
    return hashlib.sha256(question["question"].casefold().encode()).hexdigest()[:16]


def _due(today: date, step: int) -> str:
    return (today + timedelta(days=GAPS[step])).isoformat()


def missed(aid: str, cid: str, questions: list[dict], source: str, today: date | None = None) -> None:
    """Keeps these, or starts one that is already kept over again."""
    if not questions:
        return
    with _lock:
        items = {q["id"]: q for q in load(aid)}
        for q in questions:
            items.pop(_id(q), None)
            items[_id(q)] = {**q, "id": _id(q), "source": source, "chat": cid, "step": 0,
                             "due": _due(today or date.today(), 0)}
        _save(aid, list(items.values())[-MAX_QUESTIONS:])


def due(aid: str, today: date | None = None) -> dict:
    items = load(aid)
    now = (today or date.today()).isoformat()
    ready = sorted((q for q in items if q["due"] <= now), key=lambda q: q["due"])
    return {"due": ready, "waiting": len(items) - len(ready)}


def answer(aid: str, qid: str, picked: int, today: date | None = None) -> dict:
    """Marks one answer. "next" is the days until it comes back, or None when it's done."""
    with _lock:
        items = load(aid)
        found = next((q for q in items if q["id"] == qid), None)
        if found is None:
            raise ReviewError("That question isn't in your review any more.")
        if not 0 <= picked < len(found["options"]):
            raise ReviewError("That answer doesn't fit the question.")
        right = picked == found["answer"]
        step = found["step"] + 1 if right else 0
        if step >= len(GAPS):
            items.remove(found)
        else:
            found.update(step=step, due=_due(today or date.today(), step))
        _save(aid, items)
        return {"right": right, "next": GAPS[step] if step < len(GAPS) else None}


def remove(aid: str, qid: str) -> bool:
    with _lock:
        items = load(aid)
        kept = [q for q in items if q["id"] != qid]
        if len(kept) != len(items):
            _save(aid, kept)
        return len(kept) != len(items)


def forget_chat(aid: str, cid: str) -> None:
    try:
        with _lock:
            items = load(aid)
            kept = [q for q in items if q["chat"] != cid]
            if len(kept) != len(items):
                _save(aid, kept)
    except ReviewError as e:
        print(f"[review] couldn't forget a deleted chat's questions: {e}")


def forget(aid: str) -> None:
    try:
        os.remove(path(aid))
    except FileNotFoundError:
        pass
