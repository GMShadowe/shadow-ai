"""Notes: the user's notes as markdown files in one folder - the assistant's
own, or one the user points it at, like an Obsidian vault. Plain files, so any
editor opens them. Every path stays inside that folder."""
import os
import re
import tempfile
import time

import assistants

SKIP_DIRS = {"node_modules"}
# shortcut: every search reads the files; past this many notes, keep an index instead.
MAX_NOTES = 5000
MAX_SCAN = 200_000
MAX_READ = 8000
LISTED = 15
SNIPPET = 160
IGNORED_WORDS = {"the", "and", "for", "my", "me", "a", "an", "of", "to", "in", "on", "note", "notes", "about"}
UNSAFE_CHARS = re.compile(r'[<>:"\\|?*\x00-\x1f]')


def folder(aid: str | None = None) -> str:
    return assistants.get_profile(aid).get("notes_folder") or assistants.notes_dir(aid)


def _aid(session) -> str | None:
    return session.get("aid") if isinstance(session, dict) else None


def _notes(root: str):
    """(title, path) for every .md file, the title being its path without .md."""
    seen = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith(".") and d not in SKIP_DIRS)
        for name in sorted(filenames):
            if name.endswith(".md") and not name.startswith("."):
                full = os.path.join(dirpath, name)
                yield os.path.relpath(full, root)[:-3].replace(os.sep, "/"), full
                seen += 1
                if seen >= MAX_NOTES:
                    print(f"[notes] stopped at {MAX_NOTES} notes in {root}")
                    return


def _read(full: str, limit: int) -> str:
    with open(full, "r", encoding="utf-8", errors="replace") as f:
        return f.read(limit)


def _clean_title(title: str) -> str:
    title = str(title or "").strip().removesuffix(".md").strip("/ ")
    return "/".join(UNSAFE_CHARS.sub("", part).strip() for part in title.split("/") if part.strip() not in ("", ".", ".."))


def _find(root: str, title: str) -> tuple[str, str] | None:
    """The note a title means: its exact path first, then a unique file name, either case."""
    wanted = _clean_title(title).lower()
    if not wanted:
        return None
    by_name = []
    for name, full in _notes(root):
        if name.lower() == wanted:
            return name, full
        if name.rsplit("/", 1)[-1].lower() == wanted.rsplit("/", 1)[-1]:
            by_name.append((name, full))
    return by_name[0] if len(by_name) == 1 else None


def _root(session) -> tuple[str | None, str | None]:
    """The notes folder, or a reason it can't be used."""
    root = folder(_aid(session))
    if os.path.isdir(root):
        return os.path.realpath(root), None
    if assistants.get_profile(_aid(session)).get("notes_folder"):
        return None, (f"Error: the notes folder {root} isn't there any more. Tell the user, and that they can "
                      "choose it again in Settings - Connectors.")
    return os.path.realpath(root), None


def _snippet(text: str, words: list[str]) -> str:
    lowered = text.lower()
    at = min((lowered.find(w) for w in words if w in lowered), default=0)
    start = max(0, at - SNIPPET // 3)
    piece = " ".join(text[start:start + SNIPPET].split())
    return ("…" if start else "") + piece


def notes_find(query: str = "", session=None) -> str:
    root, problem = _root(session)
    if problem:
        return problem
    if not os.path.isdir(root):
        return "There are no notes yet."
    words = [w for w in re.findall(r"\w+", (query or "").lower()) if w not in IGNORED_WORDS]
    hits = []
    for title, full in _notes(root):
        try:
            text = _read(full, MAX_SCAN)
            changed = os.path.getmtime(full)
        except OSError as e:
            print(f"[notes] couldn't read {full}: {e}")
            continue
        found = (title + "\n" + text).lower()
        matched = sum(w in found for w in words)
        if words and not matched:
            continue
        in_title = sum(w in title.lower() for w in words)
        hits.append(((matched, in_title, changed), title, changed, text))
    if not hits:
        return f"No notes match '{query}'." if words else "There are no notes yet."
    hits.sort(key=lambda h: h[0], reverse=True)
    lines = [f"- {title} (changed {time.strftime('%Y-%m-%d', time.localtime(changed))}): {_snippet(text, words)}"
             for _, title, changed, text in hits[:LISTED]]
    more = f"\n{len(hits) - LISTED} more match; search with more exact words." if len(hits) > LISTED else ""
    return "\n".join(lines) + more


def notes_read(title: str, session=None) -> str:
    root, problem = _root(session)
    if problem:
        return problem
    found = _find(root, title) if os.path.isdir(root) else None
    if not found:
        return f"Error: there's no note called '{title}'. Find its exact title with notes_find first."
    name, full = found
    text = _read(full, MAX_READ + 1)
    if len(text) > MAX_READ:
        text = text[:MAX_READ] + f"\n\n[The note goes on; only the first {MAX_READ} characters are shown.]"
    return f"Note: {name}\n\n{text}"


def _write_atomic(full: str, text: str) -> None:
    os.makedirs(os.path.dirname(full), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(full), prefix=".shadow-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, full)
    except BaseException:
        os.unlink(tmp)
        raise


def notes_write(title: str, text: str, mode: str = "append", session=None) -> str:
    from tools.files import _backup

    root, problem = _root(session)
    if problem:
        return problem
    if mode not in ("append", "replace"):
        return "Error: mode is append (add to the note, or start it) or replace (rewrite the whole note)."
    name = _clean_title(title)
    if not name:
        return "Error: give the note a title."
    found = _find(root, name) if os.path.isdir(root) else None
    full = found[1] if found else os.path.realpath(os.path.join(root, name + ".md"))
    if not full.startswith(root + os.sep):
        return f"Error: '{title}' would be outside the notes folder."
    name = found[0] if found else name
    if not found:
        _write_atomic(full, text.rstrip() + "\n")
        return f"Created the note '{name}'."
    old = _read(full, os.path.getsize(full) + 1)
    if mode == "append":
        _write_atomic(full, old.rstrip("\n") + ("\n" if old.strip() else "") + text.rstrip() + "\n")
        return f"Added to the note '{name}'."
    kept = _backup(full)
    _write_atomic(full, text.rstrip() + "\n")
    return f"Rewrote the note '{name}'.{kept}"
