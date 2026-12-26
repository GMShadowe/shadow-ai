"""One change across many files. Done a file at a time, the 4B ran out of steps
halfway through a rename and left the project broken.

Each result line is worded like edit_file's and move_file's, because changes.py
reads them back one by one to show and undo what a reply did."""
import fnmatch
import os
import re

from config import get_workspace
from tools import documents, files

MAX_FILES = 50
MAX_MOVES = 200
MAX_BYTES = 1_000_000


def _text(full: str) -> str | None:
    """None for anything that isn't text that can be written back exactly."""
    if documents.extension(full) in documents.NOT_TEXT or os.path.getsize(full) > MAX_BYTES:
        return None
    with open(full, "rb") as f:
        data = f.read()
    try:
        return None if b"\0" in data else data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _changes(find: str, replace: str, path: str) -> tuple[list[tuple[str, str, str, int]], list[str]]:
    """([(name, full path, new text, how many)], the words that only contain it)."""
    root, start = get_workspace(), files._safe_path(path)
    word = re.compile((r"(?<!\w)" if re.match(r"\w", find) else "") + re.escape(find) + (r"(?!\w)" if re.search(r"\w\Z", find) else ""))
    near = re.compile(rf"\w*{re.escape(find)}\w*", re.I)
    found, left = [], {}
    for full in [start] if os.path.isfile(start) else sorted(files._walk(start)):
        if os.path.basename(full).startswith(".") and full != start:
            continue
        try:
            files._safe_path(full)
            text = _text(full)
        except (OSError, files.PathRefused):
            continue
        if text is None:
            continue
        new, count = word.subn(lambda m: replace, text)
        left.update(dict.fromkeys(m for m in near.findall(text) if m != find))
        if count:
            found.append((os.path.relpath(full, root), full, new, count))
    return found, list(left)


def _refusal(find: str, replace: str, path: str) -> str | None:
    if not str(find).strip():
        return "Error: find can't be empty."
    if find == replace:
        return "Error: find and replace are the same, so there's nothing to change."
    if not os.path.exists(files._safe_path(path)):
        return f"Error: '{path}' does not exist."
    return None


def describe_replace(find: str = "", replace: str = "", path: str = ".") -> str:
    problem = _refusal(find, replace, path)
    if problem:
        return problem
    found, _ = _changes(find, replace, path)
    if not found:
        return f"Nothing would change: '{find}' isn't in any text file there."
    lines = [f"{name} ({count})" for name, _, _, count in found[:12]]
    more = f" and {len(found) - 12} more" if len(found) > 12 else ""
    return f"Changes '{find}' to '{replace}' in {len(found)} file(s): {', '.join(lines)}{more}"


def replace_everywhere(find: str, replace: str, path: str = ".") -> str:
    problem = _refusal(find, replace, path)
    if problem:
        return problem
    found, left = _changes(find, replace, path)
    other = f"Left alone, because they aren't exactly '{find}': {', '.join(left[:8])}." if left else ""
    if not found:
        return f"Nothing was changed: '{find}' isn't in any text file in {path} as a whole word. {other}".rstrip()
    if len(found) > MAX_FILES:
        return f"Error: that would change {len(found)} files, and the most at once is {MAX_FILES}. Nothing was changed. Give a folder as path."
    lines = []
    for name, full, new, count in found:
        try:
            note = files._backup(full)
            with open(full, "wb") as f:
                f.write(new.encode("utf-8"))
        except OSError as e:
            lines.append(f"Error: couldn't change {name}: {e}.")
            continue
        lines.append(f"Edited {name}: replaced {count} occurrence{'' if count == 1 else 's'}.{note}")
    # The lines that did something first: that is how a result is known to have changed files.
    lines.sort(key=lambda line: line.startswith("Error"))
    return "\n".join([*lines, *([other] if other else [])])


# --- moving ----------------------------------------------------------------

def _wanted(sources) -> list[str]:
    if isinstance(sources, str):
        sources = re.split(r"\n|,(?![^{}]*\})", sources)
    out = []
    for item in (str(s).strip().strip("\"'") for s in sources or []):
        braces = re.search(r"\{([^{}]*)\}", item)
        if braces:
            out += [item[:braces.start()] + part.strip() + item[braces.end():] for part in braces[1].split(",")]
        elif item:
            out.append(item)
    return out


def _plan_moves(sources, dest_folder: str) -> tuple[list[tuple[str, str]], list[str]]:
    """([(from, to)] as workspace paths, what can't be moved and why)."""
    root, dest = get_workspace(), files._safe_path(dest_folder)
    moves, problems, taken = [], [], set()
    for item in _wanted(sources):
        full = files._safe_path(item)
        pattern = os.path.basename(item.rstrip("/"))
        wild = not os.path.lexists(full) and any(c in pattern for c in "*?[")
        if wild:
            folder = os.path.dirname(full)
            names = sorted(os.listdir(folder)) if os.path.isdir(folder) else []
            matched = [os.path.join(folder, n) for n in names
                       if not n.startswith(".") and fnmatch.fnmatchcase(files._fold(n), files._fold(pattern))]
            if not matched:
                problems.append(f"nothing matches '{item}'")
        else:
            matched = [full] if os.path.exists(full) else []
            if not matched:
                problems.append(f"'{item}' does not exist")
        for src in matched:
            name, to = os.path.relpath(src, root), os.path.join(dest, os.path.basename(src))
            if src in taken or src == to or (wild and files._inside(dest, src)):
                continue
            if files._inside(dest, src) or files._inside(os.path.realpath(files.DATA_DIR), src):
                problems.append(f"'{name}' can't be moved there")
            elif os.path.lexists(to) or to in {t for _, t in moves}:
                problems.append(f"'{name}' stayed where it was: there is already a {os.path.basename(src)} in {dest_folder}")
            else:
                taken.add(src)
                moves.append((src, to))
    return [(os.path.relpath(a, root), os.path.relpath(b, root)) for a, b in moves], problems


def describe_moves(sources=None, dest_folder: str = "") -> str:
    moves, problems = _plan_moves(sources, dest_folder)
    names = ", ".join(a for a, _ in moves[:12]) + (f" and {len(moves) - 12} more" if len(moves) > 12 else "")
    return (f"Moves {len(moves)} into {dest_folder}: {names}" if moves else "Nothing would move") + "".join(f". {p[0].upper() + p[1:]}" for p in problems[:5])


def move_files(sources, dest_folder: str) -> str:
    root, dest = get_workspace(), files._safe_path(dest_folder)
    if os.path.exists(dest) and not os.path.isdir(dest):
        return f"Error: '{dest_folder}' is a file, not a folder."
    moves, problems = _plan_moves(sources, dest_folder)
    if len(moves) > MAX_MOVES:
        return f"Error: that is {len(moves)} files, and the most at once is {MAX_MOVES}. Nothing was moved."
    done = []
    for src, to in moves:
        try:
            os.makedirs(dest, exist_ok=True)
            os.rename(os.path.join(root, src), os.path.join(root, to))
            done.append(f"Moved {src} to {to}.")
        except OSError as e:
            problems.append(f"'{src}' couldn't be moved: {e}")
    if not done:
        return "Error: nothing was moved: " + ("; ".join(problems) or f"everything named is already in {dest_folder}") + "."
    return "\n".join(done + [f"Not moved: {p}." for p in problems])
