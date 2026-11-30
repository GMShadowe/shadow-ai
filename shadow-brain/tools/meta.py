"""Self-knowledge tool."""

from awareness import detailed
from memory import long_term


def about_me() -> str:
    return detailed()


def search_memory(query: str) -> str:
    query = " ".join(str(query or "").split())[:200]
    if not query:
        return "Error: say what to look for, e.g. query: \"the user's job\"."
    try:
        found = long_term.search(query)
    except Exception as e:
        return f"Error: memory search failed: {e}"
    if not found:
        return f"Nothing remembered about \"{query}\". Say you don't know rather than guessing."
    return "Remembered about the user:\n" + "\n".join(f"- {m}" for m in found)
