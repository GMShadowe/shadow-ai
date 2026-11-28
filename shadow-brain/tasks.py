"""Background tasks: things Shadow started that outlive a reply, listed per
chat so the UI can show them under the conversation, like a terminal's jobs.

A task is anything with a way to read its output and a way to stop it: a
shell command started with background=true, or (later) a newspaper being
made. Finished tasks stay listed with how they ended until dismissed, so a
build that failed while nobody was looking still says so.
"""

import itertools
import threading
import time
from typing import Callable

MAX_FINISHED = 20
TAIL = 4000

_tasks: dict[str, dict] = {}
_lock = threading.Lock()
_ids = itertools.count(1)


def register(kind: str, title: str, chat: str | None, read: Callable[[int], str],
             stop: Callable[[], str], pid: int | None = None) -> str:
    tid = f"t{next(_ids)}"
    with _lock:
        _tasks[tid] = {"id": tid, "kind": kind, "title": title, "chat": chat, "pid": pid,
                       "started": time.time(), "ended": None, "status": "running", "code": None,
                       "ports": [], "tail": "", "_read": read, "_stop": stop}
    return tid


def finish(tid: str, status: str, code: int | None = None, tail: str | None = None) -> None:
    """Marks a task as ended (exited, failed or stopped), keeping the end of
    its output, and forgets the oldest finished ones past MAX_FINISHED."""
    with _lock:
        task = _tasks.get(tid)
        if not task or task["status"] != "running":
            return
        task.update(status=status, code=code, ended=time.time())
        if tail is not None:
            task["tail"] = tail[-TAIL:]
        finished = sorted((t for t in _tasks.values() if t["status"] != "running"), key=lambda t: t["ended"])
        for old in finished[:-MAX_FINISHED]:
            _tasks.pop(old["id"], None)


def set_ports(tid: str, ports: list[int]) -> None:
    with _lock:
        if tid in _tasks:
            _tasks[tid]["ports"] = list(ports)


def _public(task: dict, tail: int) -> dict:
    out = {k: v for k, v in task.items() if not k.startswith("_")}
    if task["status"] == "running":
        try:
            out["tail"] = task["_read"](tail)
        except Exception as e:
            print(f"[tasks] couldn't read {task['id']}: {e}")
            out["tail"] = f"(couldn't read its output: {e})"
    else:
        out["tail"] = task["tail"][-tail:]
    return out


def for_chat(chat: str, tail: int = 600) -> list[dict]:
    with _lock:
        mine = [t for t in _tasks.values() if t["chat"] == chat]
    return [_public(t, tail) for t in sorted(mine, key=lambda t: t["started"])]


def get(tid: str, tail: int = TAIL) -> dict | None:
    with _lock:
        task = _tasks.get(tid)
    return _public(task, tail) if task else None


def find(ref: str | int) -> dict | None:
    """A task by its id ("t3") or the process id the model was told."""
    text = str(ref).strip().lower().removeprefix("process ").strip()
    with _lock:
        if text in _tasks:
            return _tasks[text]
        if text.isdigit():
            return next((t for t in _tasks.values() if t["pid"] == int(text)), None)
    return None


def stop(tid: str) -> str:
    with _lock:
        task = _tasks.get(tid)
    if not task:
        return f"There's no task {tid}."
    if task["status"] != "running":
        return f"{task['title']} has already ended."
    return task["_stop"]()


def dismiss(tid: str) -> bool:
    with _lock:
        task = _tasks.get(tid)
        if not task or task["status"] == "running":
            return False
        _tasks.pop(tid)
        return True
