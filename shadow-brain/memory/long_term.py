"""Long-term memory: facts stored as embeddings in the active
assistant's memory.db, searched by meaning. Local embeddings via Ollama.

A core fact (name, city, work, how replies should be) is in every prompt and
never searched for. The rest comes in when a message asks for it
(orchestrator.wants_memories) or is clearly about it (CLEARLY_ABOUT), or the
model calls search_memory."""

import json
import sqlite3
import struct
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

import numpy as np
import ollama

from assistants import memory_db_path

EMBED_MODEL = "nomic-embed-text"
TOP_K = 5                # how many memories to pull per query
MIN_SCORE = 0.42
# For a message that doesn't ask about the user: related facts measured 0.62-0.83, unrelated ones 0.40-0.50.
CLEARLY_ABOUT = 0.56
MAX_CORE = 12            # every core fact is in every prompt
MAX_TEXT = 300
# Measured on nomic-embed-text: a fact and its correction 0.60-0.74, unrelated facts 0.34-0.48.
CORRECTION_MIN = 0.55


class MemoryEditError(ValueError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def _db(aid: str | None = None):
    conn = sqlite3.connect(memory_db_path(aid))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init() -> None:
    with _db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS memories (
                id TEXT PRIMARY KEY,
                text TEXT NOT NULL,
                embedding BLOB NOT NULL,
                source TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(memories)")}
        if "core" not in columns:
            conn.execute("ALTER TABLE memories ADD COLUMN core INTEGER NOT NULL DEFAULT 0")


def _embed(text: str) -> list[float] | None:
    try:
        resp = ollama.embed(model=EMBED_MODEL, input=text)
        vec = resp["embeddings"][0]
        if not vec:
            print(f"[memory] embed returned empty for: {text[:40]}")
            return None
        return vec
    except Exception as e:
        print(f"[memory] embed failed: {e}")
        return None


def _pack(vec: list[float]) -> bytes:
    return struct.pack(f"{len(vec)}f", *vec)


def _similarities(vec: list[float], blobs: list[bytes]) -> np.ndarray:
    query = np.asarray(vec, dtype=np.float32)
    if not blobs:
        return np.zeros(0, dtype=np.float32)
    # A memory embedded by a different model has a different size; it scores 0
    # rather than being dropped, so scores stay aligned with the rows.
    empty = np.zeros(query.size, dtype=np.float32)
    stored = np.stack([np.frombuffer(b, dtype=np.float32) if len(b) == query.size * 4 else empty
                       for b in blobs])
    norms = np.linalg.norm(stored, axis=1) * np.linalg.norm(query)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(norms > 0, stored @ query / norms, 0.0)


def _core_count(conn) -> int:
    return conn.execute("SELECT COUNT(*) FROM memories WHERE core = 1").fetchone()[0]


def add(text: str, source: str = "user", aid: str | None = None, core: bool = False) -> bool:
    """core is a suggestion: once MAX_CORE facts are core, a new one is kept
    as an ordinary fact instead."""
    text = text.strip()[:MAX_TEXT]
    if not text:
        return False
    vec = _embed(text)
    if vec is None:
        return False
    with _db(aid) as conn:
        # Skip near-duplicates so memory doesn't fill with the same fact.
        blobs = [row["embedding"] for row in conn.execute("SELECT embedding FROM memories")]
        if (_similarities(vec, blobs) > 0.95).any():
            return False
        core = bool(core) and _core_count(conn) < MAX_CORE
        conn.execute(
            "INSERT INTO memories (id, text, embedding, source, created_at, core) VALUES (?, ?, ?, ?, ?, ?)",
            (uuid.uuid4().hex, text, _pack(vec), source, _now(), int(core)),
        )
    return True


def known(text: str, aid: str | None = None) -> bool:
    vec = _embed(text.strip()[:MAX_TEXT])
    if vec is None:
        return False
    with _db(aid) as conn:
        blobs = [row["embedding"] for row in conn.execute("SELECT embedding FROM memories")]
    return bool((_similarities(vec, blobs) > 0.95).any())


def core(aid: str | None = None) -> list[str]:
    with _db(aid) as conn:
        rows = conn.execute("SELECT text FROM memories WHERE core = 1 ORDER BY created_at").fetchall()
    return [r["text"] for r in rows]


def update(mid: str, text: str | None = None, core: bool | None = None) -> dict:
    """An edit from Settings. A new text is embedded again, so it is found by
    what it says now. Raises MemoryEditError with what to do instead."""
    with _db() as conn:
        row = conn.execute("SELECT * FROM memories WHERE id = ?", (mid,)).fetchone()
        if row is None:
            raise MemoryEditError("That memory is gone. Reload the list.")
        if core and not row["core"] and _core_count(conn) >= MAX_CORE:
            raise MemoryEditError(f"{MAX_CORE} facts are already core. Unpin one first.")
    if text is not None:
        text = text.strip()[:MAX_TEXT]
        if not text:
            raise MemoryEditError("A memory can't be empty. Delete it instead.")
        if text != row["text"]:
            vec = _embed(text)
            if vec is None:
                raise MemoryEditError("The embedding model didn't answer, so the change wasn't saved. Is Ollama running?")
            with _db() as conn:
                conn.execute("UPDATE memories SET text = ?, embedding = ? WHERE id = ?", (text, _pack(vec), mid))
    if core is not None:
        with _db() as conn:
            conn.execute("UPDATE memories SET core = ? WHERE id = ?", (int(core), mid))
    with _db() as conn:
        out = conn.execute("SELECT id, text, source, created_at, core FROM memories WHERE id = ?", (mid,)).fetchone()
    return {**dict(out), "core": bool(out["core"])}


def search(query: str, k: int = TOP_K, aid: str | None = None, least: float = MIN_SCORE) -> list[str]:
    """Ordinary facts only: core ones are already in the prompt."""
    with _db(aid) as conn:
        rows = conn.execute("SELECT text, embedding FROM memories WHERE core = 0").fetchall()
    if not rows:
        return []
    vec = _embed(query)
    if vec is None:
        return []
    scores = _similarities(vec, [row["embedding"] for row in rows])
    best = [i for i in np.argsort(-scores)[:k] if scores[i] >= least]
    return [rows[i]["text"] for i in best]


def all_memories() -> list[dict]:
    with _db() as conn:
        rows = conn.execute(
            "SELECT id, text, source, created_at, core FROM memories ORDER BY core DESC, created_at DESC"
        ).fetchall()
    return [{**dict(r), "core": bool(r["core"])} for r in rows]


def close(text: str, aid: str | None = None, k: int = 3) -> list[dict]:
    """Facts a new one may correct: similar, but not the near-duplicates add() skips."""
    vec = _embed(text.strip()[:MAX_TEXT])
    if vec is None:
        return []
    with _db(aid) as conn:
        rows = conn.execute("SELECT id, text, core, source, embedding FROM memories").fetchall()
    scores = _similarities(vec, [r["embedding"] for r in rows])
    if (scores > 0.95).any():
        return []
    best = [i for i in np.argsort(-scores)[:k] if scores[i] >= CORRECTION_MIN]
    return [{"id": rows[i]["id"], "text": rows[i]["text"], "core": bool(rows[i]["core"]), "source": rows[i]["source"]} for i in best]


def delete(mid: str, aid: str | None = None) -> None:
    with _db(aid) as conn:
        conn.execute("DELETE FROM memories WHERE id = ?", (mid,))


def clear() -> None:
    with _db() as conn:
        conn.execute("DELETE FROM memories")


def count(aid: str | None = None) -> int:
    with _db(aid) as conn:
        return conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
