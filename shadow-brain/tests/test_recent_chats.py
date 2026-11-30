"""Short-term memory: a few sentences about the last chats, written locally
once a chat is quiet, shown to new chats, never edited, removable."""
import time

import pytest

import storage
from assistants import active_id, update_profile
from memory import recent
from memory.short_term import ShortTermMemory
from tests.helpers import quiet_turn, system_text


class Reply:
    def __init__(self, text):
        self.message = type("M", (), {"content": text})


@pytest.fixture
def model(monkeypatch):
    asked = []

    def fake(model, messages, **kwargs):
        asked.append((model, messages[0]["content"]))
        return Reply(fake.text)

    fake.text = "The user was planning a Goa trip for 12-15 December and still has to book a hotel."
    monkeypatch.setattr(recent.providers, "ollama_chat", fake)
    storage.init()
    return fake, asked


def _summaries(asked):
    return [a for a in asked if "Notes already kept" not in a[1]]


def _chat(cid, first="help me plan a trip to goa in december with friends"):
    storage.ensure_conversation(cid, first)
    storage.add_message(cid, "user", first)
    storage.add_message(cid, "assistant", "Sure, here's a plan.")


def test_a_quiet_chat_is_summarised_by_the_local_model(model):
    fake, asked = model
    _chat("c1")
    item = recent.summarise("c1", active_id(), "default")
    assert item["summary"].startswith("The user was planning a Goa trip")
    assert asked[0][0] == "qwen3.5:4b" and "goa in december" in asked[0][1]
    assert recent.load(active_id())[0]["chat"] == "c1"


def test_a_byok_chat_is_summarised_on_this_computer(model, monkeypatch):
    _, asked = model
    monkeypatch.setattr(recent, "load_tier_config", lambda tier=None: (
        {"kind": "byok", "base_model": "gpt-x"} if tier == "byok:x" else {"base_model": "qwen3.5:4b"}))
    _chat("c1")
    recent.summarise("c1", active_id(), "byok:x")
    assert asked[0][0] == "qwen3.5:4b"


@pytest.mark.parametrize("first, text", [("hi", "The user said hi."), (
    "hey how are you doing today my friend", "NOTHING")])
def test_small_talk_is_not_kept(model, first, text):
    fake, _ = model
    fake.text = text
    _chat("c1", first)
    assert recent.summarise("c1", active_id(), "default") is None
    assert recent.load(active_id()) == []


def test_a_new_chat_hears_about_the_last_two_others(model):
    aid = active_id()
    for cid in ("c1", "c2", "c3"):
        _chat(cid)
        recent.summarise(cid, aid, "default")
    assert [i["chat"] for i in recent.for_chat(aid, None)] == ["c3", "c2"]
    assert [i["chat"] for i in recent.for_chat(aid, "c3")] == ["c2", "c1"]


def test_the_summaries_are_read_once_per_chat(model, monkeypatch):
    import orchestrator
    aid = active_id()
    _chat("c1")
    recent.summarise("c1", aid, "default")
    fake, _ = quiet_turn(monkeypatch, "Sure.", "Sure.")
    memory = ShortTermMemory()
    memory.session["chat"] = "c2"
    orchestrator.handle_turn("what should i pack", memory)
    assert "Goa trip" in system_text(fake.seen[0])

    model[0].text = "The user was fixing a login bug."
    _chat("c3")
    recent.summarise("c3", aid, "default")
    orchestrator.handle_turn("and for the beach?", memory)
    assert fake.seen[1][0] == fake.seen[0][0]


def test_turning_it_off_forgets_the_summaries(model, client):
    _chat("c1")
    recent.summarise("c1", active_id(), "default")
    assert client.get("/memory/recent").json()["chats"]
    client.put("/settings", json={"recent_chats": False})
    assert recent.load(active_id()) == []
    assert client.get("/memory/recent").json() == {"on": False, "chats": []}
    assert recent.summarise("c1", active_id(), "default") is None


def test_a_deleted_chat_takes_its_summary_with_it(model, client):
    _chat("c1")
    recent.summarise("c1", active_id(), "default")
    client.delete("/conversations/c1")
    assert recent.load(active_id()) == []


def test_a_chat_deleted_while_it_was_summarised_is_not_kept(model, monkeypatch):
    fake, _ = model
    _chat("c1")

    def delete_first(model, messages, **kwargs):
        storage.delete_conversation("c1")
        return Reply(fake.text)

    monkeypatch.setattr(recent.providers, "ollama_chat", delete_first)
    assert recent.summarise("c1", active_id(), "default") is None
    assert recent.load(active_id()) == []


def test_the_summary_waits_for_the_chat_to_go_quiet(model):
    _, asked = model
    _chat("c1")
    recent.later("c1", active_id(), "default", quiet=0.05)
    recent.later("c1", active_id(), "default", quiet=0.05)
    time.sleep(0.2)
    recent.settle()
    assert len(_summaries(asked)) == 1


def test_off_means_no_summary_but_the_chat_still_gets_its_notes(model):
    update_profile({"recent_chats": False})
    _chat("c1")
    recent.later("c1", active_id(), "default", quiet=0.01)
    time.sleep(0.05)
    recent.settle()
    assert _summaries(model[1]) == [] and len(model[1]) == 1
