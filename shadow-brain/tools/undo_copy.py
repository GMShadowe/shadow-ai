"""A copy of the workspace taken before something that can change any of it, so what
a command did can be listed and put back. Afterwards only the files that changed are kept."""
import ctypes
import json
import os
import platform
import re
import shutil
import subprocess
import time
import uuid

from config import get_workspace
from tools import files

MAX_FILES = 20_000
MAX_PLAIN_COPY = 300 * 1024 * 1024
MAX_KEPT = 30
NAMED = 5
RESULT_RE = re.compile(r"\[files: [^\n]*; undo copy ([\w-]+)\]\Z")
REF_RE = re.compile(r"undo~([\w-]+)~(\d+)")
# Rebuilt by a package manager, and big enough to make every command wait.
REBUILT = {"node_modules", ".venv", "venv", "__pycache__"}

_libc = ctypes.CDLL(None, use_errno=True) if platform.system() == "Darwin" else None


def _dir() -> str:
    return os.path.join(files.DATA_DIR, "undo")


def _clone(src: str, dest: str) -> bool:
    """An APFS clone: instant, and takes no space until one side changes."""
    return _libc is not None and _libc.clonefile(os.fsencode(src), os.fsencode(dest), 0) == 0


def _copy(src: str, dest: str) -> None:
    if not _clone(src, dest):
        shutil.copy2(src, dest)


def _seen(root: str) -> dict[str, tuple[int, int, int]]:
    """Every file under root by its path in the workspace. Stops past MAX_FILES."""
    workspace, data = get_workspace(), os.path.realpath(files.DATA_DIR)
    out = {}
    for folder, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in REBUILT and os.path.realpath(os.path.join(folder, d)) != data]
        for name in names:
            if name == ".DS_Store":
                continue
            full = os.path.join(folder, name)
            try:
                stat = os.lstat(full)
            except OSError:
                continue
            if not os.path.islink(full) and os.path.isfile(full):
                out[os.path.relpath(full, workspace)] = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
        if len(out) > MAX_FILES:
            break
    return out


def problem(seen: dict | None = None) -> str | None:
    """Why a copy can't be taken, or None."""
    seen = _seen(get_workspace()) if seen is None else seen
    if len(seen) > MAX_FILES:
        return f"the workspace has more than {MAX_FILES:,} files"
    if _libc is None and sum(size for _, size, _ in seen.values()) > MAX_PLAIN_COPY:
        return f"the workspace is over {MAX_PLAIN_COPY // (1024 * 1024)}MB"
    return None


class UndoCopy:
    def __init__(self, root: str | None = None):
        self.root = root or get_workspace()
        self.id = f"{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
        self.dir = os.path.join(_dir(), self.id)
        self.before = _seen(self.root)
        self.number: dict[str, int] = {}
        self.failed = problem(self.before)
        if self.failed:
            return
        try:
            os.makedirs(self.dir, mode=0o700)
            for n, path in enumerate(self.before):
                _copy(os.path.join(get_workspace(), path), os.path.join(self.dir, str(n)))
                self.number[path] = n
        except OSError as e:
            self.failed = f"copying it failed ({e})"
            shutil.rmtree(self.dir, ignore_errors=True)

    def settle(self) -> str:
        """Keeps what is needed to undo, and says what changed in one line."""
        if self.failed:
            print(f"[undo] no copy was taken: {self.failed}")
            return f"\n[no undo copy: {self.failed}, so what this changed can't be undone]"
        now = _seen(self.root)
        new = sorted(now.keys() - self.before.keys())
        deleted = sorted(self.before.keys() - now.keys())
        changed = sorted(p for p in now.keys() & self.before.keys() if now[p] != self.before[p])
        if not (new or deleted or changed):
            shutil.rmtree(self.dir, ignore_errors=True)
            return ""
        keep = {self.number[p] for p in [*changed, *deleted]}
        for n in set(self.number.values()) - keep:
            os.remove(os.path.join(self.dir, str(n)))
        with open(os.path.join(self.dir, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump({"new": new, "changed": {p: self.number[p] for p in changed},
                       "deleted": {p: self.number[p] for p in deleted}}, f)
        _prune()
        parts = [f"{len(paths):,} {word} ({_some(paths)})" for word, paths in
                 (("new", new), ("changed", changed), ("deleted", deleted)) if paths]
        return f"\n[files: {', '.join(parts)}; undo copy {self.id}]"

    def trash_deleted(self) -> None:
        """What a command deleted goes to the Trash as well, since undo copies don't last."""
        gone = {p: n for p, n in self.number.items() if not os.path.lexists(os.path.join(get_workspace(), p))}
        if not gone:
            return
        folder = os.path.join(_dir(), f"Deleted by Shadow {time.strftime('%Y-%m-%d %H.%M.%S')} {self.id[-6:]}")
        try:
            for path, n in gone.items():
                dest = os.path.join(folder, path)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                _copy(os.path.join(self.dir, str(n)), dest)
            trash(folder)
        except OSError as e:
            print(f"[undo] couldn't put what was deleted in the Trash: {e}")
        finally:
            shutil.rmtree(folder, ignore_errors=True)


def _some(paths: list[str]) -> str:
    paths = sorted(paths, key=lambda p: ".git" in p.split(os.sep))
    more = len(paths) - NAMED
    return ", ".join(paths[:NAMED]).replace("\n", " ") + (f" and {more:,} more" if more > 0 else "")


def _prune() -> None:
    """Drops the oldest copies. Their lists stay, so an old reply still says what it changed."""
    kept = sorted(d for d in os.listdir(_dir()) if os.path.exists(os.path.join(_dir(), d, "manifest.json")))
    for old in kept[:-MAX_KEPT]:
        for name in os.listdir(os.path.join(_dir(), old)):
            if name != "manifest.json":
                os.remove(os.path.join(_dir(), old, name))


def ref_path(ref: str) -> str | None:
    found = REF_RE.fullmatch(ref)
    return os.path.join(_dir(), found[1], found[2]) if found else None


def calls(result: str) -> list[dict] | None:
    """What a result's undo copy recorded, as one file tool call per file."""
    found = RESULT_RE.search(result)
    if not found:
        return None
    try:
        with open(os.path.join(_dir(), found[1], "manifest.json"), encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, ValueError) as e:
        print(f"[undo] couldn't read what {found[1]} changed: {e}")
        return None
    kept = " The previous version was kept in Shadow's backups as undo~" + found[1] + "~{}."
    return ([{"name": "write_file", "args": {"path": p}, "result": f"Wrote it to {p}."} for p in manifest["new"]]
            + [{"name": "edit_file", "args": {"path": p}, "result": f"Edited {p}." + kept.format(n)}
               for p, n in manifest["changed"].items()]
            + [{"name": "delete_file", "args": {"path": p}, "result": f"Deleted {p}." + kept.format(n)}
               for p, n in manifest["deleted"].items()])


def trash(full: str) -> None:
    """Moves a file or folder to the system's Trash. Raises OSError when it can't."""
    system = platform.system()
    if system == "Darwin":
        from Foundation import NSURL, NSFileManager
        done, _, error = NSFileManager.defaultManager().trashItemAtURL_resultingItemURL_error_(
            NSURL.fileURLWithPath_(full), None, None)
        if not done:
            raise OSError(str(error.localizedDescription() if error else "the Trash refused it"))
        return
    if system == "Windows":
        kind = "Directory" if os.path.isdir(full) else "File"
        command = ["powershell", "-NoProfile", "-Command", "Add-Type -AssemblyName Microsoft.VisualBasic; "
                   f"[Microsoft.VisualBasic.FileIO.FileSystem]::Delete{kind}($env:SHADOW_TRASH, "
                   "'OnlyErrorDialogs', 'SendToRecycleBin')"]
    else:
        command = ["gio", "trash", "--", full]
    try:
        run = subprocess.run(command, capture_output=True, text=True, timeout=60, env={**os.environ, "SHADOW_TRASH": full})
    except subprocess.SubprocessError as e:
        raise OSError(f"the Trash didn't answer: {e}") from e
    if run.returncode or os.path.lexists(full):
        raise OSError(run.stderr.strip()[:200] or "the Trash refused it")
