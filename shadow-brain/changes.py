"""What one reply did to the workspace's files, and putting it back.

Nothing extra is recorded: a reply is saved with its tool calls, and the result
of each one that replaced a file names the backup it made. A shell command's
result names the undo copy taken before it, which holds its list of files."""
import difflib
import os
import re
import shutil
from datetime import datetime

from config import get_workspace
from tools import documents, files, undo_copy

BACKUP_RE = re.compile(r"The previous version was kept in Shadow's backups as ([^/\\]+)\.\Z")
EDITED_RE = re.compile(r"Edited (.+): replaced \d+ occurrences?\.")
DONE = {"write_file": "Wrote ", "edit_file": "Edited ", "move_file": "Moved ", "delete_file": "Deleted ",
        "delete_dir": "Deleted "}
CREATED, SAME, LOST = "created", "same", "lost"
MAX_ROWS = 200
MAX_DIFF_LINES = 400
MAX_DIFF_BYTES = 400_000


class ChangeError(ValueError):
    pass


def _moved(line: str) -> dict | None:
    """The two paths in "Moved a/x.txt to b/x.txt.": a name can hold " to " itself."""
    words = line.removeprefix("Moved ").removesuffix(".").split(" to ")
    for cut in range(1, len(words)):
        old, new = " to ".join(words[:cut]), " to ".join(words[cut:])
        if os.path.basename(old) == os.path.basename(new):
            return {"source": old, "dest": new}
    return None


def each(call: dict) -> list[dict]:
    """A call that changed many files as one call per file, read from its result."""
    lines = str(call.get("result") or "").splitlines()
    if call.get("name") == "move_files":
        return [{"name": "move_file", "args": paths, "result": line} for line in lines
                if line.startswith("Moved ") and (paths := _moved(line))]
    if call.get("name") == "replace_everywhere":
        return [{"name": "edit_file", "args": {"path": found[1]}, "result": line} for line in lines
                if (found := EDITED_RE.match(line))]
    if call.get("name") in {"run_command", "delete_dir"}:
        return undo_copy.calls(str(call.get("result") or "")) or [call]
    return [call]


def _done(tools: list[dict]) -> list[dict]:
    return [t for call in tools or [] for t in each(call) if t.get("kind") != "permission" and t.get("name") in DONE
            and str(t.get("result") or "").startswith(DONE[t["name"]])]


def stamp(meta: dict) -> dict:
    """The workspace a reply's paths belong to: the same path in another
    workspace is somebody else's file."""
    return {**meta, "workspace": get_workspace()} if _done(meta.get("tools")) else meta


def _rel(path) -> str:
    return os.path.relpath(files._safe_path(str(path)), get_workspace())


def _under(path: str, folder: str) -> bool:
    return path.startswith(folder + os.sep)


def _net(tools: list[dict]) -> tuple[dict, dict]:
    """(there, gone): each path the reply left behind, or took away, with the
    path it had before the reply and the backup of what it held then."""
    there: dict[str, tuple[str, str]] = {}
    gone: dict[str, tuple[str, str]] = {}
    for call in _done(tools):
        args, result = call.get("args") or {}, call["result"]
        if call["name"] == "move_file":
            old, new = _rel(args.get("source")), _rel(args.get("dest"))
            for path in [p for p in there if _under(p, old)]:
                there[new + path[len(old):]] = there.pop(path)
            there[new] = there.pop(old, (old, SAME))
            continue
        path = _rel(args.get("path"))
        kept = BACKUP_RE.search(result)
        if call["name"] == "delete_dir":
            for inside in [p for p in there if _under(p, path)]:
                there.pop(inside)
            there.pop(path, None)
            gone[path] = (path, LOST)
        elif call["name"] == "delete_file":
            origin, before = there.pop(path, (path, SAME))
            if before == SAME:
                before = kept.group(1) if kept else LOST
            if before != CREATED:
                gone[path] = (origin, before)
        elif path not in there and path in gone:
            there[path] = gone.pop(path)
        elif path not in there:
            fresh = call["name"] == "write_file" and result.rstrip().endswith((f"to {args.get('path')}.", "from your text."))
            there[path] = (path, kept.group(1) if kept else CREATED if fresh else LOST)
        elif there[path][1] == SAME:
            there[path] = (there[path][0], kept.group(1) if kept else LOST)
    return there, gone


def _backup_path(name: str) -> str:
    return undo_copy.ref_path(name) or os.path.join(files.BACKUP_DIR, os.path.basename(name))


def _text(full: str) -> str | None:
    """None for anything that isn't text small enough to compare."""
    if documents.extension(full) in documents.NOT_TEXT or os.path.getsize(full) > MAX_DIFF_BYTES:
        return None
    with open(full, "rb") as f:
        data = f.read()
    try:
        return None if b"\0" in data else data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def _diff(before: str, after: str) -> dict:
    lines = [line for line in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=3)][2:]
    return {"added": sum(line[0] == "+" for line in lines), "removed": sum(line[0] == "-" for line in lines),
            "lines": lines[:MAX_DIFF_LINES], "cut": max(0, len(lines) - MAX_DIFF_LINES)}


def _entry(path: str, origin: str, before: str, deleted: bool) -> dict:
    status = "deleted" if deleted else "new" if before == CREATED else "moved" if before == SAME else "edited"
    entry = {"path": path, "status": status, "was": origin if origin != path else None,
             "added": 0, "removed": 0, "lines": [], "cut": 0}
    full = files._safe_path(path)
    try:
        if before in (SAME, LOST) or os.path.isdir(full):
            return entry
        old = "" if before == CREATED else _text(_backup_path(before))
        new = "" if deleted else _text(full)
        if old is not None and new is not None:
            entry.update(_diff(old, new))
    except OSError as e:
        print(f"[changes] couldn't compare {path}: {e}")
    return entry


def _blocked(message: dict, there: dict, gone: dict) -> str | None:
    """Why this reply can't be undone, or None."""
    if message["meta"].get("undone"):
        return "These changes were already undone."
    if not there and not gone:
        return "This reply left the files as they were."
    saved = datetime.fromisoformat(message["created_at"]).timestamp()
    for path, (origin, before) in [*there.items(), *gone.items()]:
        if before == LOST:
            return f"Shadow has no copy of what '{path}' was before, so this can't be undone."
        if before not in (CREATED, SAME) and not os.path.isfile(_backup_path(before)):
            return f"The older version of '{path}' isn't in Shadow's backups any more. Only the newest are kept."
    for path, (origin, _) in there.items():
        full = files._safe_path(path)
        if not os.path.exists(full):
            return f"'{path}' was moved or deleted after this reply, so it can't be undone."
        if os.path.isfile(full) and os.path.getmtime(full) > saved + 1:
            return f"'{path}' was changed again after this reply. Undo the later change first."
        made_here = there.get(origin, (None, None))[1] == CREATED
        if origin != path and not made_here and os.path.exists(files._safe_path(origin)):
            return f"There is a new '{origin}' now, so '{path}' can't be moved back."
    for origin, _ in gone.values():
        leaving = origin in there and (there[origin][1] == CREATED or there[origin][0] != origin)
        if not leaving and os.path.exists(files._safe_path(origin)):
            return f"There is a new '{origin}' now, so the deleted one can't be put back."
    return None


def _read(message: dict) -> tuple[dict, dict]:
    if message["meta"].get("workspace") != get_workspace():
        raise ChangeError("Those files are in a different workspace folder. Switch back to it in Settings first.")
    try:
        return _net(message["meta"].get("tools"))
    except files.PathRefused as e:
        raise ChangeError(str(e)) from e


def of(message: dict) -> dict:
    there, gone = _read(message)
    undone = bool(message["meta"].get("undone"))
    # git's own files are put back with the rest, but aren't worth a row each.
    changed = [] if undone else [(p, *was, False) for p, was in there.items()] + [(p, *was, True) for p, was in gone.items()]
    changed = [c for c in changed if ".git" not in c[0].split(os.sep)] or changed
    return {"files": [_entry(*c) for c in changed[:MAX_ROWS]], "total": len(changed), "undone": undone, "blocked": _blocked(message, there, gone)}


def undo(message: dict) -> list[str]:
    """Puts every file back as it was before the reply. What is there now is
    backed up first, so an undo can't lose anything either."""
    there, gone = _read(message)
    problem = _blocked(message, there, gone)
    if problem:
        raise ChangeError(problem)
    # Read before the first new backup, which can push the oldest ones out.
    old = {}
    for _, before in [*there.values(), *gone.values()]:
        if before not in (CREATED, SAME) and not undo_copy.ref_path(before):
            with open(_backup_path(before), "rb") as f:
                old[before] = (f.read(), os.path.getmtime(_backup_path(before)))
    copy = undo_copy.UndoCopy()
    if copy.failed:
        raise ChangeError(f"Nothing was undone: what is there now couldn't be copied first, because {copy.failed}.")
    for path, (_, before) in there.items():
        full = files._safe_path(path)
        if before == CREATED:
            os.remove(full)
        elif before != SAME:
            _put(full, before, old)
    moved = {p: origin for p, (origin, before) in there.items() if origin != p and before != CREATED}
    for path in sorted(moved, key=lambda p: -p.count(os.sep)):
        with_folder = any(_under(path, f) and moved[path] == moved[f] + path[len(f):] for f in moved)
        if not with_folder:
            dest = files._safe_path(moved[path])
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            os.rename(files._safe_path(path), dest)
    for origin, before in gone.values():
        full = files._safe_path(origin)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        _put(full, before, old)
    copy.settle()
    return sorted({*there, *gone})


def _put(full: str, before: str, old: dict) -> None:
    if kept := undo_copy.ref_path(before):
        part = full + ".shadow-undo"
        shutil.copy2(kept, part)
        os.replace(part, full)
        return
    data, modified = old[before]
    with open(full, "wb") as f:
        f.write(data)
    # Its old time, or the reply before this one would look changed since.
    os.utime(full, (modified, modified))
