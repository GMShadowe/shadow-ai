"""A task list the model keeps: small models drift halfway through long jobs,
and a reply that ends with steps left is asked once to carry on."""
import orchestrator
from memory.short_term import ShortTermMemory
from model import PLAN_NUDGE
from orchestrator import handle_turn
from tests.helpers import call, quiet_turn, system_text
from tools.plan import plan, unfinished


def test_the_list_is_kept_and_ticked():
    session = {}
    out = plan(["make the folder", "write app.js", "run it"], 1, session=session)
    assert out.splitlines()[:3] == ["1. [x] make the folder", "2. [ ] write app.js", "3. [ ] run it"]
    assert out.endswith("Next: write app.js")
    assert unfinished(session) == ["write app.js", "run it"]
    assert plan(["a", "b"], 9, session=session).endswith("All steps are done.")


def test_bad_plans_say_why():
    assert plan(["only one"]).startswith("Error")
    assert plan([str(i) for i in range(12)]).startswith("Error")
    assert plan("1. make it\n2. run it").splitlines()[0] == "1. [ ] make it"


def route(monkeypatch):
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": ["system"], "method": "test", "probabilities": None, "ms": 0})


def test_stopping_with_steps_left_is_asked_once(monkeypatch):
    route(monkeypatch)
    fake, _ = quiet_turn(monkeypatch,
                         [call("plan", {"steps": ["make folder", "write file", "run it"], "done": 1})],
                         "I made the folder.", "Carried on and finished.")
    memory = ShortTermMemory()
    result = handle_turn("set up a tiny node project and run it", memory)
    nudges = [m["content"] for m in fake.seen[2] if m["role"] == "user"]
    assert PLAN_NUDGE.format(left="write file; run it") in nudges
    assert result["reply"] == "Carried on and finished."


def test_an_old_plan_never_nags_a_new_question(monkeypatch):
    route(monkeypatch)
    memory = ShortTermMemory()
    memory.session["plan"] = {"steps": ["a", "b"], "done": 0}
    fake, _ = quiet_turn(monkeypatch, "Your disk has 40 GB free.")
    result = handle_turn("how much disk space is left", memory)
    assert result["reply"] == "Your disk has 40 GB free."
    assert len(fake.seen) == 1
    assert "Your task list from earlier in this chat" in system_text(fake.seen[0])
