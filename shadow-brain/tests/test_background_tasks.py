"""Background commands used to vanish from view once started: the model was
told a pid and the user saw nothing. They are now tasks, listed per chat with
their output and how they ended, and the model can check on one."""
import os
import time

import pytest

import settings
import tasks
from tools import shell

pytestmark = pytest.mark.skipif(os.name == "nt", reason="uses a POSIX shell")


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    ws = tmp_path / "ws"
    ws.mkdir()
    settings.update_settings({"workspace": str(ws)})
    monkeypatch.setattr(shell, "STARTUP_S", 0.5)
    yield ws
    shell.stop_all()


def start(command, chat="chat-a"):
    out = shell.run_command(command, background=True, session={"chat": chat})
    return out.split("(task ")[1].split(")")[0]


def test_a_task_is_listed_for_its_own_chat_only(workspace):
    tid = start("echo starting; sleep 30")
    mine = tasks.for_chat("chat-a")
    assert [t["id"] for t in mine] == [tid] and mine[0]["status"] == "running"
    assert "starting" in mine[0]["tail"]
    assert tasks.for_chat("chat-b") == []


def test_how_it_ended_is_kept(workspace):
    tid = start("sleep 1; echo built; exit 3")
    out = shell.task_output(tid, wait=5, session={"chat": "chat-a"})
    assert "failed" in out and "exit code 3" in out and "built" in out
    assert tasks.get(tid)["status"] == "failed"


def test_waiting_returns_when_it_finishes(workspace):
    tid = start("sleep 1; echo done")
    started = time.time()
    out = shell.task_output(tid, wait=20, session={"chat": "chat-a"})
    assert "exited" in out and time.time() - started < 6


def test_another_chat_cant_read_it(workspace):
    tid = start("echo secret; sleep 30")
    assert shell.task_output(tid, session={"chat": "chat-b"}).startswith("Error")


def test_stop_and_dismiss_from_the_ui(workspace, client):
    tid = start("sleep 30", chat="c1")
    listed = client.get("/conversations/c1/tasks").json()["tasks"]
    assert listed[0]["id"] == tid
    assert client.delete(f"/tasks/{tid}").status_code == 409
    assert client.post(f"/tasks/{tid}/stop").json()["task"]["status"] == "stopped"
    assert client.delete(f"/tasks/{tid}").status_code == 200
    assert client.get("/conversations/c1/tasks").json()["tasks"] == []
