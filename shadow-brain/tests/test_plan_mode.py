"""Plan mode: the turn before a big job looks around and writes a plan, and
changes nothing; the "go ahead" after it builds with room to finish."""
import orchestrator
from memory.short_term import ShortTermMemory
from orchestrator import PLAN_MODE_NOTE, handle_turn
from tests.helpers import call, quiet_turn, system_text

STEPS = ["write index.html", "write app.py", "run it and check the page"]


def route(monkeypatch, adapters):
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": adapters, "method": "test", "probabilities": None, "ms": 0})


def test_a_plan_turn_only_looks_and_ends_with_the_plan(monkeypatch):
    route(monkeypatch, ["coding"])
    fake, _ = quiet_turn(monkeypatch,
                         [call("list_dir", {"path": "."})],
                         [call("plan", {"steps": STEPS})],
                         "I'll create index.html and app.py, then run it. Shall I go ahead?")
    result = handle_turn("build me a page with a python backend", ShortTermMemory(), plan_first=True)
    assert "write_file" not in fake.tools[0] and "run_command" not in fake.tools[0]
    assert "plan" in fake.tools[0] and "list_dir" in fake.tools[0]
    assert PLAN_MODE_NOTE in system_text(fake.seen[0])
    assert result["reply"].endswith("Shall I go ahead?") and len(fake.seen) == 3
    assert result["plan_mode"] is True
    assert "Your plan:" not in fake.seen[1][-1]["content"]


def test_going_ahead_builds_with_the_coding_tools_and_more_steps(monkeypatch):
    route(monkeypatch, [])
    memory = ShortTermMemory()
    quiet_turn(monkeypatch, [call("plan", {"steps": STEPS})], "Here's the plan. Go ahead?")
    planned = handle_turn("make me a small website", memory, plan_first=True)
    assert planned["route"] == "coding"

    fake, _ = quiet_turn(monkeypatch, "Building it now.")
    result = handle_turn("go ahead with the plan", memory)
    assert "write_file" in fake.tools[0] and result["steps"] >= orchestrator.max_steps("high")


def test_the_flag_is_saved_on_the_reply(client, monkeypatch):
    import storage
    route(monkeypatch, ["coding"])
    quiet_turn(monkeypatch, [call("plan", {"steps": STEPS})], "Plan ready. Go ahead?")
    client.post("/chat/stream", json={"conversation_id": "c1", "message": "build a site", "plan_first": True})
    reply = storage.get_conversation("c1")["messages"][-1]
    assert reply["plan_mode"] is True
