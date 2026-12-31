"""Keeps a model from freezing the computer it runs on.

A model bigger than memory doesn't fail, it swaps: the machine stops answering
for many minutes and gets as hot as it can. So a model is measured before it
loads, and while one works the machine is watched, and the model is stopped and
unloaded if memory or heat turns critical.

None of this applies when Ollama runs on another computer (OLLAMA_HOST)."""

import ctypes
import os
import platform
import threading
import time
import weakref
from contextlib import contextmanager
from urllib.parse import urlparse

# What a model may take of the machine's memory; the rest is the system's and
# the user's own apps.
SHARE = 0.6
# How much of the machine other apps can be squeezed out of without a freeze.
SQUEEZE = 0.25
# Weights as they sit in memory, plus a 16K chat: measured against KV sizes of
# the 3B to 8B models in Ollama, on the high side.
GROWTH, CHAT_GB = 1.2, 1.5
CHECK_SECONDS = 1.0
CRITICAL_CHECKS = 5
# Where the system has no pressure level of its own to ask.
LOW_MEMORY_SHARE = 0.04
# Ollama keeps finished chats beside the model, up to 8 GB of them. What it may add before the model starts afresh.
SAVED_CHATS_SHARE = 0.12

LOOPBACK = {"", "localhost", "127.0.0.1", "::1", "0.0.0.0", "::"}


class Unsafe(Exception):
    """Already worded for the user."""


def ollama_is_here() -> bool:
    host = os.environ.get("OLLAMA_HOST", "").strip()
    if not host:
        return True
    try:
        return (urlparse(host if "://" in host else f"//{host}").hostname or "") in LOOPBACK
    except ValueError:
        return True


def _machine() -> dict:
    import cool
    return cool._machine()


def _vram_gb(hw: dict) -> float:
    return (hw.get("gpu") or {}).get("vram_gb", 0) * 2 ** 30 / 1e9


def _same(a: str, b: str) -> bool:
    return a == b or f"{a}:latest" == b or a == f"{b}:latest"


# ---- before it loads ---------------------------------------------------------

def too_big(model: str, size_bytes: int | None, hw: dict | None = None) -> str | None:
    """Why this computer can never run this model, or None. A built-in model
    follows its tier's own needs, however it was added."""
    from config import all_tiers
    from hardware import fits, memory_on_the_box
    if not ollama_is_here():
        return None
    hw = hw or _machine()
    if not hw.get("ram_total_gb"):
        return None
    has = f"This computer has {memory_on_the_box(hw['ram_total_gb'])} GB"
    tier = next((t for t in all_tiers(include_custom=False) if _same(t.get("base_model") or "", model)), None)
    if tier:
        return None if fits(hw, tier) else f"Needs {tier['needs']}. {has}"
    if not size_bytes:
        return None
    need = size_bytes / 1e9 * GROWTH + CHAT_GB
    if need <= hw["ram_total_gb"] * SHARE + _vram_gb(hw):
        return None
    return f"Needs about {need:.0f} GB of memory to itself. {has} for everything"


def _size_of(client, model: str) -> int | None:
    return next((int(m.size or 0) for m in client.list().models if _same(m.model, model)), None)


def check_fits(client, model: str) -> None:
    """Refuses a model this computer can't hold. Called before anything loads."""
    if not ollama_is_here():
        return
    if trouble() == "memory":
        raise Unsafe("Your computer is almost out of memory right now, so Shadow didn't start the model: it could have "
                     "frozen the computer. Close some apps or browser tabs, then try again.")
    try:
        size = _size_of(client, model)
    except Exception as e:
        print(f"[safety] couldn't ask Ollama how big {model} is: {type(e).__name__}: {e}")
        size = None
    reason = too_big(model, size)
    if reason:
        raise Unsafe(f"{model} is too big for this computer, so Shadow didn't start it: it could have frozen the "
                     f"computer for a long time. {reason}. Pick a smaller model, or an API model, in Settings - Models & brain.")


def check_room(client, model: str) -> None:
    """Refuses a model that fits this computer but not beside what is open
    now. Called once other models are out of the way."""
    if not ollama_is_here():
        return
    try:
        import psutil
        if any(_same(m.model, model) for m in client.ps().models):
            return
        size = _size_of(client, model)
        memory = psutil.virtual_memory()
    except Exception as e:
        print(f"[safety] couldn't check the free memory for {model}: {type(e).__name__}: {e}")
        return
    if not size:
        return
    need, free = size * 1.1 / 1e9, memory.available / 1e9
    if need > free + memory.total * SQUEEZE / 1e9 + _vram_gb(_machine()):
        raise Unsafe(f"There isn't enough free memory for {model} right now: it needs about {need:.0f} GB and {free:.1f} GB "
                     "is free. Shadow didn't start it, because the computer could have frozen. Close some apps or browser "
                     "tabs and try again, or pick a smaller model.")


_first_seen: dict[int, int] = {}


def _held_by(process) -> int:
    """psutil's own figure leaves out what macOS has compressed, which is where saved chats go when memory is tight."""
    if platform.system() == "Darwin":
        usage = (ctypes.c_uint64 * 64)()
        if ctypes.CDLL(None).proc_pid_rusage(process.pid, 2, ctypes.byref(usage)) == 0:
            return usage[9]  # rusage_info_v2.ri_phys_footprint
    return process.memory_info().rss


def _model_processes() -> dict[int, int]:
    import psutil
    held = {}
    for process in psutil.process_iter(["name"]):
        if (process.info["name"] or "").lower().startswith(("llama-server", "ollama")):
            try:
                held[process.pid] = _held_by(process)
            except psutil.Error:
                continue
    return held


def saved_chats_too_big() -> bool:
    """Judged by growth since a model's process was first seen, so one long chat can't set it off on every message.
    shortcut: chats saved before the brain started aren't counted, set LLAMA_ARG_CACHE_RAM once Shadow starts Ollama itself."""
    global _first_seen
    total = _machine().get("ram_total_gb")
    if not total or not ollama_is_here():
        return False
    try:
        held = _model_processes()
    except Exception as e:
        print(f"[safety] couldn't measure what Ollama holds: {type(e).__name__}: {e}")
        return False
    _first_seen = {pid: min(size, _first_seen.get(pid, size)) for pid, size in held.items()}
    return any(size - _first_seen[pid] > total * 1e9 * SAVED_CHATS_SHARE for pid, size in held.items())


# ---- while it runs -----------------------------------------------------------

def _mac_memory_level() -> int:
    """macOS's own answer: 1 fine, 2 tight, 4 critical. Read straight from the
    system, because starting a program is what stops working first."""
    value, size = ctypes.c_int(0), ctypes.c_size_t(4)
    libc = ctypes.CDLL(None)
    if libc.sysctlbyname(b"kern.memorystatus_vm_pressure_level", ctypes.byref(value), ctypes.byref(size), None, 0):
        return 1
    return value.value


def _heat_level() -> int:
    """macOS's thermal state: 0 fine, 1 fair, 2 serious, 3 critical. 0 where it can't be read."""
    if platform.system() != "Darwin":
        return 0
    try:
        from Foundation import NSProcessInfo
        return int(NSProcessInfo.processInfo().thermalState())
    except Exception as e:
        print(f"[safety] couldn't read how hot this Mac is: {e}")
        return 0


def _memory_critical() -> bool:
    if platform.system() == "Darwin":
        return _mac_memory_level() >= 4
    import psutil
    memory = psutil.virtual_memory()
    return memory.available < memory.total * LOW_MEMORY_SHARE


def trouble() -> str | None:
    if _memory_critical():
        return "memory"
    return "heat" if _heat_level() >= 3 else None


def running_hot() -> bool:
    return ollama_is_here() and _heat_level() >= 2


STOPPED = {
    "memory": ("Shadow stopped the model because your computer was running out of memory and about to freeze. The model "
               "has been unloaded to free it up. Close some apps or browser tabs, or pick a smaller model, then try again."),
    "heat": ("Shadow stopped the model because your computer was getting too hot. The model has been unloaded so it can cool "
             "down. Give it a few minutes on a hard surface, and use a smaller model or a lower effort if it happens again."),
}

_lock = threading.Lock()
_working = 0
_watching = False
_stopped: tuple[float, str] = (0.0, "")
_sockets: weakref.WeakSet = weakref.WeakSet()


def client_hooks() -> dict:
    """For Ollama's client: remembers its connections, so a request that is
    stuck loading a model can be cut off from another thread. Ollama gives up
    on a load or a reply when its connection closes."""
    def trace(name: str, info: dict) -> None:
        if name == "connection.connect_tcp.complete":
            sock = info["return_value"].get_extra_info("socket")
            if sock is not None:
                with _lock:
                    _sockets.add(sock)

    def attach(request) -> None:
        request.extensions = {**request.extensions, "trace": trace}
    return {"request": [attach]}


@contextmanager
def watched():
    """Around every request to a model. Raises Unsafe if the watch stopped it."""
    global _working, _watching
    if not ollama_is_here():
        yield
        return
    began = time.monotonic()
    with _lock:
        _working += 1
        if not _watching:
            _watching = True
            threading.Thread(target=_watch, name="safety", daemon=True).start()
    try:
        yield
    except Exception as e:
        if _stopped[0] >= began:
            raise Unsafe(STOPPED[_stopped[1]]) from e
        raise
    else:
        # A connection cut between two pieces can look like a normal end.
        if _stopped[0] >= began:
            raise Unsafe(STOPPED[_stopped[1]])
    finally:
        with _lock:
            _working -= 1


def _watch() -> None:
    global _watching
    bad = 0
    while True:
        time.sleep(CHECK_SECONDS)
        with _lock:
            if not _working:
                _watching = False
                return
        try:
            wrong = trouble()
            bad = bad + 1 if wrong else 0
            if bad >= CRITICAL_CHECKS:
                bad = 0
                stop(wrong)
        except Exception as e:
            print(f"[safety] the watch had a problem and carries on: {type(e).__name__}: {e}")


def cut() -> None:
    """Ends every model request that is running. Ollama gives up on a load or a reply when its connection closes."""
    import socket
    with _lock:
        sockets = list(_sockets)
        _sockets.clear()
    for sock in sockets:
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass  # already closed


def stop(why: str) -> None:
    """Cuts off every model request, then has Ollama let go of the models."""
    global _stopped

    import providers
    print(f"[safety] critical {why}: stopping the model")
    with _lock:
        _stopped = (time.monotonic(), why)
    cut()
    for name in providers.loaded_chat_models():
        print(f"[safety] unloading {name}")
        providers.ollama_client().generate(model=name, keep_alive=0)
