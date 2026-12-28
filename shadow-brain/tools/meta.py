"""Self-knowledge tool."""

from awareness import detailed
from memory import long_term, past_chats


def about_me() -> str:
    return detailed()


# At the 0.42 a message that asks about the user gets, "my best friend" came back with exam dates.
TOOL_MIN_SCORE = 0.5


def search_memory(query: str, session=None) -> str:
    query = " ".join(str(query or "").split())[:200]
    if not query:
        return "Error: say what to look for, e.g. query: \"the user's job\"."
    try:
        session = session or {}
        found = long_term.search(query, aid=session.get("aid"), least=TOOL_MIN_SCORE)
        chats = [] if session.get("sends_out") or not session.get("aid") else past_chats.search(
            query, session["aid"], session.get("chat"), least=past_chats.ASKED_MIN_SCORE)
    except Exception as e:
        return f"Error: memory search failed: {e}"
    if not found and not chats:
        return f"Nothing remembered about \"{query}\", and no earlier chat about it. Say you don't know rather than guessing."
    return "\n\n".join(part for part in (
        "Remembered about the user:\n" + "\n".join(f"- {m}" for m in found) if found else "",
        "From earlier chats, closest first:\n" + past_chats.lines(chats) if chats else "") if part)
