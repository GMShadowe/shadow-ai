"""Core facts are in every prompt; the rest is searched only when asked for,
and both can be edited in Settings."""
import pytest

from memory import extract, long_term
from memory.short_term import ShortTermMemory
from tests.helpers import quiet_turn, system_text

VECTORS = {
    "Is called Ayaan": [1.0, 0.0, 0.0],
    "Lives in Ahmedabad": [0.0, 1.0, 0.0],
    "Likes filter coffee": [0.0, 0.0, 1.0],
    "Likes masala chai": [0.1, 0.0, 0.99],
    "coffee": [0.0, 0.0, 1.0],
}


@pytest.fixture
def memory(monkeypatch):
    monkeypatch.setattr(long_term, "_embed", lambda text: VECTORS.get(text, [0.5, 0.5, 0.5]))
    long_term.init()


def _id(text):
    return next(m["id"] for m in long_term.all_memories() if m["text"] == text)


def test_core_facts_are_never_searched_for(memory):
    long_term.add("Is called Ayaan", core=True)
    long_term.add("Likes filter coffee")
    assert long_term.core() == ["Is called Ayaan"]
    assert long_term.search("coffee") == ["Likes filter coffee"]


def test_core_is_capped_and_the_rest_is_kept_as_ordinary(memory, monkeypatch):
    monkeypatch.setattr(long_term, "MAX_CORE", 1)
    long_term.add("Is called Ayaan", core=True)
    long_term.add("Lives in Ahmedabad", core=True)
    assert long_term.core() == ["Is called Ayaan"]
    with pytest.raises(long_term.MemoryEditError, match="Unpin one first"):
        long_term.update(_id("Lives in Ahmedabad"), core=True)


def test_an_edit_is_embedded_again_so_it_is_found_by_what_it_says(memory):
    long_term.add("Likes filter coffee")
    edited = long_term.update(_id("Likes filter coffee"), text="Likes masala chai")
    assert edited["text"] == "Likes masala chai" and edited["core"] is False
    assert long_term.search("coffee") == ["Likes masala chai"]


def test_an_empty_edit_is_refused(memory):
    long_term.add("Likes filter coffee")
    with pytest.raises(long_term.MemoryEditError, match="Delete it instead"):
        long_term.update(_id("Likes filter coffee"), text="  ")


def test_an_older_memory_db_gains_the_core_column(memory):
    with long_term._db() as conn:
        conn.execute("DROP TABLE memories")
        conn.execute("CREATE TABLE memories (id TEXT PRIMARY KEY, text TEXT NOT NULL, embedding BLOB NOT NULL, "
                     "source TEXT NOT NULL, created_at TEXT NOT NULL)")
    long_term.init()
    assert long_term.add("Is called Ayaan", core=True)
    assert long_term.core() == ["Is called Ayaan"]


def test_extraction_reads_which_facts_are_core(monkeypatch):
    class Resp:
        class message:
            content = '[{"fact": "Is called Ayaan", "core": true}, {"fact": "Uses vim", "core": false}, "Likes tea"]'

    monkeypatch.setattr(extract.providers, "ollama_chat", lambda *a, **kw: Resp)
    facts = extract.extract_facts("remember I'm Ayaan and I use vim", "default")
    assert facts == ["Is called Ayaan", "Uses vim", "Likes tea"]
    assert [f.core for f in facts] == [True, False, False]


def test_core_facts_are_in_the_prompt_and_search_memory_is_offered(memory, monkeypatch):
    import orchestrator
    long_term.add("Is called Ayaan", core=True)
    long_term.add("Likes filter coffee")
    fake, _ = quiet_turn(monkeypatch, "Sure.")
    orchestrator.handle_turn("plan a dinner menu for friends", ShortTermMemory())
    text = system_text(fake.seen[0])
    assert "Is called Ayaan" in text
    assert "Likes filter coffee" not in text
    assert "search_memory" in fake.tools[0]


def test_search_memory_says_when_nothing_is_remembered(memory):
    from tools.registry import call_tool
    long_term.add("Likes filter coffee")
    assert "Likes filter coffee" in call_tool("search_memory", {"query": "coffee"})
    long_term.clear()
    assert "Say you don't know" in call_tool("search_memory", {"query": "coffee"})


def test_settings_can_edit_and_pin_a_memory(client, monkeypatch):
    monkeypatch.setattr(long_term, "_embed", lambda text: VECTORS.get(text, [0.5, 0.5, 0.5]))
    long_term.add("Likes filter coffee")
    mid = _id("Likes filter coffee")
    r = client.patch(f"/memory/{mid}", json={"text": "Likes masala chai", "core": True})
    assert r.status_code == 200 and r.json()["memory"]["core"] is True
    assert client.get("/memory").json()["memories"][0]["text"] == "Likes masala chai"
    assert client.patch(f"/memory/{mid}", json={"text": ""}).status_code == 400
    assert client.patch("/memory/nope", json={"core": True}).status_code == 400
