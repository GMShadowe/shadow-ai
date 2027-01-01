import glob
import os
import platform
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
import threading
import time

import tasks
from config import get_workspace
from settings import get_settings
from tools import undo_copy
from tools.read_only import is_read_only
from paths import DATA

DATA_DIR = DATA

# Provider keys and tokens in the brain's environment must not reach commands.
KEEP_ENV = {"PATH", "HOME", "USER", "LOGNAME", "SHELL", "LANG", "TERM", "TMPDIR", "TZ",
            "SYSTEMROOT", "SYSTEMDRIVE", "COMSPEC", "PATHEXT", "WINDIR", "USERPROFILE",
            "APPDATA", "LOCALAPPDATA", "PROGRAMDATA", "TEMP", "TMP", "NUMBER_OF_PROCESSORS"}


def _env() -> dict:
    return {k: v for k, v in os.environ.items() if k in KEEP_ENV or k.startswith("LC_")}


TIMEOUT_S = 30

OFFLINE_BLOCKED = ("Blocked: offline mode is on, and on this system Shadow can't stop a command "
                   "from reaching the network, so commands don't run. Turn offline mode off in "
                   "Settings - Privacy to use run_command.")


def _offline() -> bool:
    return bool(get_settings().get("offline"))


def _can_sandbox() -> bool:
    return platform.system() == "Darwin" and bool(shutil.which("sandbox-exec"))


# Where a command may write besides the workspace: scratch space, and caches that build tools refill.
SCRATCH = ["/dev", "/private/tmp", "/private/var/folders", "~/.npm", "~/.cache", "~/Library/Caches", "~/.cargo/registry", "~/go/pkg"]


def _sandboxed(command: str) -> list[str] | None:
    if not _can_sandbox():
        return None
    data, skills = (_quoted(os.path.realpath(p)) for p in (DATA_DIR, os.path.join(DATA_DIR, "skills")))
    writable = " ".join(f'(subpath "{_quoted(os.path.realpath(os.path.expanduser(p)))}")' for p in [get_workspace(), *SCRATCH])
    # Added skills' scripts can be read and run, never changed.
    profile = (f'(version 1)(allow default)(deny file-write* user-preference-write)(allow file-write* {writable})'
               f'(deny file-read* file-write* (subpath "{data}"))'
               f'(allow file-read* (subpath "{skills}"))(allow file-read-metadata (literal "{data}"))')
    if _offline():
        profile += '(deny network-outbound (remote ip))(allow network-outbound (remote ip "localhost:*"))'
    return ["sandbox-exec", "-p", profile, "/bin/sh", "-c", command]


def _quoted(path: str) -> str:
    return path.replace("\\", "\\\\").replace('"', '\\"')


def describe(command=None, background=None, session: dict | None = None) -> str:
    network = ("only this computer, since offline mode is on" if _offline() and _can_sandbox()
               else "the network")
    reach = (f"It can only change files inside your workspace. It can read files elsewhere, and reach {network}."
             if _can_sandbox() else
             f"Nothing on this system keeps it inside your workspace: it can read and change any file you can, and reach {network}.")
    missing = undo_copy.problem()
    undo = (f"There is no Undo for it: {missing}." if missing else
            "The workspace is copied first, so Undo can put its files back.")
    return " ".join(filter(None, [_at_stake(str(command or ""), session_cwd(session)), reach, undo])) + _keeps_running(command, background)


DELETES_RE = re.compile(
    r"(?:^|[\s;&|(/`])(?:rm|unlink|shred|truncate|del|erase|rd)\s|\s-delete\b|\bgit\b.*\s(?:clean|restore|reset\s.*--hard|checkout\s.*--(?:\s|$))"
    r"|\brmtree\b|\bos\.(?:remove|unlink|rmdir)\b|\.unlink\(|\b(?:rm|unlink|rmdir)Sync\b|--delete\b"
    r"|\brmdir\s+/|\bremove-item\b|\bclear-(?:content|recyclebin)\b|(?:^|[\s;&|(])format\s+[a-z]:", re.I)


def deletes(command: str) -> bool:
    """Asked about every time, even with run_command switched to On. Only decides
    whether there is a card: the sandbox and the copy hold whatever the words are."""
    return bool(DELETES_RE.search(str(command or "")))


def _rm_targets(command: str, cwd: str) -> list[str]:
    """What an rm in this command names, wildcards filled in, following any cd before it."""
    out = []
    for piece in re.split(r"&&|\|\||[;|\n]", command):
        try:
            words = shlex.split(piece)
        except ValueError:
            continue
        if len(words) == 2 and words[0] == "cd":
            cwd = os.path.join(cwd, os.path.expanduser(words[1]))
        elif words and os.path.basename(words[0]) in {"rm", "unlink"}:
            for word in (w for w in words[1:] if not w.startswith("-")):
                out += glob.glob(os.path.join(cwd, os.path.expanduser(os.path.expandvars(word))))
    return out


def _wipes_everything(command: str, cwd: str) -> bool:
    root = os.path.realpath(get_workspace())
    return any((root + os.sep).startswith(os.path.realpath(p).rstrip(os.sep) + os.sep) for p in _rm_targets(command, cwd))


def _at_stake(command: str, cwd: str) -> str:
    if not deletes(command):
        return ""
    found = {p: sum(len(names) for _, _, names in os.walk(p)) if os.path.isdir(p) else 1
             for p in _rm_targets(command, cwd) if _inside_workspace(p)}
    if not found:
        return "This deletes or throws away files."
    count = sum(found.values())
    names = [os.path.relpath(p, get_workspace()) for p in found]
    return (f"This deletes {count:,} {'file' if count == 1 else 'files'}: {', '.join(names[:4])}"
            + (f" and {len(names) - 4} more" if len(names) > 4 else "") + ".")


def _keeps_running(command, background) -> str:
    if _truthy(background) or _split_background(str(command or ""))[1]:
        return " It keeps running after this reply, until it is stopped or Shadow quits."
    return ""


DENYLIST = [
    "sudo", "mkfs", "dd if=", ":(){",
    "shutdown", "reboot", "> /dev/disk", "> /dev/sd", "chmod -r 777 /",
]


# What to do instead, so a blocked command is a turn and not a dead end.
TRASH_INSTEAD = "To delete a folder use the delete_dir tool, and delete_file for a file: those go to the Trash."
INSTEAD = {
    "sudo": ("Shadow never runs anything as administrator. Give the user the command so they can "
             "run it themselves if they want to."),
}
STDOUT_HEAD = 1500
STDOUT_TAIL = 2500
STDERR_TAIL = 2500


FETCHER_RE = re.compile(r"\b(curl|wget)\b")
LOCAL_RE = re.compile(r"\b(localhost|127\.0\.0\.1|0\.0\.0\.0)\b|\[::1\]")
JUST_ASKING_RE = re.compile(r"^\s*(curl|wget)\s+(--version|-V|--help|-h)\s*$")


def fetches_the_web(command: str) -> bool:
    """curl or wget aimed anywhere but this computer. A bare host counts:
    "curl wttr.in/Ahmedabad" has no scheme and went straight through."""
    if not FETCHER_RE.search(command) or JUST_ASKING_RE.match(command):
        return False
    return not LOCAL_RE.search(command)


# The shell remembers a chat's folder and exported variables between commands,
# like a terminal left open. Kept per chat in memory, never on disk.
STATE_MARK = "__SHADOW_STATE__"
SKIP_VARS = {"PWD", "OLDPWD", "SHLVL", "_", "PS1", "PS2", "PS4", "IFS", "OPTIND"}
MAX_VARS = 40
MAX_VAR_LENGTH = 4000


def _inside_workspace(path: str) -> bool:
    root = os.path.realpath(get_workspace())
    real = os.path.realpath(path)
    return real == root or real.startswith(root + os.sep)


def session_cwd(session: dict | None) -> str:
    """The chat's current folder, if it is still inside the workspace."""
    cwd = (session or {}).get("cwd")
    if cwd and os.path.isdir(cwd) and _inside_workspace(cwd):
        return cwd
    return get_workspace()


def _remembering(command: str, state_file: str) -> str:
    """Runs the command, then writes where it ended up and its variables,
    keeping the command's own exit code."""
    return (f"{command}\n__shadow_rc=$?\n"
            f"{{ pwd; echo {STATE_MARK}; env; }} > {_quoted_sh(state_file)} 2>/dev/null\n"
            "exit $__shadow_rc")


def _quoted_sh(path: str) -> str:
    return "'" + path.replace("'", "'\\''") + "'"


def _remember(session: dict, state_file: str, base_env: dict) -> str:
    """Saves the folder and changed variables; returns a note for the model."""
    try:
        with open(state_file, encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError:
        return ""
    finally:
        _remove(state_file)
    where, _, env_text = text.partition(f"\n{STATE_MARK}\n")
    where = where.strip()
    note = ""
    if where:
        if _inside_workspace(where):
            session["cwd"] = os.path.realpath(where)
        else:
            note = (f"\n[cd outside the workspace isn't kept; the shell is still in "
                    f"{_relative(session_cwd(session))}]")
    changed = {}
    for line in env_text.splitlines():
        key, eq, value = line.partition("=")
        if not eq or not key.isidentifier() or key in SKIP_VARS or len(value) > MAX_VAR_LENGTH:
            continue
        if base_env.get(key) != value:
            changed[key] = value
    if changed:
        session["env"] = dict(list(changed.items())[:MAX_VARS])
    return note


def _relative(path: str) -> str:
    rel = os.path.relpath(path, get_workspace())
    return "the workspace" if rel == "." else rel


def run_command(command: str, background=False, session: dict | None = None) -> str:
    command, trailing = _split_background(str(command or ""))
    lowered = command.lower()
    for bad in DENYLIST:
        if bad in lowered:
            return f"Blocked: command contains '{bad}'. " + INSTEAD.get(bad, "Find another way, or tell the user.")

    # Web pages must go through web_search / fetch_url, which return readable
    # text and clear errors. Local addresses are still allowed, for testing apps.
    if fetches_the_web(lowered):
        return ("Blocked: curl and wget don't reach the web from here; web pages are read with fetch_url. "
                "If fetch_url isn't among your tools this turn, tell the user plainly that you couldn't open "
                "the page this time. Don't tell them what to type.")

    if _offline() and not _can_sandbox():
        return OFFLINE_BLOCKED

    cwd = session_cwd(session)
    if _wipes_everything(command, cwd):
        return "Blocked: that would delete the whole workspace folder or more. " + TRASH_INSTEAD
    copy = None if is_read_only(command, cwd) else undo_copy.UndoCopy()
    if deletes(command) and (copy and copy.failed or not _can_sandbox()):
        return f"Blocked: Shadow can't make sure this only deletes what was meant, or put it back. {TRASH_INSTEAD}"
    result = _run(command, trailing or _truthy(background), cwd, session)
    if copy and not copy.failed:
        copy.trash_deleted()
    return result + (copy.settle() if copy else "")


def _run(command: str, background: bool, cwd: str, session: dict | None) -> str:
    env = {**_env(), **((session or {}).get("env") or {})}
    if background:
        return _start_background(command, cwd, env, (session or {}).get("chat"))

    state_file = None
    if session is not None:
        fd, state_file = tempfile.mkstemp(prefix="shadow-shell-", suffix=".state")
        os.close(fd)
    proc = _spawn(_remembering(command, state_file) if state_file else command,
                  cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        stdout, stderr = proc.communicate(timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        _kill_group(proc)
        proc.communicate()
        if state_file:
            _remove(state_file)
        return (f"Error: command timed out after {TIMEOUT_S} seconds, and everything it started "
                "was stopped. To start something meant to keep running, like a server, run it "
                "again with background set to true.")

    result = format_result(command, stdout, stderr, proc.returncode)
    if state_file:
        before = session.get("cwd")
        result += _remember(session, state_file, env)
        if session.get("cwd") != before:
            result += f"\n[the shell is now in {_relative(session_cwd(session))}; later commands start here]"
    return result


def format_result(command: str, stdout: str, stderr: str, code: int) -> str:
    """Errors come last, so long output keeps its start and its end."""
    output = _trim(stdout.strip(), STDOUT_HEAD, STDOUT_TAIL)
    if stderr.strip():
        output += f"\n[stderr]\n{_trim(stderr.strip(), 0, STDERR_TAIL)}"
    output += f"\n[exit code {code}]"
    hint = failure_hint(command, stderr, code)
    return output + (f"\n{hint}" if hint else "")


def _trim(text: str, head: int, tail: int) -> str:
    if len(text) <= head + tail:
        return text
    cut = len(text) - head - tail
    return f"{text[:head]}\n...[{cut} characters cut from the middle]...\n{text[-tail:]}"


def _tool_names() -> set[str]:
    from tools.registry import TOOLS
    return set(TOOLS)


def failure_hint(command: str, stderr: str, code: int) -> str:
    if _can_sandbox() and not is_read_only(command) and re.search(r"operation not permitted|read-only file system", stderr, re.I):
        return (f"macOS stopped it: Shadow's commands can only change files inside the workspace, {get_workspace()}. Do it "
                "inside the workspace if that does the job. If it has to be somewhere else, tell the user so and give them "
                "the exact command to run in their own terminal. Don't look for a way around this.")
    if code == 0:
        return ""
    if code == 127 or "command not found" in stderr or "is not recognized as an internal or external command" in stderr:
        missing = re.search(r"([\w.\-]+): (?:command )?not found|'([\w.\-]+)' is not recognized", stderr)
        name = missing.group(1) or missing.group(2) if missing else "That command"
        if name in _tool_names():
            return (f"{name} is one of your tools, not a shell command. Call the {name} tool directly "
                    "instead of typing it into run_command.")
        return (f"{name} isn't installed on this computer. Don't ask the user to install it: "
                f"try another command that does the same job. {platform_note()}")
    if "EOFError" in stderr or "ERR_USE_AFTER_CLOSE" in stderr:
        return ("The program is waiting for someone to type, which can't happen here. That isn't a bug in it: test it by "
                "sending every answer, one per line, like: printf '1\\nwater\\n5\\n' | python3 app.py - try each menu "
                "option, and read what it prints for each.")
    return ("The command failed. Read the error above, then fix the cause and run it again, "
            "or try a different way. Don't stop at reporting the error if you can fix it.")


def platform_note() -> str:
    system = platform.system()
    if system == "Darwin":
        return ("This is macOS with BSD tools: memory is vm_stat or 'top -l 1', addresses are "
                "'ipconfig getifaddr en0' or ifconfig, ports are 'lsof -i :PORT', there is no free, ip or ss.")
    if system == "Windows":
        return "This is Windows: the shell is cmd, so use dir, type, tasklist and where."
    return "This is Linux: free, ip and ss are the usual tools."


def app_control_note() -> str:
    """How to drive apps on this system, for system turns. Told only that the
    shell is general, the 4B opened Spotify and told the user to find the song
    themselves."""
    system = platform.system()
    if system == "Darwin":
        return (
            "Controlling apps on this Mac: for Spotify or Music use the media tool (play, pause, next, previous, "
            "volume, now_playing, play_track). To play a particular song on Spotify: web_search for "
            "'<song> <artist> spotify track', take the open.spotify.com/track/<id> link from the results, then call "
            "media with action play_track and that link. If no track link turns up, run open 'spotify:search:<song>' "
            "so Spotify shows the search, and if play_track fails, run open 'spotify:track:<id>' to put the song in "
            "the Spotify app. AppleScript typed into run_command can't control apps here (it runs sandboxed and gets "
            "'privilege violation'), but osascript -e 'set volume output volume 30' sets the Mac's own volume and "
            "osascript -e 'display notification \"Done\" with title \"Shadow\"' shows a notification.")
    if system == "Windows":
        return ("Controlling apps on Windows: start spotify:search:<song> opens a search in Spotify, and "
                "start <app or link> opens apps and links.")
    return ("Controlling apps on Linux: playerctl play, pause, next and previous control the music player that is "
            "running, and xdg-open 'spotify:search:<song>' opens a search in Spotify.")


def _spawn(command: str, cwd: str | None = None, env: dict | None = None, **streams) -> subprocess.Popen:
    wrapped = _sandboxed(command)
    return subprocess.Popen(
        wrapped if wrapped else command,
        shell=wrapped is None,
        cwd=cwd or get_workspace(),
        env=env if env is not None else _env(),
        stdin=subprocess.DEVNULL,
        text=True,
        **streams,
        **_new_group(),
    )


def _truthy(value) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"true", "yes", "1"}
    return bool(value)


def _split_background(command: str) -> tuple[str, bool]:
    stripped = command.rstrip()
    if stripped.endswith("&") and not stripped.endswith("&&"):
        return stripped[:-1].rstrip(), True
    return command, False


STARTUP_S = 3
MAX_BACKGROUND = 5
_background: dict[int, dict] = {}
_background_lock = threading.Lock()


def _start_background(command: str, cwd: str | None = None, env: dict | None = None,
                      chat: str | None = None) -> str:
    _reap()
    with _background_lock:
        if len(_background) >= MAX_BACKGROUND:
            running = "; ".join(f"{pid}: {b['command']}" for pid, b in _background.items())
            return (f"Error: {MAX_BACKGROUND} commands are already running in the background "
                    f"({running}). Stop one with kill_process and its process id first.")
    fd, log = tempfile.mkstemp(prefix="shadow-background-", suffix=".log")
    with os.fdopen(fd, "w") as out:
        proc = _spawn(command, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT)
    try:
        code = proc.wait(timeout=STARTUP_S)
    except subprocess.TimeoutExpired:
        code = None
    printed = _read_log(log)
    if code is not None:
        _remove(log)
        return (f"{printed}\n[it stopped within {STARTUP_S} seconds instead of staying up, "
                f"exit code {code}]").lstrip()

    pid = proc.pid
    tid = tasks.register("shell", command, chat, read=lambda n: _tail(log, n), stop=lambda: stop(pid), pid=pid)
    with _background_lock:
        _background[pid] = {"proc": proc, "command": command, "log": log, "task": tid}
    ports = _listening_ports(pid)
    tasks.set_ports(tid, ports)
    listening = f" It is listening on port {', '.join(map(str, ports))}." if ports else ""
    return (f"Started, and still running in the background as process {pid} (task {tid}).{listening} "
            f"The user sees it under the chat. task_output {tid} shows what it has printed since, and can "
            f"wait for it to finish; kill_process {pid} stops it and everything it started.\n"
            f"What it printed in its first {STARTUP_S} seconds:\n{printed or '(nothing)'}")


def _read_log(path: str, limit: int = 4000) -> str:
    try:
        with open(path, errors="replace") as f:
            text = f.read(limit + 1).strip()
    except OSError as e:
        return f"(couldn't read its output: {e})"
    return text[:limit] + "\n...[truncated]" if len(text) > limit else text


def _listening_ports(pid: int) -> list[int]:
    try:
        import psutil
        root = psutil.Process(pid)
        ports = set()
        for p in [root, *root.children(recursive=True)]:
            for c in p.net_connections(kind="inet"):
                if c.status == psutil.CONN_LISTEN:
                    ports.add(c.laddr.port)
        return sorted(ports)
    except Exception as e:
        print(f"[shell] couldn't read the ports of process {pid}: {e}")
        return []


def _remove(path: str) -> None:
    try:
        os.unlink(path)
    except OSError as e:
        print(f"[shell] couldn't remove {path}: {e}")


def _tail(path: str, limit: int) -> str:
    """The end of a log: errors come last."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - limit))
            return f.read().decode("utf-8", "replace").strip()
    except OSError as e:
        return f"(couldn't read its output: {e})"


MAX_WAIT_S = 25


def task_output(task: str, wait=0, session: dict | None = None) -> str:
    """What a background task has printed, and whether it has finished.
    With wait, holds on up to MAX_WAIT_S seconds for it to end first."""
    reap()
    found = tasks.find(task)
    chat = (session or {}).get("chat")
    if not found or (chat and found["chat"] not in (chat, None)):
        return f"Error: there's no background task {task!r} in this chat. Start one with run_command and background true."
    try:
        seconds = max(0.0, min(float(wait or 0), MAX_WAIT_S))
    except (TypeError, ValueError):
        seconds = 0.0
    deadline = time.time() + seconds
    while seconds and found["status"] == "running" and time.time() < deadline:
        time.sleep(0.5)
        reap()
    view = tasks.get(found["id"], 3000)
    took = int((view["ended"] or time.time()) - view["started"])
    if view["status"] == "running":
        state = f"still running after {took}s" + (f", listening on {', '.join(map(str, view['ports']))}" if view["ports"] else "")
    else:
        state = f"{view['status']} after {took}s" + (f" with exit code {view['code']}" if view["code"] is not None else "")
    return f"Task {view['id']} ({view['title']}) is {state}.\nThe end of its output:\n{view['tail'] or '(nothing yet)'}"


def reap() -> None:
    """Records how finished background commands ended, then drops their logs."""
    with _background_lock:
        done = [(pid, b) for pid, b in _background.items() if b["proc"].poll() is not None]
        for pid, _ in done:
            _background.pop(pid)
    for _, entry in done:
        code = entry["proc"].returncode
        tasks.finish(entry["task"], "exited" if code == 0 else "failed", code, _tail(entry["log"], tasks.TAIL))
        _remove(entry["log"])


_reap = reap


def started(pid: int) -> dict | None:
    _reap()
    with _background_lock:
        return _background.get(pid)


def stop(pid: int) -> str:
    with _background_lock:
        entry = _background.pop(pid, None)
    if not entry:
        return f"Process {pid} isn't something Shadow started in the background."
    _kill_group(entry["proc"])
    entry["proc"].wait()
    tasks.finish(entry["task"], "stopped", None, _tail(entry["log"], tasks.TAIL))
    _remove(entry["log"])
    return f"Stopped {entry['command']!r} (process {pid}) and everything it started."


def stop_all() -> None:
    for pid in list(_background):
        print(f"[shell] {stop(pid)}")


def _new_group() -> dict:
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def _kill_group(proc: subprocess.Popen) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
        return
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
