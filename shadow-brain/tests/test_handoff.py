"""A big build isn't started by a small model, and one stuck on broken code says who could take over."""
import pytest

import handoff
import settings
from router import classifier, laya_router
from tests.helpers import call, quiet_turn, system_text

BIG = "make a full social media app with stories and payments"


@pytest.fixture
def judged(monkeypatch):
    """Laya answers what the test says."""
    settings.update_settings({"router": "laya"})
    answers = {"kind": "ordinary", "route": "coding"}
    monkeypatch.setattr(laya_router, "predict_routes", lambda *a: ({answers["route"]: .9, "chat" if answers["route"] != "chat" else "system": .05}, 1))
    monkeypatch.setattr(laya_router, "predict_kind", lambda *a: {answers["kind"]: .92, "small" if answers["kind"] != "small" else "ordinary": .03})
    return answers


def turn(monkeypatch, text, *steps, memory=None, **options):
    from memory.short_term import ShortTermMemory
    from orchestrator import handle_turn
    fake, _ = quiet_turn(monkeypatch, *steps)
    return fake, handle_turn(text, memory or ShortTermMemory(), **options)


def models(monkeypatch, *installed, ram=17.2):
    monkeypatch.setattr(handoff, "_installed", lambda: set(installed))
    monkeypatch.setattr(handoff, "_machine", lambda: {"os": "macOS 26", "machine": "arm64", "ram_total_gb": ram, "gpu": None})


def test_a_big_build_is_handed_on_and_then_built_a_piece_at_a_time(client, monkeypatch, judged):
    from memory.short_term import ShortTermMemory
    judged["kind"] = "bigbuild"
    models(monkeypatch, "qwen3.5:4b", "gemma4:12b", ram=25.8)
    memory = ShortTermMemory()
    fake, done = turn(monkeypatch, BIG, "Too big for me.", memory=memory)
    assert done["handoff"]["reason"] == "big" and done["handoff"]["to"]["tier"] == "primal"
    assert "write_file" not in fake.tools[0] and "builds nothing" in system_text(fake.seen[0])
    fake, done = turn(monkeypatch, "ok start with that", "Ok.", memory=memory)
    assert "write_file" in fake.tools[0] and not done["handoff"]
    assert "plan" not in fake.tools[0] and "only the next piece" in system_text(fake.seen[0])


def test_a_stronger_model_builds_it(client, monkeypatch, judged):
    judged["kind"] = "bigbuild"
    models(monkeypatch, "gemma4:12b", ram=25.8)
    fake, done = turn(monkeypatch, BIG, "On it.", tier="primal")
    assert "write_file" in fake.tools[0] and not done["handoff"]


def test_plus_is_offered_for_broken_code_but_not_for_a_big_build(monkeypatch):
    models(monkeypatch, "qwen3.5:4b", "qwen3.5:9b")
    assert handoff.stronger("default", big=False)["tier"] == "plus"
    assert handoff.stronger("default", big=True) is None
    assert "no stronger model fits" in handoff.big_note(handoff.offer("default", "big"))


def test_code_that_still_fails_offers_a_stronger_model(client, monkeypatch, judged):
    models(monkeypatch, "qwen3.5:4b", "qwen3.5:9b")
    from assistants import active_id, set_tool_state
    set_tool_state("run_command", "on", active_id())
    broken = [call("write_file", {"path": "a.py", "content": "raise SystemExit(3)"})]
    run = [call("run_command", {"command": "python3 a.py"})]
    _, done = turn(monkeypatch, "write a script that adds two numbers", broken, run, "It works!", run, "I couldn't get it to work.")
    assert done["handoff"]["reason"] == "stuck" and done["handoff"]["to"]["tier"] == "plus"


def test_an_online_model_is_offered_only_when_nothing_local_fits_and_not_offline(monkeypatch):
    import custom
    models(monkeypatch, "qwen3.5:4b")
    monkeypatch.setattr(custom, "all_models", lambda: [{"id": "byok:x", "kind": "byok", "label": "X", "model": "x", "base_url": "https://api.x.com/v1"}])
    assert handoff.stronger("default", big=True)["host"] == "api.x.com"
    settings.update_settings({"offline": True})
    assert handoff.stronger("default", big=True) is None


@pytest.mark.parametrize("text, kind, route, expected", [
    ("my cat died last night", "personal", "chat", "personal"),
    ("who won the match", "personal", "research", "ordinary"),
    ("4 friends, dinner was 3860, one of us only had a coke for 60", "personal", "chat", "careful"),
    ("make a netflix clone", "bigbuild", "coding", "bigbuild"),
    ("kill the process on port 3000", "bigbuild", "system", "ordinary")])
def test_the_kind_is_trusted_where_the_route_agrees(text, kind, route, expected):
    assert classifier._kind(text, {kind: .8, "small": .1}, {route: .9, "files": .05}) == expected


def test_shadow_knows_its_computer_its_limits_and_the_other_models(client, monkeypatch):
    import awareness
    models(monkeypatch, "qwen3.5:4b")
    monkeypatch.setattr(awareness.cool, "_machine", lambda: {"ram_total_gb": 17.2, "gpu": None})
    said = awareness.identity("default")
    assert "16 GB of memory" in said and "not good at whole apps" in said
    assert "Default (you, now)" in said and "Plus (fits, not downloaded)" in said and "Primal (doesn't fit" in said
