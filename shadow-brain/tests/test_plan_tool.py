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


def route(monkeypatch, adapter="system"):
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": [adapter], "method": "test", "probabilities": None, "ms": 0})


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


def test_each_result_reminds_the_model_to_tick_its_plan(monkeypatch):
    route(monkeypatch, "coding")
    steps = ["write notes.txt", "list the folder"]
    fake, _ = quiet_turn(monkeypatch,
                         [call("plan", {"steps": steps})],
                         [call("write_file", {"path": "notes.txt", "content": "hi"})],
                         [call("plan", {"steps": steps, "done": 2})],
                         "Done: wrote notes.txt and listed the folder.")
    memory = ShortTermMemory()
    handle_turn("write notes.txt then list the folder", memory)
    tool_results = [m["content"] for m in fake.seen[2] if m["role"] == "tool"]
    assert "Next: write notes.txt. If that step is finished now, call plan with done=1" in tool_results[-1]
    assert "Your plan" not in tool_results[0]
    assert unfinished(memory.session) == []


def test_steps_that_only_update_the_plan_are_given_back(monkeypatch):
    import model
    route(monkeypatch, "coding")
    monkeypatch.setattr(orchestrator, "max_steps", lambda effort=None, shell=False: 3)
    steps = ["write a.txt", "write b.txt"]
    fake, _ = quiet_turn(monkeypatch,
                         [call("plan", {"steps": steps})],
                         [call("write_file", {"path": "a.txt", "content": "a"})],
                         [call("plan", {"steps": steps, "done": 1})],
                         [call("write_file", {"path": "b.txt", "content": "b"})],
                         [call("plan", {"steps": steps, "done": 2})],
                         "Wrote both.")
    result = handle_turn("write a.txt and b.txt", ShortTermMemory())
    assert result["reply"] == "Wrote both."
    assert "out_of_steps" not in [t["name"] for t in result["tools"]]

    monkeypatch.setattr(model, "FREE_PLAN_STEPS", 1)
    fake, _ = quiet_turn(monkeypatch, *([[call("plan", {"steps": steps})]] * 6))
    result = handle_turn("write a.txt and b.txt", ShortTermMemory())
    assert [t["name"] for t in result["tools"]].count("plan") == 4
