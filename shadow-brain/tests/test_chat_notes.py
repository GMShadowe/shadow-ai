"""Chat memory: notes about one chat, written locally when it goes quiet,
kept in its prompt, and edited, deleted or kept forever from the sidebar."""
import pytest

import storage
from memory import chat_notes, long_term
from memory.short_term import ShortTermMemory
from tests.helpers import quiet_turn


class Reply:
    def __init__(self, text):
        self.message = type("M", (), {"content": text})


@pytest.fixture
def model(monkeypatch):
    asked = []

    def fake(model, messages, **kwargs):
        asked.append((messages[0]["content"], kwargs.get("fmt")))
        return Reply(fake.text)

    fake.text = '["Trip is 12-15 December", "Budget is 40,000 rupees"]'
    monkeypatch.setattr(chat_notes.providers, "ollama_chat", fake)
    storage.init()
    return fake, asked


def _say(cid, text="help me plan a trip to goa in december with friends on a budget"):
    storage.ensure_conversation(cid, text)
    storage.add_message(cid, "user", text)
    storage.add_message(cid, "assistant", "Sure, here's a plan.")


def _texts(cid):
    return [n["text"] for n in chat_notes.notes(cid)]


def test_a_quiet_chat_gets_notes_from_the_local_model(model):
    _, asked = model
    _say("c1")
    chat_notes.write("c1", "default", "default")
    assert _texts("c1") == ["Trip is 12-15 December", "Budget is 40,000 rupees"]
    assert asked[0][1] == chat_notes.FORMAT and "goa in december" in asked[0][0]


def test_only_new_messages_are_read_so_a_deleted_note_stays_deleted(model):
    _, asked = model
    _say("c1")
    chat_notes.write("c1", "default", "default")
    chat_notes.delete(chat_notes.notes("c1")[0]["id"])
    chat_notes.write("c1", "default", "default")
    assert len(asked) == 1 and _texts("c1") == ["Budget is 40,000 rupees"]

    _say("c1", "actually make it five friends and we want a villa near the beach")
    chat_notes.write("c1", "default", "default")
    assert "goa in december" not in asked[1][0] and "Budget is 40,000 rupees" in asked[1][0]
    assert _texts("c1") == ["Budget is 40,000 rupees", "Trip is 12-15 December"]


@pytest.mark.parametrize("first, text", [("hi there", '["Said hi"]'), (
    "help me plan a trip to goa in december with friends", "not json")])
def test_small_talk_and_a_broken_reply_add_nothing(model, first, text):
    model[0].text = text
    _say("c1", first)
    assert chat_notes.write("c1", "default", "default") == []
    assert _texts("c1") == []


def test_a_chat_never_holds_more_than_the_cap(model, monkeypatch):
    monkeypatch.setattr(chat_notes, "MAX_NOTES", 1)
    _say("c1")
    chat_notes.write("c1", "default", "default")
    assert _texts("c1") == ["Trip is 12-15 December"]
    with pytest.raises(chat_notes.NoteError, match="Delete one first"):
        chat_notes.add("c1", "Leaving from Ahmedabad")


def test_the_notes_are_in_the_turn_prompt_not_the_stable_one(model, monkeypatch):
    import orchestrator
    _say("c1")
    chat_notes.add("c1", "Budget is 40,000 rupees")
    fake, _ = quiet_turn(monkeypatch, "Sure.")
    memory = ShortTermMemory()
    memory.session["chat"] = "c1"
    orchestrator.handle_turn("what about hotels", memory)
    systems = [m["content"] for m in fake.seen[0] if m["role"] == "system"]
    assert "Budget is 40,000 rupees" not in systems[0] and "Budget is 40,000 rupees" in systems[-1]


def test_a_deleted_chat_takes_its_notes(model):
    _say("c1")
    chat_notes.add("c1", "Budget is 40,000 rupees")
    storage.delete_conversation("c1")
    assert _texts("c1") == []
    with pytest.raises(chat_notes.NoteError, match="That chat is gone"):
        chat_notes.add("c1", "Budget is 40,000 rupees")


def test_the_sidebar_adds_edits_deletes_and_keeps_notes(client, monkeypatch):
    monkeypatch.setattr(long_term, "_embed", lambda text: [1.0, 0.0, 0.0])
    _say("c1")
    nid = client.post("/conversations/c1/notes", json={"text": "  Budget is   40k "}).json()["note"]["id"]
    assert client.get("/conversations/c1/notes").json()["notes"][0]["text"] == "Budget is 40k"
    assert client.patch(f"/notes/{nid}", json={"text": "Budget is 50k"}).json()["note"]["text"] == "Budget is 50k"
    assert client.patch(f"/notes/{nid}", json={"text": " "}).status_code == 400
    assert client.post("/conversations/c1/notes", json={"text": ""}).status_code == 400

    assert client.post(f"/notes/{nid}/keep").status_code == 200
    assert long_term.all_memories()[0]["text"] == "Budget is 50k"
    assert client.post(f"/notes/{nid}/keep").status_code == 409

    client.delete(f"/notes/{nid}")
    assert client.get("/conversations/c1/notes").json()["notes"] == []
    assert client.post(f"/notes/{nid}/keep").status_code == 404
