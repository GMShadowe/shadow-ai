"""Every run_command used to start fresh in the workspace, so "cd myapp" was
forgotten on the next call and the 4B wrote "cd x && ..." every time. A chat's
shell now keeps its folder and exported variables, inside the workspace."""
import os

import pytest

import settings
from tools.read_only import is_read_only
from tools.registry import call_tool, SESSION_KEY
from tools.shell import run_command

pytestmark = pytest.mark.skipif(os.name == "nt", reason="uses a POSIX shell")


@pytest.fixture
def workspace(tmp_path):
    ws = tmp_path / "ws"
    (ws / "myapp" / "src").mkdir(parents=True)
    (ws / "myapp" / "README.md").write_text("hello\n")
    settings.update_settings({"workspace": str(ws)})
    return ws


def test_cd_and_export_carry_over(workspace):
    session = {}
    out = run_command("cd myapp && export GREETING=hi", session=session)
    assert "now in myapp" in out
    assert run_command("pwd", session=session).splitlines()[0].endswith("/ws/myapp")
    assert "hi" in run_command("echo $GREETING", session=session)
    assert "README.md" in run_command("ls", session=session)


def test_two_chats_have_two_shells(workspace):
    one, two = {}, {}
    run_command("cd myapp", session=one)
    assert run_command("pwd", session=two).splitlines()[0].endswith("/ws")


def test_leaving_the_workspace_is_not_kept(workspace):
    session = {}
    run_command("cd myapp", session=session)
    out = run_command("cd / && pwd", session=session)
    assert "isn't kept" in out
    assert run_command("pwd", session=session).splitlines()[0].endswith("/ws/myapp")


def test_the_exit_code_is_still_the_commands(workspace):
    assert "[exit code 3]" in run_command("sh -c 'exit 3'", session={})


def test_no_session_means_the_old_behaviour(workspace):
    run_command("cd myapp")
    assert run_command("pwd").splitlines()[0].endswith("/ws")


def test_the_model_cannot_send_its_own_session(workspace):
    real = {}
    call_tool("run_command", {"command": "cd myapp", SESSION_KEY: real})
    assert real.get("cwd", "").endswith("myapp")
    assert call_tool("run_command", {"command": "pwd", SESSION_KEY: "not a dict"}).splitlines()[0].endswith("/ws")


def test_read_only_follows_the_chats_folder(workspace):
    inside = str(workspace / "myapp")
    assert is_read_only("cat README.md", inside)
    assert is_read_only("cd myapp")
    assert is_read_only("cd myapp && ls src")
    assert not is_read_only("cd / && ls")
    assert not is_read_only("cd .. && ls", inside)
    os.symlink("/etc", workspace / "myapp" / "out")
    assert not is_read_only("cat out/hosts", inside)


def test_the_prompt_says_where_the_shell_is(workspace):
    from orchestrator import shell_note
    session = {}
    assert "in the workspace now" in shell_note(session)
    run_command("cd myapp/src", session=session)
    assert "It is in myapp/src (inside the workspace) now." in shell_note(session)
