import os

import pytest

import settings
import storage
from tools.registry import call_tool


@pytest.fixture
def workspace(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    settings.update_settings({"workspace": str(ws)})
    return ws


def reply(*calls):
    import changes

    tools = [{"name": name, "args": args, "result": call_tool(name, args)} for name, args in calls]
    storage.ensure_conversation("c1", "Chat")
    return storage.add_message("c1", "assistant", "Done.", changes.stamp({"tools": tools}))


def seen(ws):
    return {str(p.relative_to(ws)): p.read_text() for p in ws.rglob("*") if p.is_file()}


def old(ws, name, text):
    (ws / name).parent.mkdir(parents=True, exist_ok=True)
    (ws / name).write_text(text)
    os.utime(ws / name, (1_700_000_000, 1_700_000_000))


def test_what_changed_is_listed_with_its_lines(client, workspace):
    old(workspace, "a.py", "x = 1\ny = 2\n")
    mid = reply(("edit_file", {"path": "a.py", "find": "x = 1", "replace": "x = 5"}),
                ("write_file", {"path": "new.txt", "content": "hello\n"}))
    body = client.get(f"/messages/{mid}/changes").json()
    a, new = body["files"]
    assert (a["status"], a["added"], a["removed"]) == ("edited", 1, 1)
    assert "-x = 1" in a["lines"] and "+x = 5" in a["lines"]
    assert (new["status"], new["added"]) == ("new", 1)
    assert body["blocked"] is None


@pytest.mark.parametrize("calls", [
    [("edit_file", {"path": "a.py", "find": "one", "replace": "two"}),
     ("edit_file", {"path": "a.py", "find": "two", "replace": "three"})],
    [("write_file", {"path": "n/new.txt", "content": "hi"})],
    [("delete_file", {"path": "a.py"})],
    [("delete_file", {"path": "a.py"}), ("write_file", {"path": "a.py", "content": "again"})],
    [("move_file", {"source": "a.py", "dest": "b/c.py"}),
     ("edit_file", {"path": "b/c.py", "find": "one", "replace": "two"})],
    [("move_file", {"source": "a.py", "dest": "a.bak"}), ("write_file", {"path": "a.py", "content": "fresh"})],
    [("delete_file", {"path": "a.py"}), ("move_file", {"source": "dir/in.txt", "dest": "a.py"})],
    [("move_file", {"source": "dir", "dest": "moved"}),
     ("write_file", {"path": "moved/in.txt", "content": "changed"}),
     ("write_file", {"path": "moved/extra.txt", "content": "more"})],
    [("write_file", {"path": "dir/in.txt", "content": "changed"}), ("move_file", {"source": "dir", "dest": "moved"})],
])
def test_undo_puts_everything_back(client, workspace, calls):
    old(workspace, "a.py", "one")
    old(workspace, "dir/in.txt", "inside")
    before = seen(workspace)
    mid = reply(*calls)
    done = client.post(f"/messages/{mid}/undo")
    assert done.status_code == 200, done.json()
    assert seen(workspace) == before
    assert client.post(f"/messages/{mid}/undo").status_code == 409


def test_replies_undo_one_after_another(client, workspace):
    old(workspace, "a.py", "one")
    first = reply(("write_file", {"path": "a.py", "content": "two"}))
    second = reply(("write_file", {"path": "a.py", "content": "three"}))
    os.utime(workspace / "a.py", (4_000_000_000, 4_000_000_000))
    assert "changed again" in client.post(f"/messages/{first}/undo").json()["detail"]
    os.utime(workspace / "a.py", (1_700_000_005, 1_700_000_005))
    assert client.post(f"/messages/{second}/undo").status_code == 200
    assert client.post(f"/messages/{first}/undo").status_code == 200
    assert seen(workspace) == {"a.py": "one"}


def test_a_users_later_edit_is_never_undone(client, workspace):
    old(workspace, "a.py", "one")
    mid = reply(("write_file", {"path": "a.py", "content": "two"}))
    (workspace / "a.py").write_text("mine")
    os.utime(workspace / "a.py", (4_000_000_000, 4_000_000_000))
    assert client.post(f"/messages/{mid}/undo").status_code == 409
    assert seen(workspace) == {"a.py": "mine"}


def test_another_workspace_is_left_alone(client, workspace, tmp_path):
    mid = reply(("write_file", {"path": "a.txt", "content": "two"}))
    other = tmp_path / "other"
    other.mkdir()
    (other / "a.txt").write_text("somebody else's")
    settings.update_settings({"workspace": str(other)})
    assert client.post(f"/messages/{mid}/undo").status_code == 409
    assert seen(other) == {"a.txt": "somebody else's"}


def test_a_file_made_and_deleted_again_leaves_nothing_to_undo(client, workspace):
    mid = reply(("write_file", {"path": "t.txt", "content": "x"}), ("delete_file", {"path": "t.txt"}))
    assert client.get(f"/messages/{mid}/changes").json()["files"] == []
    assert client.post(f"/messages/{mid}/undo").status_code == 409


def test_a_deleted_folder_cant_be_undone_and_says_so(client, workspace):
    old(workspace, "dir/in.txt", "inside")
    mid = reply(("delete_dir", {"path": "dir"}))
    assert "no copy" in client.get(f"/messages/{mid}/changes").json()["blocked"]


def test_an_undone_file_can_be_seen_by_the_next_turn(client, workspace):
    mid = reply(("write_file", {"path": "a.txt", "content": "x"}))
    assert storage.last_undone("c1") == []
    client.post(f"/messages/{mid}/undo")
    assert storage.last_undone("c1") == ["a.txt"]
