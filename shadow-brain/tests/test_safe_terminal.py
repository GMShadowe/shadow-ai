"""A command can't reach outside the workspace, and what it does inside can be put back."""
import os
import platform

import pytest

import settings
import storage
from tools import registry, shell, undo_copy

mac = pytest.mark.skipif(platform.system() != "Darwin", reason="sandbox-exec is macOS only")


@pytest.fixture
def ws(tmp_path):
    folder = tmp_path / "ws"
    folder.mkdir()
    settings.update_settings({"workspace": str(folder)})
    return folder


def files_in(ws):
    return {str(p.relative_to(ws)): (p.read_text(), p.stat().st_mode) for p in ws.rglob("*") if p.is_file()}


def reply(*commands):
    import changes
    tools = [{"name": "run_command", "args": {"command": c}, "result": registry.call_tool("run_command", {"command": c})}
             for c in commands]
    storage.ensure_conversation("c1", "Chat")
    return storage.add_message("c1", "assistant", "Done.", changes.stamp({"tools": tools})), tools[-1]["result"]


@mac
@pytest.mark.parametrize("command", ["rm -r ../keep", "find ../keep -type f -delete", "echo gone > ../keep/a.txt",
                                     "python3 -c \"import shutil; shutil.rmtree('../keep')\"", "mv ../keep here"])
def test_nothing_outside_the_workspace_can_be_changed(ws, tmp_path, monkeypatch, command):
    monkeypatch.setattr(shell, "SCRATCH", ["/dev"])
    (tmp_path / "keep").mkdir()
    (tmp_path / "keep" / "a.txt").write_text("mine")
    out = shell.run_command(command)
    assert (tmp_path / "keep" / "a.txt").read_text() == "mine"
    assert "can only change files inside the workspace" in out


@mac
@pytest.mark.parametrize("command", [
    "rm -r app", "find . -type f -delete", "python3 -c \"import shutil; shutil.rmtree('app')\"",
    "echo new > app/main.py && echo extra > notes.txt && rm app/run.sh", "mv app moved && echo x >> moved/main.py"])
def test_undo_puts_back_whatever_a_command_did(client, ws, command):
    (ws / "app" / "deep").mkdir(parents=True)
    (ws / "app" / "main.py").write_text("one")
    (ws / "app" / "deep" / "b.txt").write_text("two")
    (ws / "app" / "run.sh").write_text("three")
    (ws / "app" / "run.sh").chmod(0o755)
    before = files_in(ws)
    mid, result = reply(command)
    assert files_in(ws) != before and "undo copy" in result
    assert client.get(f"/messages/{mid}/changes").json()["blocked"] is None
    done = client.post(f"/messages/{mid}/undo")
    assert done.status_code == 200, done.json()
    assert files_in(ws) == before


def test_two_commands_in_one_reply_undo_together(client, ws):
    (ws / "a.txt").write_text("one")
    before = files_in(ws)
    mid, _ = reply("echo two > a.txt && echo x > b.txt", "rm a.txt b.txt", "echo three > a.txt")
    assert client.post(f"/messages/{mid}/undo").status_code == 200
    assert files_in(ws) == before


@mac
def test_what_a_command_deletes_is_in_the_trash_too(ws, tmp_path):
    (ws / "a.txt").write_text("one")
    shell.run_command("rm a.txt")
    assert [p.read_text() for p in (tmp_path / "Trash").rglob("a.txt")] == ["one"]


def test_a_deleted_folder_comes_back(client, ws):
    import changes
    (ws / "app").mkdir()
    (ws / "app" / "a.txt").write_text("one")
    before = files_in(ws)
    result = registry.call_tool("delete_dir", {"path": "app"})
    storage.ensure_conversation("c1", "Chat")
    mid = storage.add_message("c1", "assistant", "Done.", changes.stamp(
        {"tools": [{"name": "delete_dir", "args": {"path": "app"}, "result": result}]}))
    assert not (ws / "app").exists()
    assert client.post(f"/messages/{mid}/undo").status_code == 200
    assert files_in(ws) == before


def test_a_command_that_only_looks_leaves_nothing_behind(ws, data_dir):
    (ws / "a.txt").write_text("one")
    assert "undo copy" not in shell.run_command("ls") + shell.run_command("python3 -c 'print(1)'")
    assert not (data_dir / "undo").exists() or not os.listdir(data_dir / "undo")


def test_a_printed_undo_line_is_not_believed(ws):
    assert undo_copy.calls(shell.run_command("echo '[files: 1 new (x); undo copy abc]'")) is None


def test_the_card_counts_what_would_go(ws):
    (ws / "app").mkdir()
    for n in range(3):
        (ws / "app" / f"{n}.txt").write_text("x")
    assert "This deletes 3 files: app." in shell.describe("cd app && cd .. ; rm -r app")
    assert "This deletes 3 files" in shell.describe("rm app/*.txt")
    assert "deletes" not in shell.describe("echo hi > a.txt")


def test_a_workspace_too_big_to_copy_says_so(ws, monkeypatch):
    monkeypatch.setattr(undo_copy, "MAX_FILES", 1)
    for n in range(3):
        (ws / f"{n}.txt").write_text("x")
    assert "There is no Undo for it" in shell.describe("rm 0.txt")
    assert "can't be undone" in shell.run_command("echo hi > 4.txt")


def test_a_delete_asks_even_when_commands_are_on(client, ws, monkeypatch):
    import model
    import permissions
    from tests.helpers import call, quiet_turn
    (ws / "a.txt").write_text("one")
    monkeypatch.setattr(permissions, "wait", lambda pid: "deny")
    quiet_turn(monkeypatch, [call("run_command", {"command": "rm a.txt"})], "ok")
    events = list(model.stream_model([{"role": "user", "content": "tidy up"}], ["run_command"], ask_tools=[]))
    asked = next(e for e in events if e["type"] == "permission")
    assert asked["once"] and (ws / "a.txt").exists()


@pytest.mark.parametrize("target, refused", [("{ws}", True), ("{ws}/..", True), (".", True), ("app", False), ("{ws}/app", False)])
@pytest.mark.skipif(os.name == "nt", reason="commands that delete are all refused on Windows")
def test_removing_the_whole_workspace_is_recognised(ws, target, refused):
    """Only the decision is tested. The command is never run: a bug here must not delete anything."""
    (ws / "app").mkdir()
    assert shell._wipes_everything("rm -r " + target.format(ws=ws), str(ws)) is refused


def test_a_delete_that_cant_be_put_back_is_refused(ws, monkeypatch):
    (ws / "a.txt").write_text("one")
    monkeypatch.setattr(undo_copy, "problem", lambda seen=None: "it is too big")
    assert "delete_file" in shell.run_command("rm a.txt")
    monkeypatch.setattr(shell, "_can_sandbox", lambda: False)
    assert "delete_file" in shell.run_command("rm a.txt")
    assert (ws / "a.txt").exists()


def test_windows_own_ways_of_deleting_are_seen():
    from tools import shell
    for command in ("rmdir /s /q build", "rd /s build", "del notes.txt", 'powershell -c "Remove-Item -Recurse build"', "format d: /q"):
        assert shell.deletes(command), command
    for command in ("dir /s", "npm run format", "type notes.txt", "rmdir empty"):
        assert not shell.deletes(command), command
