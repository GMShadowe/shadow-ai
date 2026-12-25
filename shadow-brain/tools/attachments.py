"""Files coming in and going out: what the user attaches is copied into the
workspace, so every file tool works on it, and what Shadow hands over is shown
as a card to open or download."""
import os
import re
import shutil
import tempfile
import threading
import unicodedata
import zipfile

import attached
from config import get_workspace
from tools import documents, files

FOLDER = "Attachments"
MAX_FILE_BYTES = 200 * 1024 * 1024
MAX_FILES = 500
MAX_ZIP_BYTES = 2 * 1024 ** 3
FIRST_READ = 24000  # characters read for the model before it answers, shared by everything attached
FOLDER_READS = 3

# Uploaded and not sent yet: only these may be taken back by the composer.
_unsent: set[str] = set()
_lock = threading.Lock()


class AttachError(ValueError):
    pass


def _clean(name: str) -> str:
    """Safe as a file name and inside the message's square brackets."""
    name = unicodedata.normalize("NFC", name).replace("[", "(").replace("]", ")")
    name = re.sub(r'[\x00-\x1f\x7f/\\:]', "-", name).strip().lstrip(".").strip()
    stem, ext = os.path.splitext(name)
    return (stem[:120] + ext[:20]) or "file"


def _new_top(name: str) -> str:
    stem, ext = os.path.splitext(_clean(name))
    base = files._safe_path(FOLDER)
    os.makedirs(base, exist_ok=True)
    number = 1
    while True:
        top = f"{FOLDER}/{stem}{f' {number}' if number > 1 else ''}{ext}"
        if not os.path.lexists(os.path.join(get_workspace(), top)) and top not in _unsent:
            _unsent.add(top)
            return top
        number += 1


def place(path: str, top: str | None = None) -> tuple[str, str]:
    """Where an upload goes, as (the attachment it belongs to, the full path).
    `path` is a name, or folder/inside/name for a file of a dropped folder;
    `top` is what the first file of that folder was given."""
    parts = [p for p in path.replace("\\", "/").split("/") if p not in ("", ".", "..")]
    if not parts:
        raise AttachError("That file has no name.")
    if any(p in files.SKIP_DIRS or p.startswith(".") for p in parts):
        raise AttachError("Hidden and generated files are left out.")
    with _lock:
        if top is None:
            top = _new_top(parts[0])
        elif top not in _unsent or len(parts) < 2:
            raise AttachError("That folder was already sent. Attach it again.")
    full = files._safe_path("/".join([top, *(_clean(p) for p in parts[1:])]))
    if len(parts) > 1 and sum(1 for _ in files._walk(files._safe_path(top))) >= MAX_FILES:
        raise AttachError(f"That folder has over {MAX_FILES} files. Attach a smaller one.")
    os.makedirs(os.path.dirname(full), exist_ok=True)
    return top, full


def take_back(top: str) -> bool:
    with _lock:
        if top not in _unsent:
            return False
        _unsent.discard(top)
    full = files._safe_path(top)
    if os.path.isdir(full):
        shutil.rmtree(full)
    elif os.path.exists(full):
        os.remove(full)
    return True


def lines_for(paths: list[str]) -> str:
    """The text a message carries for its attachments."""
    out = ""
    for path in paths:
        if not re.fullmatch(rf"{FOLDER}/[^/\[\]\n]+", path) or not os.path.exists(files._safe_path(path)):
            raise AttachError("An attached file isn't there any more. Attach it again.")
        out += attached.line(path, os.path.isdir(files._safe_path(path)))
    with _lock:
        _unsent.difference_update(paths)
    return out


def first_look(paths: list[str]) -> list[tuple[str, dict, str]]:
    """What the model gets with the question, as (tool, arguments, result): a
    folder's listing, and the start of what was attached."""
    calls, to_read = [], []
    for path in paths:
        full = files._safe_path(path)
        if os.path.isdir(full):
            calls.append(("list_dir", {"path": path}, files.list_dir(path)))
            inside = [os.path.relpath(f, get_workspace()) for f in sorted(files._walk(full))]
            if len(inside) <= FOLDER_READS:
                to_read += inside
        else:
            to_read.append(path)
    share = max(2000, FIRST_READ // max(1, len(to_read)))
    return calls + [("read_file", {"path": p}, files.read_file(p, limit=share)) for p in to_read]


def info(path: str) -> dict:
    full = files._safe_path(path)
    if not os.path.exists(full):
        raise FileNotFoundError(path)
    folder = os.path.isdir(full)
    inside = [f for f in files._walk(full) if not os.path.islink(f)] if folder else [full]
    return {"path": os.path.relpath(full, get_workspace()), "name": os.path.basename(full), "folder": folder,
            "files": len(inside), "bytes": sum(os.path.getsize(f) for f in inside),
            "kind": "Folder" if folder else documents.KINDS.get(
                documents.extension(full), documents.extension(full).lstrip(".").upper() or "File")}


def zipped(path: str) -> str:
    """A temporary zip of a folder. The caller deletes it."""
    full = files._safe_path(path)
    if info(path)["bytes"] > MAX_ZIP_BYTES:
        raise AttachError("That folder is over 2 GB. Open it in Finder instead.")
    handle, target = tempfile.mkstemp(suffix=".zip")
    os.close(handle)
    top = os.path.basename(full)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
        for f in files._walk(full):
            if not os.path.islink(f):
                z.write(f, os.path.join(top, os.path.relpath(f, full)))
    return target


def give_file(path: str) -> str:
    try:
        found = info(path)
    except FileNotFoundError:
        return f"Error: '{path}' does not exist. Use find_files to look for it by name."
    what = f"the folder {found['path']} ({found['files']} files)" if found["folder"] else found["path"]
    return (f"Shown: a card for {what} is on the user's screen, with buttons to open it, show it in the file manager "
            "and download it. Say in one sentence what it is; don't repeat its path or contents.")
