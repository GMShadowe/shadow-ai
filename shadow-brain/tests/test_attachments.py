"""Files and folders attached in the chat, and handed back to the user."""
import io
import json
import os
import zipfile

import pytest

import attached
from config import get_workspace
from tests.helpers import call, quiet_turn, system_text
from tools import attachments


@pytest.fixture
def workspace(client, tmp_path):
    import settings
    folder = tmp_path / "space"
    folder.mkdir()
    settings.update_settings({"workspace": str(folder)})
    return folder


def upload(client, path, data=b"hello", **more):
    return client.post("/files", params={"path": path, **more}, content=data)


def test_a_file_is_copied_in_and_never_over_another(client, workspace):
    assert upload(client, "notes.txt").json()["path"] == "Attachments/notes.txt"
    assert upload(client, "notes.txt", b"other").json()["path"] == "Attachments/notes 2.txt"
    assert (workspace / "Attachments" / "notes.txt").read_bytes() == b"hello"


def test_a_folder_keeps_its_shape(client, workspace):
    top = upload(client, "physics/a.txt").json()["path"]
    assert top == "Attachments/physics"
    assert upload(client, "physics/week 1/b.txt", top=top).json()["path"] == top
    assert (workspace / "Attachments/physics/week 1/b.txt").exists()
    assert upload(client, "physics/.git/config", top=top).status_code == 400
    assert upload(client, "physics/x.txt", top="Attachments/else").status_code == 400


@pytest.mark.parametrize("name", ["../../evil.txt", "/etc/evil.txt", "a]\n[b.txt", "..\\evil.txt"])
def test_a_name_cant_leave_the_folder_or_the_brackets(client, workspace, name):
    got = upload(client, name)
    if got.status_code == 200:
        path = got.json()["path"]
        assert os.path.realpath(workspace / path).startswith(str(workspace / "Attachments"))
        assert attached.split("hi" + attached.line(path, False)) == ("hi", [path])
    assert not list(workspace.parent.glob("evil*"))


def test_only_an_unsent_attachment_can_be_taken_back(client, workspace, monkeypatch):
    quiet_turn(monkeypatch, "Fine.")
    path = upload(client, "a.txt").json()["path"]
    assert client.request("DELETE", "/files", params={"path": path}).json()["ok"]
    assert not (workspace / path).exists()
    path = upload(client, "b.txt").json()["path"]
    client.post("/chat/stream", json={"conversation_id": "c1", "message": "read it", "files": [path]})
    assert not client.request("DELETE", "/files", params={"path": path}).json()["ok"]
    (workspace / "mine.txt").write_text("x")
    assert not client.request("DELETE", "/files", params={"path": "mine.txt"}).json()["ok"]
    assert (workspace / path).exists() and (workspace / "mine.txt").exists()


def test_an_attached_file_is_read_first_and_its_name_routes_nothing(client, workspace, monkeypatch):
    import orchestrator
    fake, _ = quiet_turn(monkeypatch, "It is about lenses.", "Still lenses.")
    monkeypatch.setattr(orchestrator, "call_tool", lambda *a: pytest.fail("something else ran"))
    path = upload(client, "latest news chart quiz.txt", b"Lenses bend light.").json()["path"]
    out = client.post("/chat/stream", json={"conversation_id": "c1", "message": "summarise this", "files": [path]})
    events = [json.loads(line[6:]) for line in out.text.splitlines() if line.startswith("data: ")]
    assert events[-1]["type"] == "done" and events[-1]["route"] == "files"
    sent = fake.seen[0]
    assert any("Lenses bend light." in m["content"] for m in sent if m["role"] == "tool")
    assert any(m["role"] == "user" and f"[Attached file: {path}]" in m["content"] for m in sent)
    assert "The user attached" in system_text(sent)
    assert not {"web_search", "show_chart", "show_quiz"} & set(fake.tools[0]) and "give_file" in fake.tools[0]
    chat = client.get("/conversations/c1").json()
    assert chat["title"] == "summarise this" and path in chat["messages"][0]["content"]
    client.post("/chat/regenerate", json={"conversation_id": "c1"})
    assert any("Lenses bend light." in m["content"] for m in fake.seen[-1] if m["role"] == "tool")


def test_an_attached_folder_is_listed_and_a_small_one_read(client, workspace, monkeypatch):
    fake, _ = quiet_turn(monkeypatch, "Two files.")
    top = upload(client, "trip/a.txt", b"Bus at nine").json()["path"]
    upload(client, "trip/b.txt", b"Bring water", top=top)
    client.post("/chat/stream", json={"conversation_id": "c1", "message": "", "files": [top]})
    seen = "\n".join(m["content"] for m in fake.seen[0] if m["role"] == "tool")
    assert "[file] a.txt" in seen and "Bus at nine" in seen and "Bring water" in seen
    assert "[Attached folder: Attachments/trip]" in fake.seen[0][-4]["content"] + str(fake.seen[0])


def test_a_path_that_was_never_attached_is_refused(client, workspace):
    (workspace / "secret.txt").write_text("x")
    for path in ("secret.txt", "Attachments/../secret.txt", "Attachments/gone.txt"):
        got = client.post("/chat/stream", json={"conversation_id": "c1", "message": "hi", "files": [path]})
        assert got.status_code == 400
    path = upload(client, "a.txt").json()["path"]
    got = client.post("/chat/stream", json={"conversation_id": "c1", "message": "hi", "files": [path], "anonymous": True})
    assert got.status_code == 400


def test_giving_a_file_or_a_folder(client, workspace):
    (workspace / "physics").mkdir()
    (workspace / "physics" / "a.txt").write_text("one")
    (workspace / "physics" / "secret").symlink_to("/etc/hosts")
    assert attachments.give_file("physics").startswith("Shown: a card for the folder physics (")
    assert attachments.give_file("nope").startswith("Error:")
    info = client.get("/files/info", params={"path": "physics"}).json()
    assert info["folder"] and info["files"] == 1 and info["bytes"] == 3
    got = client.get("/files/download", params={"path": "physics"})
    assert "physics.zip" in got.headers["content-disposition"]
    assert zipfile.ZipFile(io.BytesIO(got.content)).namelist() == ["physics/a.txt"]
    one = client.get("/files/download", params={"path": "physics/a.txt"})
    assert one.content == b"one" and one.headers["content-disposition"].startswith("attachment")
    for path in ("../x", "/etc/hosts", "physics/secret"):
        assert client.get("/files/download", params={"path": path}).status_code == 400
    assert client.get("/files/info", params={"path": "gone"}).status_code == 404


def test_a_chat_that_is_only_a_file_is_titled_with_its_name():
    import storage
    assert storage.title_from("" + attached.line("Attachments/essay.docx", False)) == "essay.docx"
