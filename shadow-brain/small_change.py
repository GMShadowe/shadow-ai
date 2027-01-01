"""A small change stays small.

Asked to make the numbers on a countdown page bigger, the 4B wrote the whole
page out again and the date it counted to changed on the way. A rewrite that
keeps most of a file but touches it in several places is held back once, with
each of those places listed."""

import difflib
import os

from tools import documents, files

KEPT = 0.6
SHOWN = 8
LINE = 120
CHANGED = ("Wrote ", "Edited ")

HELD = (
    "Not saved yet: {path} already exists, and your version changes it in {count} separate places:\n{places}\n"
    "Make only the changes the user asked for, with edit_file, and leave everything else as it is. "
    "If the user asked for every one of these, call write_file again and it will be saved."
)
NUDGE = (
    "{files} hasn't been changed: your rewrite was held back and nothing was saved. Make the change the user asked for "
    "now with edit_file, or tell them plainly that it isn't done."
)
SEEN = "The change to {files} was never saved. Asked the model to make it."


class SmallChanges:
    """One turn's rewrites. A file this turn already changed is the model's own work in progress and isn't held."""

    def __init__(self):
        self.settled: set[str] = set()
        self.held: dict[str, str] = {}

    def hold(self, name: str, args: dict) -> str | None:
        full, content = _full(args), args.get("content")
        if name != "write_file" or full is None or full in self.settled or not isinstance(content, str):
            return None
        old = _text(full)
        found = places(old, content) if old is not None else []
        if not found:
            return None
        self.settled.add(full)
        self.held[full] = old
        more = [f"- and {len(found) - SHOWN} more"] if len(found) > SHOWN else []
        return HELD.format(path=args["path"], count=len(found), places="\n".join(found[:SHOWN] + more))

    def saw(self, name: str, args: dict, result: str) -> None:
        full = _full(args)
        if name in {"write_file", "edit_file"} and full and result.startswith(CHANGED):
            self.settled.add(full)

    def unsaved(self) -> list[str]:
        """Held files that are still exactly as they were, reported once."""
        waiting = [os.path.basename(full) for full, old in self.held.items() if _text(full) == old]
        self.held = {}
        return waiting


def _full(args: dict) -> str | None:
    try:
        return files._safe_path(str(args["path"])) if args.get("path") else None
    except files.PathRefused:
        return None


def _text(full: str) -> str | None:
    if documents.extension(full) in documents.NOT_TEXT or not os.path.isfile(full):
        return None
    try:
        with open(full, encoding="utf-8") as f:
            return f.read()
    except (OSError, UnicodeDecodeError) as e:
        print(f"[small-change] couldn't compare {full}: {e}")
        return None


def places(old: str, new: str) -> list[str]:
    """Where a rewrite touches the file, or nothing when it is a new version, one change, or only adds lines."""
    before, after = ([line.rstrip() for line in text.splitlines()] for text in (old, new))
    if len(after) < KEPT * len(before):
        return []
    match = difflib.SequenceMatcher(None, before, after, autojunk=False)
    blocks = [(tag, before[a:b], after[c:d]) for tag, a, b, c, d in match.get_opcodes()
              if tag != "equal" and any(before[a:b] + after[c:d])]
    kept = sum(block.size for block in match.get_matching_blocks())
    if len(blocks) < 2 or all(tag == "insert" for tag, _, _ in blocks) or kept < KEPT * len(before):
        return []
    return [f"- {_short(gone)} -> {_short(came)}" for _, gone, came in blocks]


def _short(lines: list[str]) -> str:
    text = " ".join(line.strip() for line in lines if line.strip())
    if not text:
        return "(nothing)"
    return repr(text if len(text) <= LINE else text[:LINE] + "...")
