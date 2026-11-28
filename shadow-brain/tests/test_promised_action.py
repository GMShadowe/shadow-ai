"""Asked a multi-part question, the model replied "I'll search for: 1. ...
2. ... 3. ..." and stopped, waiting for "yes do it". The weather chat had
"Got it, I'll check the current weather in Ahmedabad for you." and nothing."""
import orchestrator
from memory.short_term import ShortTermMemory
from model import PROMISE_NUDGE, promises_action
from orchestrator import handle_turn
from tests.helpers import quiet_turn


def route(monkeypatch, adapters):
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": adapters, "method": "test", "probabilities": None, "ms": 0})


def test_promises_are_recognised():
    assert promises_action("Got it — let's gather everything. I'll search for:\n1. IT colleges")
    assert promises_action("Got it, I'll check the current weather in Ahmedabad for you.")
    assert promises_action("Let me look that up.")
    assert not promises_action("Let me know if you want more detail.")
    assert not promises_action("I'll be happy to help. Which city are you in?")


def test_a_promise_on_a_turn_with_tools_is_asked_again(monkeypatch):
    route(monkeypatch, ["coding"])
    fake, _ = quiet_turn(monkeypatch, "I'll run the script now.", "It printed 42.")
    result = handle_turn("run stats.py", ShortTermMemory())
    assert any(m["content"] == PROMISE_NUDGE for m in fake.seen[1])
    assert any(t["name"] == "honesty_check" for t in result["tools"])
    assert result["reply"] == "It printed 42."


def test_plain_chat_is_left_alone(monkeypatch):
    route(monkeypatch, [])
    fake, _ = quiet_turn(monkeypatch, "I'll look into it if you turn search on.")
    result = handle_turn("fees at ldce?", ShortTermMemory())
    assert len(fake.seen) == 1
    assert result["reply"] == "I'll look into it if you turn search on."
