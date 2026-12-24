"""A message about the screen brings the window in front of Shadow's, as the
message's image with the Mac's reading of its text, and only to a local model."""
import json
import sys

import pytest
from fastapi import HTTPException

from tests.helpers import quiet_turn, system_text
from tools import screen

SHOT = {"image": "/9j/4AAQSkZJRgABAQ==", "window": "Terminal - zsh", "text": ["ModuleNotFoundError: No module named 'av'"]}


def window(name, owner="Opera GX", layer=0, w=1200, h=800, number=1):
    return {"kCGWindowName": name, "kCGWindowOwnerName": owner, "kCGWindowLayer": layer,
            "kCGWindowBounds": {"Width": w, "Height": h}, "kCGWindowNumber": number}


@pytest.mark.parametrize("text", ["what's on my screen?", "read the error on the screen",
                                  "look at my screen and tell me what to click", "what am I looking at"])
def test_it_asks(text, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    assert screen.asks_about_screen(text)


@pytest.mark.parametrize("text", ["my screen brightness is too low", "how do I take a screenshot",
                                  "summarize the screen recording", "help me with a screen reader"])
def test_it_doesnt(text, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    assert not screen.asks_about_screen(text)


def test_shadows_own_window_and_the_menu_bar_are_skipped():
    windows = [window(None, layer=25, h=33), window("Shadow"), window("Shadow - Opera GX"),
               window("Inbox", owner="Mail", number=7)]
    assert screen.front_window(windows)["kCGWindowNumber"] == 7
    assert screen.front_window([window("Shadow")]) is None


def test_the_window_rides_on_the_message(client, monkeypatch):
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setattr(screen, "capture", lambda: dict(SHOT))
    fake, _ = quiet_turn(monkeypatch, "Install PyAV with pip install av.")
    r = client.post("/chat/stream", json={"conversation_id": "c1", "message": "what's this error on my screen?"})
    assert r.status_code == 200, r.text

    question = fake.seen[0][-1]
    assert question["images"] == [SHOT["image"]]
    assert "Terminal - zsh" in question["content"] and "No module named 'av'" in question["content"]
    assert "the user's screen" in system_text(fake.seen[0])
    saved = client.get("/conversations/c1").json()["messages"][0]
    assert saved["content"] == "what's this error on my screen?" and len(saved["images"]) == 1


def test_a_model_that_sends_the_chat_out_never_sees_it(monkeypatch):
    import server
    monkeypatch.setattr(server, "load_tier_config", lambda m: {"kind": "byok", "label": "GPT", "host": "api.openai.com"})
    monkeypatch.setattr(screen, "capture", lambda: pytest.fail("captured for a BYOK model"))
    with pytest.raises(HTTPException) as e:
        server._look_at_screen("byok:gpt")
    assert "api.openai.com" in e.value.detail
