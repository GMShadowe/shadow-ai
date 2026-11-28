""""Always allow" on a run_command card used to switch the whole tool on. It
can now allow one kind of command, by its first word or two."""
import threading

import assistants
import model
import permissions
from model import stream_model
from tests.helpers import call, scripted
from tools.command_rules import allowed, rule_for


def test_the_rule_offered():
    assert rule_for("npm test --watch") == "npm test"
    assert rule_for("npm run dev") == "npm run dev"
    assert rule_for("cargo build --release") == "cargo build"
    assert rule_for("make") == "make"


def test_no_rule_for_anything_that_would_allow_everything():
    for command in ["python3 app.py", "bash build.sh", "rm -rf build", "sudo make install", "curl example.com",
                    "npx create-vite", "npm run", "git push origin main", "git -c core.pager=x log", "git",
                    "./script.sh", "npm test; rm -rf ~", "npm test && echo hi", "npm test > out.txt", "env X=1 npm test"]:
        assert rule_for(command) is None, command


def test_what_a_rule_lets_through():
    assert allowed("npm test --watch", ["npm test"])
    assert allowed("git status -s", ["git status"])
    assert not allowed("npm publish", ["npm test"])
    assert not allowed("git commit -m x", ["git status"])
    assert not allowed("npm test && rm -rf src", ["npm test"])
    assert not allowed("npm run build", ["npm run dev"])


def _answer_when_asked(*decisions):
    """Answers each card as it appears, in order."""
    def answer():
        queue = list(decisions)
        answered = set()
        for _ in range(500):
            with permissions._lock:
                pending = [p for p in permissions._pending if p not in answered]
            if pending and queue:
                answered.add(pending[0])
                permissions.resolve(pending[0], queue.pop(0))
                if not queue:
                    return
            threading.Event().wait(0.01)
    threading.Thread(target=answer, daemon=True).start()


def test_always_allow_this_command_saves_a_rule_not_the_tool(monkeypatch):
    aid = assistants.active_id()
    ran = []
    monkeypatch.setattr(model, "call_tool", lambda name, args: ran.append(args["command"]) or "ok")
    monkeypatch.setattr(model, "_chat_stream", scripted(
        [call("run_command", {"command": "npm test"})],
        [call("run_command", {"command": "npm test --watch"})],
        [call("run_command", {"command": "npm publish"})], "Done."))
    _answer_when_asked("always_command", "deny")
    events = list(stream_model([{"role": "user", "content": "test it"}], ["run_command"],
                               ask_tools=["run_command"], aid=aid))
    cards = [e for e in events if e["type"] == "permission"]
    assert cards[0]["rule"] == "npm test"
    assert assistants.get_profile(aid)["allowed_commands"] == ["npm test"]
    assert assistants.get_profile(aid)["tools"].get("run_command") != "on"
    assert len(cards) == 2 and cards[1]["args"]["command"] == "npm publish"
    assert ran[:2] == ["npm test", "npm test --watch"]


def test_a_turn_with_web_or_mail_content_still_asks(monkeypatch):
    aid = assistants.active_id()
    assistants.allow_command("npm test", aid)
    monkeypatch.setattr(model, "call_tool", lambda name, args: "ok")
    monkeypatch.setattr(model, "_chat_stream", scripted([call("run_command", {"command": "npm test"})], "Done."))
    _answer_when_asked("deny")
    events = list(stream_model([{"role": "user", "content": "x"}], ["run_command", "mail_read"],
                               ask_tools=["run_command"], aid=aid))
    card = next(e for e in events if e["type"] == "permission")
    assert "rule" not in card


def test_the_settings_api_cannot_store_a_dangerous_rule():
    profile = assistants.update_profile({"allowed_commands": ["npm test", "python3", "rm", "git", "npm test"]})
    assert profile["allowed_commands"] == ["npm test"]


def test_settings_can_remove_a_rule_and_cannot_add_a_bad_one(client):
    assistants.allow_command("npm test")
    assistants.allow_command("cargo build")
    r = client.put("/settings", json={"allowed_commands": ["cargo build", "bash"]})
    assert r.status_code == 200
    assert assistants.get_profile()["allowed_commands"] == ["cargo build"]
