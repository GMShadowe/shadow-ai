"""Music control on a Mac: Spotify and Music through AppleScript.

run_command can't do this. It runs under sandbox-exec, and macOS refuses
Apple Events from a sandboxed process ("A privilege violation occurred",
-10004) even when the user allowed Shadow in Settings. Running osascript
outside the sandbox would hand the model "do shell script", which reaches
Shadow's data folder. So this tool runs outside it, but writes the script
itself from a fixed set of actions: the model picks an action and, for a
track, gives a Spotify id or a song name that is quoted, never a script.
"""

import platform
import re
import subprocess

APPS = {"spotify": "Spotify", "music": "Music", "apple music": "Music"}
ACTIONS = {"play", "pause", "toggle", "next", "previous", "play_track", "volume", "now_playing"}
SPOTIFY_ID = re.compile(r"(?:spotify:track:|open\.spotify\.com/(?:intl-[a-z-]+/)?track/)([A-Za-z0-9]{22})")
TIMEOUT_S = 10
NOT_ALLOWED = ("macOS hasn't let Shadow control {app} yet. Tell the user to allow it in the prompt macOS shows, "
               "or in System Settings - Privacy & Security - Automation, then try again.")


def _quoted(text: str) -> str:
    """An AppleScript string. Line breaks are dropped and quotes escaped, so
    the text can't end the string and become script."""
    text = re.sub(r"[\r\n]+", " ", str(text)).strip()[:200]
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _script(app: str, action: str, track: str, level) -> str | None:
    tell = f'tell application "{app}" to '
    if action in ("play", "pause", "next", "previous"):
        return tell + {"next": "next track", "previous": "previous track"}.get(action, action)
    if action == "toggle":
        return tell + "playpause"
    if action == "now_playing":
        return "\n".join([f'tell application "{app}"', "if player state is playing then",
                          'return (name of current track) & " by " & (artist of current track)',
                          "else", 'return "nothing playing"', "end if", "end tell"])
    if action == "volume":
        return tell + f"set sound volume to {level}"
    if action == "play_track":
        if app == "Spotify":
            found = SPOTIFY_ID.search(track or "")
            return tell + f'play track "spotify:track:{found.group(1)}"' if found else None
        return tell + f"play track {_quoted(track)}"
    return None


def media(action: str, app: str = "spotify", track: str = "", level=None) -> str:
    if platform.system() != "Darwin":
        return ("Error: the media tool works on macOS. On Linux use run_command with playerctl; on Windows, "
                "start spotify:search:<song>.")
    name = APPS.get(str(app or "spotify").strip().lower())
    if not name:
        return "Error: app must be spotify or music."
    action = str(action or "").strip().lower()
    if action not in ACTIONS:
        return f"Error: action must be one of {', '.join(sorted(ACTIONS))}."
    if action == "volume":
        try:
            level = max(0, min(100, int(level)))
        except (TypeError, ValueError):
            return "Error: give level as a number from 0 to 100."
    script = _script(name, action, track, level)
    if script is None:
        return ("Error: play_track on Spotify needs the track's link or id, like "
                "https://open.spotify.com/track/6oJFUjqz8yKCBDunPRMQBX. Find it with web_search "
                "('<song> <artist> spotify track').")
    try:
        args = ["osascript"]
        for line in script.split("\n"):
            args += ["-e", line]
        done = subprocess.run(args, capture_output=True, text=True, timeout=TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return f"Error: {name} didn't answer within {TIMEOUT_S} seconds."
    except OSError as e:
        return f"Error: couldn't run osascript: {e}"
    if done.returncode != 0:
        said = (done.stderr or done.stdout).strip()
        if "-1743" in said or "Not authorized" in said:
            return "Error: " + NOT_ALLOWED.format(app=name)
        return f"Error: {name} answered: {said or 'no reason given'}"
    answer = done.stdout.strip()
    if action == "now_playing":
        return f"{name}: {answer}"
    if action == "play_track":
        return f"{name} is playing the track." + (f" ({answer})" if answer else "")
    if action == "volume":
        return f"{name} volume set to {level}."
    return f"{name}: {action} done."
