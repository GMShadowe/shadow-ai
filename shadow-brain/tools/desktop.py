"""Desktop tools: open apps and take a snapshot of the system.
Works on macOS, Windows and Linux."""

import os
import platform
import re
import shutil
import subprocess
import time

from tools import shell


def _check_app_name(name) -> str | None:
    name = str(name or "").strip()
    if not name:
        return "Error: say which app to open, by its name, like 'Safari' or 'Notes'."
    if "/" in name or "\\" in name or name.startswith(("-", ".")):
        return (f"Error: '{name}' isn't an app name. open_app takes the name of an installed app, "
                "not a path or a file. To open a file, ask the user to open it themselves.")
    if any(ord(c) < 32 for c in name):
        return f"Error: '{name}' isn't an app name."
    return None


def _start_menu_dirs() -> list[str]:
    dirs = [os.path.join(os.environ.get(var, ""), "Microsoft", "Windows", "Start Menu", "Programs")
            for var in ("APPDATA", "PROGRAMDATA")]
    return [d for d in dirs if os.path.isdir(d)]


def _windows_shortcut(name: str) -> str | None:
    wanted = name.lower().removesuffix(".lnk")
    for root in _start_menu_dirs():
        for dirpath, _dirs, files in os.walk(root):
            for f in files:
                if f.lower().endswith(".lnk") and f[:-4].lower() == wanted:
                    return os.path.join(dirpath, f)
    return None


def open_app(name: str) -> str:
    error = _check_app_name(name)
    if error:
        return error
    name = str(name).strip()
    system = platform.system()
    try:
        if system == "Darwin":
            result = subprocess.run(["open", "-a", name], capture_output=True, text=True, timeout=10)
            if result.returncode != 0:
                return f"Error: couldn't open '{name}'. {result.stderr.strip()}"
        elif system == "Windows":
            shortcut = _windows_shortcut(name)
            if not shortcut:
                return (f"Error: no installed app called '{name}' was found in the Start menu. "
                        "Use the app's name exactly as the Start menu shows it.")
            os.startfile(shortcut)
        else:
            if not shutil.which(name):
                return f"Error: no app called '{name}' found."
            subprocess.Popen([name], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except Exception as e:
        return f"Error opening '{name}': {e}"
    return f"Opened {name}."


TOP_APPS = 5
# Memory the way the box says it: psutil's 17.2 decimal GB is a 16 GB Mac (hardware.memory_on_the_box).
GB = 2 ** 30
BUSY_PERCENT = 1
SAMPLE_SECONDS = 0.5
# "Google Chrome Helper (Renderer)" is Chrome: helpers count toward their app.
HELPER_RE = re.compile(r"\s+(?:Helper|Web Content|Networking|Graphics and Media)\b.*$")


def _apps(psutil) -> tuple[float, dict[str, list[float]]]:
    """CPU in use, and each app's share of the whole CPU and its memory,
    measured over the same half second."""
    procs = list(psutil.process_iter(["name"]))
    for proc in procs:
        try:
            proc.cpu_percent(None)
        except psutil.Error:
            pass
    psutil.cpu_percent(None)
    time.sleep(SAMPLE_SECONDS)
    cpu = psutil.cpu_percent(None)
    cores = psutil.cpu_count() or 1
    apps: dict[str, list[float]] = {}
    for proc in procs:
        try:
            share, memory = proc.cpu_percent(None) / cores, proc.memory_info().rss
        except psutil.Error:
            continue
        name = HELPER_RE.sub("", proc.info["name"] or "") or "unknown"
        app = apps.setdefault(name, [0.0, 0.0])
        app[0] += share
        app[1] += memory
    return cpu, apps


def _top(apps: dict[str, list[float]], index: int, show, least: float = 0) -> str:
    ranked = sorted(apps.items(), key=lambda item: item[1][index], reverse=True)[:TOP_APPS]
    return ", ".join(f"{name} {show(values[index])}" for name, values in ranked if values[index] >= least)


def _ollama(apps: dict[str, list[float]]) -> list[str]:
    used = [values for name, values in apps.items() if name.lower().startswith("ollama")]
    lines = []
    if used:
        lines.append(f"Ollama, which runs Shadow's models, right now: {sum(v[0] for v in used):.0f}% CPU, "
                     f"{sum(v[1] for v in used) / GB:.1f} GB memory")
    try:
        from providers import ollama_client
        models = ollama_client().ps().models
        lines.append("Models loaded: " + (", ".join(f"{m.model} ({m.size / GB:.1f} GB)" for m in models)
                                          if models else "none"))
    except Exception as e:
        print(f"[system_info] couldn't ask Ollama what is loaded: {e}")
        lines.append("Models loaded: unknown, Ollama didn't answer")
    return lines


def _battery(psutil) -> str | None:
    battery = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    if battery is None:
        return None
    state = "charging" if battery.power_plugged else "on battery"
    left = battery.secsleft
    if not battery.power_plugged and isinstance(left, int) and left > 0:
        state += f", about {left // 3600}h {left % 3600 // 60}m left"
    return f"Battery: {battery.percent:.0f}%, {state}"


def _uptime(psutil) -> str:
    minutes = int(time.time() - psutil.boot_time()) // 60
    days, hours = minutes // 1440, minutes % 1440 // 60
    return f"On for: {f'{days}d ' if days else ''}{hours}h {minutes % 60}m"


def system_info(session=None) -> str:
    """A snapshot of this computer: what it is and what it is doing right now.
    App names only - never window titles, files, tabs or network names - and
    none at all when the conversation goes to a provider."""
    lines = [f"OS: {platform.system()} {platform.release()}", f"Machine: {platform.machine()}",
             f"CPU cores: {os.cpu_count()}"]
    disk = shutil.disk_usage(os.path.expanduser("~"))
    try:
        import psutil
    except ImportError:
        lines.append("RAM and CPU use: unknown (install psutil)")
        lines.append(f"Disk: {disk.free / 1e9:.1f} GB free of {disk.total / 1e9:.1f} GB")
        return "\n".join(lines)

    cpu, apps = _apps(psutil)
    vm = psutil.virtual_memory()
    lines += [f"CPU in use right now: {cpu:.0f}%",
              f"RAM: {(vm.total - vm.available) / GB:.1f} GB in use, {vm.available / GB:.1f} GB free "
              f"of {vm.total / GB:.0f} GB",
              f"Disk: {disk.free / 1e9:.1f} GB free of {disk.total / 1e9:.1f} GB"]
    battery = _battery(psutil)
    if battery:
        lines.append(battery)
    lines.append(_uptime(psutil))
    if isinstance(session, dict) and session.get("sends_out"):
        lines.append("Which apps are using the CPU and memory is left out: the model in use sends the "
                     "conversation off this computer.")
    else:
        busy = _top(apps, 0, lambda v: f"{v:.0f}%", BUSY_PERCENT)
        lines.append("Most CPU (share of the whole CPU): " + (busy or "nothing is busy"))
        lines.append("Most memory: " + _top(apps, 1, lambda v: f"{v / GB:.1f} GB"))
    lines += _ollama(apps)
    return "\n".join(lines)


# Never stopped: Shadow, its parents, the first system processes and Ollama.
PROTECTED_NAMES = {"ollama", "ollama.exe", "ollama app", "ollama app.exe"}


def _protected_pids() -> set[int]:
    return {0, 1, os.getpid(), os.getppid()}


def _same_name(wanted: str, name: str) -> bool:
    a, b = wanted.lower(), (name or "").lower()
    return a == b or a == b.removesuffix(".exe") or a.removesuffix(".exe") == b


def find_targets(target) -> tuple[list[dict], str | None]:
    try:
        import psutil
    except ImportError:
        return [], "Error: killing processes needs the 'psutil' package."

    wanted = str(target if target is not None else "").strip()
    if not wanted:
        return [], "Error: say which process to stop - its exact name or its process id."
    by_pid = wanted.isdigit()
    if not by_pid and len(wanted) < 2:
        return [], (f"Error: '{wanted}' is too short to name a process. "
                    "Use the process's exact name or its process id.")

    protected = _protected_pids()
    found, refused = [], []
    for proc in psutil.process_iter(["pid", "name"]):
        pid, name = proc.info["pid"], proc.info["name"] or ""
        if not (pid == int(wanted) if by_pid else _same_name(wanted, name)):
            continue
        if pid in protected or name.lower() in PROTECTED_NAMES:
            refused.append(f"{name} (pid {pid})")
            continue
        found.append({"pid": pid, "name": name, "proc": proc})

    if not found:
        if refused:
            return [], ("Error: refusing to stop " + ", ".join(refused) +
                        ": that is Shadow itself, the system, or Ollama, which this conversation runs on.")
        return [], (f"No running process is called exactly '{wanted}'. "
                    "Process names must match in full; use system_info or ask the user for the exact name.")
    return found, None


def _background_pid(target) -> int | None:
    wanted = str(target if target is not None else "").strip()
    return int(wanted) if wanted.isdigit() and shell.started(int(wanted)) else None


def describe_kill(target) -> str:
    background = _background_pid(target)
    if background:
        return (f"Will stop {shell.started(background)['command']!r}, which Shadow started in the "
                "background, and everything it started.")
    found, error = find_targets(target)
    if error:
        return error.removeprefix("Error: ")
    names = ", ".join(f"{p['name']} (pid {p['pid']})" for p in found[:20])
    more = f", and {len(found) - 20} more" if len(found) > 20 else ""
    return f"Will stop {len(found)} process(es): {names}{more}"


def kill_process(target: str) -> str:
    import signal
    import psutil

    background = _background_pid(target)
    if background:
        return shell.stop(background)
    found, error = find_targets(target)
    if error:
        return error
    killed, failed = [], []
    for p in found:
        try:
            p["proc"].send_signal(signal.SIGTERM)
            killed.append(f"{p['name']} (pid {p['pid']})")
        except psutil.NoSuchProcess:
            continue
        except psutil.AccessDenied:
            failed.append(f"{p['name']} (pid {p['pid']}): permission denied")
    out = []
    if killed:
        out.append("Stopped: " + ", ".join(killed[:10]) + (f" and {len(killed) - 10} more" if len(killed) > 10 else ""))
    if failed:
        out.append("Couldn't stop: " + ", ".join(failed[:10]))
    return "\n".join(out) or "Those processes had already exited."


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def open_url(url) -> str:
    import webbrowser
    from urllib.parse import urlsplit

    from tools.state import offline

    url = str(url or "").strip()
    try:
        parts = urlsplit(url)
    except ValueError:
        parts = None
    if not parts or parts.scheme not in ("http", "https") or not parts.hostname:
        return "Error: open_url opens http:// and https:// links only, like http://localhost:3000."
    if offline() and parts.hostname.lower() not in LOCAL_HOSTS:
        return (f"Blocked: offline mode is on, and opening that link would make the browser contact "
                f"{parts.hostname}. Links on this computer (localhost) still open.")
    try:
        opened = webbrowser.open(url)
    except Exception as e:
        return f"Error opening {url}: {type(e).__name__}: {e}"
    return f"Opened {url} in the browser." if opened else f"Error: no browser was found to open {url}."
