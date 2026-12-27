"""File tools. Everything is locked inside WORKSPACE so the model
can't touch the rest of your computer."""

import fnmatch
import os
import shutil
import time
import unicodedata
import uuid

from config import get_workspace
from tools import documents

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__"}

# write_file with empty content is a delete, so the old version is copied here first.
BACKUP_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "backups")
MAX_BACKUPS = 100
MAX_BACKUP_BYTES = 20 * 1024 * 1024


DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")


class PathRefused(ValueError):
    pass


def _inside(full: str, folder: str) -> bool:
    folder = os.path.realpath(folder)
    return full == folder or full.startswith(folder + os.sep)


def _readable_path(path: str) -> str:
    """For reading only: the workspace, or the folder of an added skill, so a
    skill's own files can be read but never changed."""
    full = os.path.realpath(os.path.join(get_workspace(), path))
    skills = os.path.realpath(os.path.join(DATA_DIR, "skills"))
    if _inside(full, skills) and full != skills:
        return full
    return _safe_path(path)


def _safe_path(path: str) -> str:
    root = get_workspace()
    # The 4B copies the workspace's full path without its first slash, which would nest it inside itself.
    bare = root.lstrip(os.sep)
    if (path == bare or path.startswith(bare + os.sep)) and not os.path.exists(os.path.join(root, path)):
        path = path[len(bare):].lstrip(os.sep)
    full = os.path.realpath(os.path.join(root, path))
    if full != root and not full.startswith(root + os.sep):
        raise PathRefused(f"Path escapes the workspace: {path}")
    # Holds the API key and access token; refused even inside the workspace.
    if _inside(full, DATA_DIR):
        raise PathRefused(f"{path} is inside Shadow's own data folder, which the file tools never touch.")
    return full


def _walk(start: str):
    data = os.path.realpath(DATA_DIR)
    for dirpath, dirnames, filenames in os.walk(start):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")
                       and os.path.realpath(os.path.join(dirpath, d)) != data]
        for name in filenames:
            yield os.path.join(dirpath, name)


def _backup(full: str) -> str:
    rel = os.path.relpath(full, get_workspace())
    try:
        size = os.path.getsize(full)
        if size > MAX_BACKUP_BYTES:
            return f" No backup of the old version was kept: it is over {MAX_BACKUP_BYTES // (1024 * 1024)}MB."
        os.makedirs(BACKUP_DIR, mode=0o700, exist_ok=True)
        flat = rel.replace(os.sep, "__")[-120:]
        name = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}-{flat}"
        dest = os.path.join(BACKUP_DIR, name)
        shutil.copyfile(full, dest)
        os.chmod(dest, 0o600)
        os.utime(dest, (os.path.getatime(full), os.path.getmtime(full)))
        _prune_backups()
    except OSError as e:
        print(f"[files] couldn't back up {rel}: {e}")
        return f" Warning: the old version could not be backed up ({e})."
    return f" The previous version was kept in Shadow's backups as {name}."


def _prune_backups() -> None:
    names = sorted(os.listdir(BACKUP_DIR))
    for old in names[:-MAX_BACKUPS]:
        try:
            os.remove(os.path.join(BACKUP_DIR, old))
        except OSError as e:
            print(f"[files] couldn't prune backup {old}: {e}")


READ_LIMIT = 8000


def _line_number(value, name: str) -> int | None | str:
    if value in (None, ""):
        return None
    try:
        number = int(value)
    except (TypeError, ValueError):
        return f"Error: {name} must be a line number, like 120."
    return max(1, number)


def _text_of(full: str) -> str:
    """A file as text, a PDF or Word file included. Raises DocumentError."""
    if documents.is_document(full):
        return documents.read(full)
    with open(full, "rb") as f:
        if b"\0" in f.read(8192):
            raise documents.DocumentError("it isn't text or a kind of document Shadow can read")
    with open(full, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def read_file(path: str, start_line=None, end_line=None, limit: int = READ_LIMIT) -> str:
    """A small file comes back whole. A big one, or a range, comes back with a
    header saying which lines these are - never numbered line by line, since
    a small model copies the numbers into edit_file and the edit misses."""
    full = _readable_path(path)
    if os.path.isdir(full):
        return f"{path} is a folder. What's in it:\n{list_dir(path)}"
    if not os.path.isfile(full):
        return f"Error: file '{path}' does not exist."
    try:
        content = _text_of(full)
    except documents.DocumentError as e:
        return f"Error: couldn't read '{path}': {e}."
    start, end = _line_number(start_line, "start_line"), _line_number(end_line, "end_line")
    for value in (start, end):
        if isinstance(value, str):
            return value
    if start is None and end is None and len(content) <= limit:
        return content
    lines = content.splitlines(keepends=True)
    total = len(lines)
    first = start or 1
    if first > total:
        return f"Error: {path} has only {total} lines."
    last = min(end or total, total)
    if last < first:
        return "Error: end_line comes before start_line."
    shown, size = [], 0
    for line in lines[first - 1:last]:
        if size + len(line) > limit and shown:
            break
        shown.append(line)
        size += len(line)
    last_shown = first + len(shown) - 1
    header = f"[{path}: lines {first}-{last_shown} of {total}]\n"
    more = (f"\n[{total - last_shown} more lines; read them with start_line={last_shown + 1}]"
            if last_shown < total else "")
    return header + "".join(shown).rstrip("\n") + more


def write_file(path: str, content: str) -> str:
    full = _safe_path(path)
    if os.path.isdir(full):
        return f"Error: '{path}' is a folder, not a file."
    if documents.extension(full) in documents.WRITABLE:
        return _write_document(path, full, content)
    if documents.extension(full) in documents.NOT_TEXT:
        return (f"Error: write_file can't make a {documents.extension(full)} file. It makes text files, "
                ".docx, .pdf and .xlsx.")
    note = ""
    if os.path.isfile(full):
        unchanged = False
        if os.path.getsize(full) == len(content.encode("utf-8")):
            with open(full, "r", encoding="utf-8", errors="replace") as f:
                unchanged = f.read() == content
        if unchanged:
            return f"{path} already has exactly this content, so nothing was changed."
        note = _backup(full)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content)
    return f"Wrote {len(content)} characters to {path}.{note}"


def _write_document(path: str, full: str, content: str) -> str:
    note = ""
    if os.path.isfile(full):
        if not documents.made_by_shadow(full):
            stem, ext = os.path.splitext(path)
            return (f"Error: '{path}' was made in another app, and writing over it would lose its layout and pictures. "
                    f"Nothing was changed. Write the new version beside it, as '{stem} (Shadow){ext}'.")
        note = _backup(full)
    try:
        data = documents.make(full, content)
    except documents.DocumentError as e:
        return f"Error: couldn't make '{path}': {e}."
    os.makedirs(os.path.dirname(full), exist_ok=True)
    part = f"{full}.{uuid.uuid4().hex[:6]}.part"
    with open(part, "wb") as f:
        f.write(data)
    os.replace(part, full)
    return f"Wrote {path}, a real {documents.KINDS[documents.extension(full)]} made from your text.{note}"


def edit_file(path: str, find: str, replace: str) -> str:
    full = _safe_path(path)
    if not os.path.isfile(full):
        return f"Error: file '{path}' does not exist."
    if documents.extension(full) in documents.NOT_TEXT:
        return (f"Error: edit_file only changes text files. For '{path}', read it with read_file, then write the whole "
                "changed version with write_file.")
    with open(full, "r", encoding="utf-8") as f:
        content = f.read()

    count = content.count(find)
    if count == 0:
        return "Error: the text to find was not in the file. Read the file first and copy the exact text."
    if count > 1:
        return f"Error: that text appears {count} times. Include more surrounding text so it matches only once."

    note = _backup(full)
    with open(full, "w", encoding="utf-8") as f:
        f.write(content.replace(find, replace, 1))
    return f"Edited {path}: replaced 1 occurrence.{note}"


LISTED = 120


def _size(full: str) -> str:
    try:
        size = os.path.getsize(full)
    except OSError:
        return ""
    for unit in ("bytes", "KB", "MB"):
        if size < 1024 or unit == "MB":
            return f"  ({size:.0f} {unit})" if unit == "bytes" or size >= 10 else f"  ({size:.1f} {unit})"
        size /= 1024


def list_dir(path: str = ".") -> str:
    full = _readable_path(path)
    if not os.path.isdir(full):
        return f"Error: folder '{path}' does not exist."
    entries = sorted(os.listdir(full))
    if not entries:
        return "(empty folder)"
    lines, room = [], LISTED
    for name in entries[:LISTED]:
        inside = os.path.join(full, name)
        if not os.path.isdir(inside):
            lines.append(f"[file] {name}{_size(inside)}")
            continue
        below = [] if name in SKIP_DIRS or name.startswith(".") else sorted(_walk(inside))
        lines.append(f"[dir ] {name}" + (f"  ({len(below)} files)" if below else ""))
        # A small folder's files are listed too, so one look is enough.
        if below and len(below) <= room - len(entries):
            lines += [f"[file] {os.path.relpath(f, full)}{_size(f)}" for f in below]
            room -= len(below)
    if len(entries) > LISTED:
        lines.append(f"...[{len(entries) - LISTED} more]")
    return "\n".join(lines)


def find_files(pattern: str) -> str:
    """Files and folders by name; a folder ends in /. A plain word matches
    anywhere in a name, since a small model leaves the wildcards out."""
    root = get_workspace()
    wanted = _fold(pattern)
    exact = wanted.strip("/")
    loose = exact if any(c in exact for c in "*?[") else f"*{exact}*"
    everything = [(os.path.relpath(f, root), _fold(os.path.basename(f))) for f in _walk(root)]
    folders = {os.path.dirname(rel) for rel, _ in everything}
    folders |= {parent for d in folders for parent in _parents(d)}
    everything += [(d + "/", _fold(os.path.basename(d))) for d in folders if d]
    matches = ([rel for rel, name in everything if fnmatch.fnmatch(name, exact)]
               or [rel for rel, name in everything if fnmatch.fnmatch(name, loose)])
    if not matches:
        return f"No files or folders matched '{pattern}'."
    return "\n".join(sorted(matches)[:100] + (["...[more results cut off]"] if len(matches) > 100 else []))


def _fold(name: str) -> str:
    # A Mac can store "é" as two characters, which then never matches a typed one.
    return unicodedata.normalize("NFC", name).lower()


def _parents(folder: str):
    while folder := os.path.dirname(folder):
        yield folder


CONTEXT_UNDER = 10
# shortcut: later documents go unsearched in a huge folder; keep an index if that comes up.
SEARCHED_DOCUMENTS = 100


def search_text(query: str, path: str = ".") -> str:
    """file:line: text for each match. With only a few matches, the line
    before and after each comes too (file-line- text), so the model can edit
    without reading the whole file first."""
    root = get_workspace()
    start = _safe_path(path)
    if not os.path.exists(start):
        return f"Error: '{path}' does not exist."
    needle = query.lower()
    opened = 0
    hits: list[tuple[str, list[str], int]] = []
    for full in [start] if os.path.isfile(start) else _walk(start):
        try:
            if documents.is_document(full):
                if documents.extension(full) in documents.PICTURES or opened >= SEARCHED_DOCUMENTS:
                    continue
                opened += 1
                lines = documents.read(full).splitlines()
            elif os.path.getsize(full) > 1_000_000:
                continue
            else:
                with open(full, "r", encoding="utf-8", errors="ignore") as f:
                    lines = f.read().splitlines()
        except (OSError, documents.DocumentError):
            continue
        rel = os.path.relpath(full, root)
        for i, line in enumerate(lines, start=1):
            if needle in line.lower():
                hits.append((rel, lines, i))
                if len(hits) >= 50:
                    break
        if len(hits) >= 50:
            break
    if not hits:
        return f"'{query}' isn't in {path}." if os.path.isfile(start) else f"No files contain '{query}'."
    out = []
    for rel, lines, i in hits:
        if len(hits) <= CONTEXT_UNDER:
            if i > 1:
                out.append(f"{rel}-{i - 1}- {lines[i - 2].rstrip()[:200]}")
            out.append(f"{rel}:{i}: {lines[i - 1].strip()[:200]}")
            if i < len(lines):
                out.append(f"{rel}-{i + 1}- {lines[i].rstrip()[:200]}")
            out.append("")
        else:
            out.append(f"{rel}:{i}: {lines[i - 1].strip()[:200]}")
    text = "\n".join(out).rstrip()
    return text + ("\n...[more results cut off]" if len(hits) >= 50 else "")


def move_file(source: str, dest: str) -> str:
    src = _safe_path(source)
    dst = _safe_path(dest)
    if not os.path.exists(src):
        return f"Error: '{source}' does not exist."
    if os.path.exists(dst):
        return f"Error: '{dest}' already exists. Pick a different name."
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    os.rename(src, dst)
    return f"Moved {source} to {dest}."


def delete_file(path: str) -> str:
    full = _safe_path(path)
    if not os.path.isfile(full):
        return f"Error: '{path}' is not a file that exists."
    from tools.undo_copy import trash
    note = _backup(full)
    try:
        trash(full)
    except OSError as e:
        print(f"[files] the Trash didn't take {path}: {e}")
        if "was kept in" not in note:
            return f"Error: couldn't move '{path}' to the Trash ({e}) and no backup could be made, so it was left alone."
        os.remove(full)
    return f"Deleted {path}.{note}"


def describe_delete_dir(path: str = "") -> str:
    full = _safe_path(path)
    if not os.path.isdir(full):
        return "There is no such folder, so nothing would be deleted."
    count = sum(len(names) for _, _, names in os.walk(full))
    return f"Moves the folder and the {count:,} {'file' if count == 1 else 'files'} in it to the Trash."


def delete_dir(path: str) -> str:
    from tools.undo_copy import UndoCopy, trash
    full = _safe_path(path)
    if full == get_workspace():
        return "Error: refusing to delete the whole workspace folder."
    if not os.path.isdir(full):
        return f"Error: '{path}' is not a folder that exists."
    if _inside(os.path.realpath(DATA_DIR), full):
        return f"Error: '{path}' holds Shadow's own data folder, so it can't be deleted from here."
    copy = UndoCopy(full)
    try:
        trash(full)
    except OSError as e:
        copy.settle()
        return f"Error: couldn't move '{path}' to the Trash, so it was left alone: {e}"
    return f"Deleted the folder {path} and everything in it. It is in the Trash, and Undo under your reply brings it back.{copy.settle()}"
