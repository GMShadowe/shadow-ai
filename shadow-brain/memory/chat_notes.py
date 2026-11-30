"""Chat memory: short notes about one chat - decisions, numbers, names, dates -
that stay in its prompt after older messages have been trimmed away.

Written by the local model once the chat is quiet (the same timer as the last
chats' summaries, for the same cache reason), from the messages since it last
looked, so a note the user deleted isn't written again from the same lines.
The user adds, edits and deletes notes in the sidebar, and can keep one
forever, which copies it into long-term memory. Stored in chats.db, so
deleting the chat deletes its notes.
"""

import json
import uuid
from datetime import datetime, timezone

import providers
import storage

MAX_NOTES = 12
MAX_TEXT = 200
MAX_NEW = 5
MIN_USER_WORDS = 8

PROMPT = """Below is the latest part of a conversation between a user and their
assistant, and the notes already kept about it. Write down new facts that will
matter later in this same conversation: decisions made, numbers, dates, names,
constraints, and what the user wants for this task. Each one short and complete
on its own ("Trip is 12-15 December", "Budget is 40,000 rupees"). Leave out
anything already in the notes, questions, greetings and anything about the
assistant. Reply with a JSON array of strings, or [] if there is nothing new.

Notes already kept:
{notes}

Conversation:
{transcript}"""

FORMAT = {"type": "array", "items": {"type": "string"}}


class NoteError(ValueError):
    """An edit the user can fix, worded for them."""


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())[:MAX_TEXT]


def notes(cid: str, aid: str | None = None) -> list[dict]:
    with storage._db(aid) as conn:
        rows = conn.execute("SELECT id, text, source, created_at FROM chat_notes WHERE conversation_id = ? "
                            "ORDER BY created_at, rowid", (cid,)).fetchall()
    return [dict(r) for r in rows]


def get(nid: str, aid: str | None = None) -> dict | None:
    with storage._db(aid) as conn:
        row = conn.execute("SELECT id, conversation_id, text, source, created_at FROM chat_notes WHERE id = ?",
                           (nid,)).fetchone()
    return dict(row) if row else None


def add(cid: str, text: str, source: str = "user", aid: str | None = None) -> dict:
    text = _clean(text)
    if not text:
        raise NoteError("A note can't be empty.")
    with storage._db(aid) as conn:
        if not conn.execute("SELECT 1 FROM conversations WHERE id = ?", (cid,)).fetchone():
            raise NoteError("That chat is gone.")
        count = conn.execute("SELECT COUNT(*) FROM chat_notes WHERE conversation_id = ?", (cid,)).fetchone()[0]
        if count >= MAX_NOTES:
            raise NoteError(f"This chat already has {MAX_NOTES} notes. Delete one first.")
        note = {"id": uuid.uuid4().hex, "text": text, "source": source,
                "created_at": datetime.now(timezone.utc).isoformat()}
        conn.execute("INSERT INTO chat_notes (id, conversation_id, text, source, created_at) VALUES (?, ?, ?, ?, ?)",
                     (note["id"], cid, text, source, note["created_at"]))
    return note


def update(nid: str, text: str, aid: str | None = None) -> dict:
    text = _clean(text)
    if not text:
        raise NoteError("A note can't be empty. Delete it instead.")
    with storage._db(aid) as conn:
        if conn.execute("UPDATE chat_notes SET text = ?, source = 'user' WHERE id = ?", (text, nid)).rowcount == 0:
            raise NoteError("That note is gone.")
    return get(nid, aid)


def delete(nid: str, aid: str | None = None) -> None:
    with storage._db(aid) as conn:
        conn.execute("DELETE FROM chat_notes WHERE id = ?", (nid,))


def prompt_block(items: list[dict]) -> str:
    if not items:
        return ""
    return ("Notes about this chat, kept even when older messages are trimmed (the user can edit them, "
            "so they win over what you remember of the conversation):\n" +
            "\n".join(f"- {n['text']}" for n in items))


def _since(cid: str, aid: str) -> tuple[int, list[dict]]:
    with storage._db(aid) as conn:
        row = conn.execute("SELECT seq FROM chat_noted WHERE conversation_id = ?", (cid,)).fetchone()
        rows = conn.execute(
            "SELECT seq, role, content FROM messages WHERE conversation_id = ? AND seq > ? "
            "AND role IN ('user', 'assistant') ORDER BY seq DESC LIMIT 20", (cid, row["seq"] if row else 0)).fetchall()
    return (rows[0]["seq"] if rows else 0), [dict(r) for r in reversed(rows)]


def _parse(text: str) -> list[str]:
    try:
        items = json.loads(text or "[]")
    except ValueError:
        print(f"[chat notes] the model's notes weren't JSON, keeping none: {text[:120]!r}")
        return []
    return [t for t in (_clean(i) for i in items if isinstance(i, str)) if t] if isinstance(items, list) else []


def write(cid: str, aid: str, tier: str | None) -> list[dict]:
    """New notes from what was said since last time. Runs on the quiet timer."""
    from memory import recent
    try:
        last, messages = _since(cid, aid)
        if sum(len(m["content"].split()) for m in messages if m["role"] == "user") < MIN_USER_WORDS:
            return []
        kept = notes(cid, aid)
        resp = providers.ollama_chat(recent._model(tier), [{"role": "user", "content": PROMPT.format(
            notes="\n".join(f"- {n['text']}" for n in kept) or "(none)",
            transcript=recent._transcript(messages))}], temperature=0, fmt=FORMAT)
        seen = {n["text"].lower() for n in kept}
        added = []
        for text in _parse(resp.message.content)[:MAX_NEW]:
            if text.lower() in seen or len(kept) + len(added) >= MAX_NOTES:
                continue
            seen.add(text.lower())
            added.append(add(cid, text, "shadow", aid))
        with storage._db(aid) as conn:
            conn.execute("INSERT INTO chat_noted (conversation_id, seq) VALUES (?, ?) "
                         "ON CONFLICT(conversation_id) DO UPDATE SET seq = excluded.seq", (cid, last))
    except Exception as e:
        print(f"[chat notes] couldn't write notes for chat {cid}: {type(e).__name__}: {e}")
        return []
    if added:
        print(f"[chat notes] {len(added)} new for chat {cid}")
    return added
