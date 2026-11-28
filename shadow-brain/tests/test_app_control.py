""""open spotify and play the song oppenheimer" opened Spotify and told the
user to find the song: told only that the shell was general, the 4B didn't
know apps can be driven from it, and had no way to find the track."""
import platform

import orchestrator
from memory.short_term import ShortTermMemory
from orchestrator import handle_turn
from router.classifier import _explicit_routes, display_tools
from tests.helpers import quiet_turn, system_text
from tools.shell import app_control_note


def test_music_requests_reach_the_system_tools_and_a_named_song_gets_search():
    for text in ["open spotify and play the song oppenheimer in my desktop", "play blinding lights on spotify",
                 "pause the music", "skip this song", "turn up the volume to 60"]:
        assert "system" in _explicit_routes(text), text
    assert "web_search" in display_tools("play blinding lights on spotify")
    assert "web_search" in display_tools("open spotify and play the song oppenheimer")
    assert "web_search" not in display_tools("pause the music")
    assert "web_search" not in display_tools("play some music")
    assert _explicit_routes("play chess with me") == []


def test_a_system_turn_says_how_to_drive_apps(monkeypatch):
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": ["system"], "method": "test", "probabilities": None, "ms": 0})
    fake, _ = quiet_turn(monkeypatch, "Playing.")
    handle_turn("play oppenheimer on spotify", ShortTermMemory())
    prompt = system_text(fake.seen[0])
    assert app_control_note() in prompt
    assert "Never hand the user a step that a command could do" in prompt


def test_the_mac_note_names_the_whole_route():
    if platform.system() != "Darwin":
        return
    note = app_control_note()
    for part in ["media tool", "open.spotify.com/track/", "play_track", "spotify:search:", "spotify:track:", "privilege violation"]:
        assert part in note, part
