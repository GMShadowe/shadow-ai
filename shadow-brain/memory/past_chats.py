"""Every past chat, found by what the user said in it.

A new chat only knew the last two chats, so a friend talked about for an hour
was a stranger the next day. What the user said is searched, not a summary: it
is exact, needs no model call to prepare, and can't go out of date. A rare word
both share adds to the score. Measured on 115 real messages: by meaning alone the
right ones (0.55-0.81) ran into unrelated ones (0.47-0.58); with the words, most
right ones are 0.65-0.98 and unrelated ones 0.47-0.65. "yo" matched every
greeting, which is why short messages aren't searched.
Embeddings are kept in chats.db and go with their message. Turning off
profile.recent_chats turns this off and deletes them.
"""

import math
import re
import threading
from collections import Counter
from datetime import date

import numpy as np
import ollama

import attached
import storage
from memory import recent
from memory.long_term import EMBED_MODEL, _pack, _similarities
from selection import MARK

MIN_SCORE = 0.65
ASKED_MIN_SCORE = 0.55   # the model asked for it by name, so a weaker match is worth showing
WORD_BONUS = 0.02
RARE = 0.06              # a word in more of the messages than this says nothing
MIN_WORDS = 4
MIN_QUERY_WORDS = 3
MAX_CHATS = 3
AROUND = 2               # what the user said just before and after the match
MAX_TEXT = 600
BATCH = 32
NOW = 64                 # embedded during a turn; the rest waits for the background

_lock = threading.Lock()


def _own_words(content: str) -> str:
    """Not the text they selected in another app, nor the attachment lines."""
    return " ".join(attached.split((content or "").split(MARK)[0])[0].split())[:MAX_TEXT]


def _embed(texts: list[str], kind: str) -> list[list[float]]:
    return ollama.embed(model=EMBED_MODEL, input=[f"{kind}: {t}" for t in texts])["embeddings"]


def index(aid: str, limit: int | None = None) -> int:
    """Embeds what the user said since last time, newest first."""
    if not recent.enabled(aid):
        return 0
    done = 0
    with _lock:
        with storage._db(aid) as conn:
            rows = conn.execute(
                "SELECT m.id, m.content FROM messages m LEFT JOIN message_vectors v ON v.message_id = m.id "
                "WHERE m.role = 'user' AND v.message_id IS NULL ORDER BY m.seq DESC").fetchall()
        waiting = [(r["id"], text) for r in rows if len((text := _own_words(r["content"])).split()) >= MIN_WORDS][:limit]
        for i in range(0, len(waiting), BATCH):
            batch = waiting[i:i + BATCH]
            vectors = _embed([text for _, text in batch], "search_document")
            with storage._db(aid) as conn:
                # Only for messages still there: the chat may have been deleted meanwhile.
                done += sum(conn.execute("INSERT OR IGNORE INTO message_vectors (message_id, vec) SELECT id, ? FROM messages WHERE id = ?",
                                         (_pack(vec), mid)).rowcount for (mid, _), vec in zip(batch, vectors))
    return done


def index_quietly(aid: str) -> None:
    try:
        done = index(aid)
        if done:
            print(f"[past chats] {done} message(s) can now be found")
    except Exception as e:
        print(f"[past chats] couldn't prepare the search, trying again later: {type(e).__name__}: {e}")


def forget(aid: str) -> None:
    with storage._db(aid) as conn:
        conn.execute("DELETE FROM message_vectors")


def others(aid: str, cid: str | None) -> bool:
    """Whether there is any other chat to search."""
    if not recent.enabled(aid):
        return False
    with storage._db(aid) as conn:
        return conn.execute("SELECT 1 FROM conversations WHERE id IS NOT ? LIMIT 1", (cid,)).fetchone() is not None


def search(query: str, aid: str, cid: str | None = None, previous: str | None = None, least: float = MIN_SCORE) -> list[dict]:
    """The chats, other than this one, where the user said something close to
    this. previous: their message before it, since "who was he" means nothing alone."""
    query = _own_words(query)
    if not recent.enabled(aid) or len(query.split()) < MIN_QUERY_WORDS:
        return []
    index(aid, NOW)
    with storage._db(aid) as conn:
        rows = conn.execute(
            "SELECT m.seq, m.conversation_id AS cid, m.content, c.title, m.created_at, v.vec FROM message_vectors v "
            "JOIN messages m ON m.id = v.message_id JOIN conversations c ON c.id = m.conversation_id "
            "WHERE m.conversation_id IS NOT ?", (cid,)).fetchall()
    if not rows:
        return []
    asked = [query] + ([f"{_own_words(previous)}\n{query}"] if previous else [])
    scores = np.max([_similarities(vec, [r["vec"] for r in rows]) for vec in _embed(asked, "search_query")], axis=0)
    scores = scores + WORD_BONUS * _shared_words(query, [r["content"] for r in rows])
    found: dict[str, dict] = {}
    seen = {_same(query)}
    for i in np.argsort(-scores):
        if scores[i] < least or len(found) >= MAX_CHATS:
            break
        row = rows[i]
        # Asked the same thing before: that is this question again, not its answer.
        if _same(row["content"]) in seen:
            continue
        seen.add(_same(row["content"]))
        found.setdefault(row["cid"], {"title": row["title"], "date": row["created_at"][:10], "score": float(scores[i]),
                                      "match": _own_words(row["content"])[:300], "said": _around(row["cid"], row["seq"], aid)})
    return list(found.values())


def _words(text: str) -> set[str]:
    return {re.sub(r"(?:ing|ed|s)$", "", w) for w in re.findall(r"\w+", _own_words(text).lower())}


def _shared_words(query: str, contents: list[str]) -> np.ndarray:
    said = [_words(c) for c in contents]
    often = Counter(w for words in said for w in words)
    asked = {w for w in _words(query) if often[w] <= max(1, len(said) * RARE)}
    return np.array([sum(math.log(1 + len(said) / often[w]) for w in asked & words) for words in said])


def _around(cid: str, seq: int, aid: str) -> list[str]:
    with storage._db(aid) as conn:
        before = conn.execute("SELECT content FROM messages WHERE conversation_id = ? AND role = 'user' AND seq < ? "
                              "ORDER BY seq DESC LIMIT ?", (cid, seq, AROUND)).fetchall()
        after = conn.execute("SELECT content FROM messages WHERE conversation_id = ? AND role = 'user' AND seq > ? "
                             "ORDER BY seq LIMIT ?", (cid, seq, AROUND)).fetchall()
    return [text[:200] for r in [*reversed(before), *after] if (text := _own_words(r["content"]))]


def _same(text: str) -> str:
    return _own_words(text).lower().strip("?! .")


def lines(found: list[dict]) -> str:
    return "\n".join(f"- On {date.fromisoformat(f['date']):%A %d %B %Y} the user said: \"{f['match']}\"" +
                     (f" (around it: {' / '.join(f['said'])})" if f["said"] else "") for f in found)


def prompt_block(found: list[dict]) -> str:
    if not found:
        return ""
    return ("From earlier chats with the user, what they said that is closest to this message, closest first. Use them only if this message is "
            "about the same thing; what the user says now wins:\n" + lines(found))
