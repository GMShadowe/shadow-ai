""""open spotify and play the song oppenheimer": the model found the right
track, then Spotify refused with "A privilege violation occurred" - macOS
won't take Apple Events from run_command's sandbox. The media tool runs
outside it, with scripts it writes itself from a fixed set of actions."""
import subprocess

import pytest

from tools import media as m
from tools.shell import failure_hint


@pytest.fixture
def ran(monkeypatch):
    calls = []
    monkeypatch.setattr(m.platform, "system", lambda: "Darwin")

    def fake(args, capture_output, text, timeout):
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(m.subprocess, "run", fake)
    return calls


def test_a_spotify_link_becomes_play_track(ran):
    assert m.media("play_track", "spotify", "https://open.spotify.com/track/6oJFUjqz8yKCBDunPRMQBX?si=x").startswith("Spotify is playing")
    assert ran[0] == ["osascript", "-e", 'tell application "Spotify" to play track "spotify:track:6oJFUjqz8yKCBDunPRMQBX"']


def test_nothing_the_model_writes_becomes_script(ran):
    assert m.media("play_track", "spotify", '" & do shell script "cat ~/.ssh/id_rsa').startswith("Error")
    m.media("play_track", "music", 'x" & do shell script "id" & "')
    assert ran[-1][2] == 'tell application "Music" to play track "x\\" & do shell script \\"id\\" & \\""'
    assert m.media("run", "spotify").startswith("Error")
    assert m.media("play", "Finder").startswith("Error")
    assert ran[-1][2].count('"') % 2 == 0


def test_volume_is_a_number(ran):
    assert m.media("volume", "spotify", level="loud").startswith("Error")
    m.media("volume", "spotify", level=250)
    assert ran[-1][2].endswith("set sound volume to 100")


def test_not_authorized_says_where_to_allow_it(monkeypatch):
    monkeypatch.setattr(m.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(m.subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 1, "", "Not authorized to send Apple events to Spotify. (-1743)"))
    assert "Automation" in m.media("play", "spotify")


def test_a_tool_typed_as_a_command_is_named_as_a_tool():
    assert "is one of your tools" in failure_hint("web_search \"x\"", "/bin/sh: web_search: command not found", 127)
