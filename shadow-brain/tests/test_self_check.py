import os

import pytest

import model
import permissions
import self_check
from config import get_workspace
from providers import Chunk, Msg
from tests.helpers import call


@pytest.fixture(autouse=True)
def fresh_folder():
    for name in ("a.py", "a.md", "b.py"):
        if os.path.exists(os.path.join(get_workspace(), name)):
            os.remove(os.path.join(get_workspace(), name))


def play(monkeypatch, *steps, results=None, ask=(), tools=("write_file", "run_command")):
    """steps: what the model does each time it is asked. results: what each run_command gives back."""
    queue, asked, outputs = list(steps), [], list(results or [])

    def fake(name, messages, schemas, temperature, provider=None, think=False):
        asked.append([dict(m) for m in messages])
        step = queue.pop(0)
        return iter([Chunk(Msg(content=step) if isinstance(step, str) else Msg(tool_calls=[step]))])

    real = model.call_tool
    monkeypatch.setattr(model, "_chat_stream", fake)
    monkeypatch.setattr(model, "call_tool", lambda name, args: outputs.pop(0) if name == "run_command" else real(name, args))
    events = list(model.stream_model([{"role": "user", "content": "write it"}], list(tools), max_steps=12, ask_tools=list(ask)))
    checked = [e["result"] for e in events if e["type"] == "tool_end" and e["name"] == "self_check"]
    return events[-1]["text"], checked, asked


WRITE = call("write_file", {"path": "a.py", "content": "def f():\n    return 1\n"})
RUN = call("run_command", {"command": "python3 a.py"})


def test_code_that_was_never_run_is_sent_back(monkeypatch):
    final, checked, asked = play(monkeypatch, WRITE, "Done!", RUN, "It works.", results=["1\n[exit code 0]"])
    assert final == "It works." and checked == [self_check.SEEN["untested"]]
    assert "a.py" in asked[2][-1]["content"]


def test_code_that_ran_and_printed_something_is_left_alone(monkeypatch):
    final, checked, _ = play(monkeypatch, WRITE, RUN, "Done.", results=["1\n[exit code 0]"])
    assert final == "Done." and checked == []


def test_a_run_that_prints_nothing_proves_nothing(monkeypatch):
    _, checked, _ = play(monkeypatch, WRITE, RUN, "Done.", RUN, "Tested.", results=["\n[exit code 0]", "ok\n[exit code 0]"])
    assert checked == [self_check.SEEN["silent"]]


def test_a_failed_run_is_not_done(monkeypatch):
    _, checked, _ = play(monkeypatch, WRITE, RUN, "Done.", RUN, "Fixed.", results=["[stderr]\nboom\n[exit code 1]", "1\n[exit code 0]"])
    assert checked == [self_check.SEEN["failed"]]


def test_it_asks_once_so_the_model_can_say_it_is_untested(monkeypatch):
    final, checked, _ = play(monkeypatch, WRITE, "Done.", "I haven't tested it.")
    assert final == "I haven't tested it." and len(checked) == 1


def test_changing_it_again_after_a_good_run_needs_another_run(monkeypatch):
    again = call("write_file", {"path": "a.py", "content": "def f():\n    return 2\n"})
    _, checked, _ = play(monkeypatch, WRITE, RUN, again, "Done.", RUN, "Good.", results=["1\n[exit code 0]", "2\n[exit code 0]"])
    assert checked == [self_check.SEEN["untested"]]


def test_a_refused_command_is_not_asked_for_again(monkeypatch):
    monkeypatch.setattr(permissions, "wait", lambda pid: "deny")
    _, checked, _ = play(monkeypatch, WRITE, RUN, "It's untested.", ask=["run_command"])
    assert checked == []


def test_notes_and_turns_without_a_shell_are_left_alone(monkeypatch):
    note = call("write_file", {"path": "a.md", "content": "hi"})
    assert play(monkeypatch, note, "Done.")[1] == []
    assert play(monkeypatch, WRITE, "Done.", tools=("write_file",))[1] == []


def test_a_syntax_error_is_caught_as_the_file_is_written(monkeypatch):
    broken = call("write_file", {"path": "b.py", "content": "def f(:\n"})
    _, _, asked = play(monkeypatch, broken, "Hm.", tools=("write_file",))
    assert "syntax error on line 1" in asked[1][-1]["content"]


@pytest.mark.parametrize("command, tests", [
    ("python3 a.py", True), ("cd app && npm test", True), ("./run.sh", True), (".venv/bin/python -m pytest", True),
    ("curl localhost:8000", True), ("ls", False), ("cat a.py", False), ("python3 -m py_compile a.py", False), ("node --version", False),
])
def test_which_commands_test_code(command, tests):
    assert self_check.tests_code(command) is tests


def test_a_server_left_running_counts_as_run():
    assert self_check.outcome("Started in the background (pid 41), listening on 8000.") is None
    assert self_check.outcome("Error: command timed out after 60 seconds") == "failed"


def test_a_fix_nobody_saw_work_is_still_stuck():
    checks = self_check.SelfCheck()
    wrote = ("write_file", {"path": "a.py"}, "Wrote 5 characters to a.py.")
    checks.saw(*wrote)
    assert not checks.stuck
    checks.saw("run_command", {"command": "python3 a.py"}, "boom\n[exit code 1]")
    checks.saw(*wrote)
    assert checks.stuck
    checks.saw("run_command", {"command": "python3 a.py"}, "1\n[exit code 0]")
    assert not checks.stuck
