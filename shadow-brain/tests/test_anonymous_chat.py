"""An anonymous chat saves nothing and neither reads nor writes memory, but
still remembers its own conversation until it is closed."""
import json

import storage
from memory import long_term, recent, saver
from tests.helpers import quiet_turn, system_text


def _send(client, text, cid="anon-1", anonymous=True):
    r = client.post("/chat/stream", json={"conversation_id": cid, "message": text, "anonymous": anonymous})
    assert r.status_code == 200, r.text
    return [json.loads(line[6:]) for line in r.text.splitlines() if line.startswith("data: ")]


def test_nothing_is_saved_and_memory_is_left_alone(client, monkeypatch):
    fake, saved = quiet_turn(monkeypatch, "I can't, this chat is anonymous.", "Sure.")
    monkeypatch.setattr(long_term, "core", lambda aid=None: ["Is called Ayaan"])
    searched, later = [], []
    monkeypatch.setattr(long_term, "search", lambda q, k=5, aid=None: searched.append(q) or ["Likes chai"])
    monkeypatch.setattr(recent, "later", lambda *a, **kw: later.append(a))
    monkeypatch.setattr(recent, "for_chat", lambda aid, cid: [{"title": "Goa", "summary": "Planning Goa."}])
    import orchestrator
    logged = []
    monkeypatch.setattr(orchestrator, "log_turn", lambda *a, **kw: logged.append(a))

    _send(client, "remember that my favourite colour is green")
    saver.settle()
    _send(client, "what's my name, do you remember?")

    prompt = system_text(fake.seen[0])
    assert "anonymous chat" in prompt
    assert "Is called Ayaan" not in prompt and "Planning Goa" not in prompt
    assert searched == [] and saved == [] and later == [] and logged == []
    assert "search_memory" not in fake.tools[1]
    assert storage.get_conversation("anon-1") is None
    assert client.get("/conversations").json() == []


def test_it_remembers_its_own_messages_until_closed(client, monkeypatch):
    fake, _ = quiet_turn(monkeypatch, "Hi Sam.", "Your name is Sam.", "I don't know.")
    _send(client, "hi, i'm sam")
    _send(client, "what's my name?")
    assert any("i'm sam" in m["content"] for m in fake.seen[1] if m["role"] == "user")

    client.post("/reset/anon-1")
    _send(client, "what's my name?")
    assert not any("i'm sam" in m["content"] for m in fake.seen[2] if m["role"] == "user")


def test_a_saved_chat_cant_turn_anonymous(client, monkeypatch):
    quiet_turn(monkeypatch, "Sure.")
    _send(client, "plan a trip", cid="saved-1", anonymous=False)
    r = client.post("/chat/stream", json={"conversation_id": "saved-1", "message": "hi", "anonymous": True})
    assert r.status_code == 400 and "anonymous" in r.json()["detail"]


def test_a_reply_finished_after_the_chat_was_closed_is_not_saved(client, monkeypatch):
    import server
    quiet_turn(monkeypatch, "Sure.")
    _send(client, "hi there")
    client.post("/reset/anon-1")
    server._save_reply("anon-1", {"reply": "late"}, server.assistants.active_id())
    server._turn_error("anon-1", RuntimeError("boom"), None, server.assistants.active_id())
    assert storage.get_conversation("anon-1") is None
    with storage._db() as conn:
        assert conn.execute("SELECT COUNT(*) FROM messages WHERE conversation_id = 'anon-1'").fetchone()[0] == 0
