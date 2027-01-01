"""Study: a researcher - the same model, its own prompt, only the web tools and
none of the chat - looks a topic up first, and Shadow gets only its notes, so
the pages it read never fill the chat's context."""
import json

import model
import orchestrator
import settings
import study
from memory.short_term import ShortTermMemory
from orchestrator import handle_turn
from tests.helpers import call, quiet_turn, system_text, checked

PAGE = "Laya is a small router model. " * 200
BRIEF = "Topics: Laya, shape-shifting UI\n\nLaya picks adapters for a message (laya.example)."


def route(monkeypatch, adapters):
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": adapters, "method": "test", "probabilities": None, "ms": 0})


def fake_web(monkeypatch):
    real = model.call_tool
    monkeypatch.setattr(model, "call_tool", lambda name, args: (
        "1. Laya - laya.example" if name == "web_search" else PAGE if name == "fetch_url" else real(name, args)))


RESEARCH = ([call("web_search", {"queries": ["laya router", "shape shifting ui"]})],
            [call("fetch_url", {"urls": ["https://laya.example"]})],
            BRIEF)


def test_shadow_gets_the_notes_and_never_the_pages(monkeypatch):
    route(monkeypatch, ["coding"])
    fake_web(monkeypatch)
    fake, _ = quiet_turn(monkeypatch, *RESEARCH, "Here's the page, built the way Laya works.")
    memory = ShortTermMemory()
    memory.add("user", "my secret plans for the weekend")
    memory.add("assistant", "Noted, the cabin trip.")
    memory.add("user", "use plain javascript")
    memory.add("assistant", "Sure.")
    result = handle_turn("study about laya and make me a shape shift ui page", memory)

    researcher = fake.seen[0]
    assert fake.tools[0] == ["web_search", "fetch_url"]
    assert len(researcher) == 2 and "use plain javascript" in researcher[1]["content"]
    assert not any("secret plans" in m["content"] or "cabin" in m["content"] for m in researcher)
    shadow = fake.seen[3]
    assert not any(PAGE[:60] in m["content"] for m in shadow)
    assert shadow[-1]["role"] == "tool" and BRIEF in shadow[-1]["content"]
    assert study.NOTE_NOW in system_text(shadow)
    assert "write_file" in fake.tools[3]
    tools = {t["name"]: t for t in result["tools"]}
    assert tools["study"]["args"] == {"topics": "Laya, shape-shifting UI", "pages": ["https://laya.example"]}
    assert result["reply"].startswith("Here's the page")


def test_the_notes_come_back_on_later_turns_and_after_a_restart(client, monkeypatch):
    fake_web(monkeypatch)
    fake, _ = quiet_turn(monkeypatch, *RESEARCH, "Laya routes messages.", "Sure.", "Sure.")

    def send(text, **extra):
        r = client.post("/chat/stream", json={"conversation_id": "c1", "message": text, **extra})
        assert r.status_code == 200, r.text

    send("what is laya", study=True)
    send("and how fast is it?")
    client.post("/reset/c1")
    send("does it run offline?")
    for request in fake.seen[4:]:
        roles = [m["role"] for m in request]
        notes = next(i for i, m in enumerate(request) if m["role"] == "tool" and BRIEF in m["content"])
        assert roles[notes + 1] == "system" and request[notes + 1]["content"].endswith(study.NOTE_EARLIER)
        assert study.NOTE_NOW not in system_text(request)


def test_notes_written_without_searching_are_thrown_away(monkeypatch):
    route(monkeypatch, [])
    fake, _ = quiet_turn(monkeypatch, "Topics: Laya\n\nLaya is a famous painter.", "I couldn't look it up.")
    result = handle_turn("study up on laya", ShortTermMemory())
    assert "study" not in [t["name"] for t in result["tools"]]
    assert "couldn't find anything" in system_text(fake.seen[-1])
    assert "famous painter" not in json.dumps(fake.seen[-1])


def test_offline_it_says_so_and_never_asks_the_researcher(monkeypatch):
    route(monkeypatch, [])
    settings.update_settings({"offline": True})
    fake, _ = quiet_turn(monkeypatch, "I can't study while offline.")
    handle_turn("what's new in python", ShortTermMemory(), study_first=True)
    assert len(fake.seen) == 1 and "offline mode is on" in system_text(fake.seen[0])


def test_only_asking_to_study_starts_one():
    assert study.asked("study about laya and make me a page")
    assert study.asked("Can you study up on CRDTs")
    assert not study.asked("make me a study plan for my exams")
    assert not study.asked("study plan for physics")


RESULTS = "1. Laya - a router\n   https://laya.example\n   Laya picks adapters."


def snippets_only(monkeypatch, page):
    route(monkeypatch, [])
    monkeypatch.setattr(model, "call_tool", lambda name, args: RESULTS)
    monkeypatch.setattr(study, "call_tool", checked(lambda name, args: page))
    return quiet_turn(monkeypatch, [call("web_search", {"queries": ["laya"]})],
                      "Topics: Laya\n\nLaya is a famous painter.", BRIEF, "Laya routes messages.")[0]


def test_notes_from_snippets_alone_are_written_again_from_the_top_page(monkeypatch):
    fake = snippets_only(monkeypatch, PAGE)
    result = handle_turn("study up on laya", ShortTermMemory())

    rewrite = fake.seen[2]
    assert fake.tools[2] == []
    assert any(PAGE[:60] in m["content"] for m in rewrite) and rewrite[-1]["content"] == study.WRITE_FROM_PAGES
    assert "famous painter" not in json.dumps(rewrite)
    notes = {t["name"]: t for t in result["tools"]}["study"]
    assert notes["result"].startswith(BRIEF) and notes["result"].endswith("Pages read:\n- https://laya.example")
    assert notes["args"]["pages"] == ["https://laya.example"]
    assert "famous painter" not in json.dumps(fake.seen[3])


def test_notes_are_thrown_away_when_no_page_will_load(monkeypatch):
    fake = snippets_only(monkeypatch, "Error fetching https://laya.example: the site answered HTTP 403.")
    result = handle_turn("study up on laya", ShortTermMemory())
    assert "study" not in [t["name"] for t in result["tools"]]
    assert "couldn't find anything" in system_text(fake.seen[-1])
    assert "famous painter" not in json.dumps(fake.seen[-1])


def test_only_pages_that_came_back_count_as_read():
    both = "Page https://a.example:\nGood page.\n\nPage https://b.example:\nError fetching https://b.example: timed out"
    assert study._loaded(["https://a.example", "https://b.example"], both) == ["https://a.example"]
    assert study._loaded(["https://a.example"], model.DENIED.format(name="fetch_url")) == []


def test_asking_for_deep_research_starts_one():
    assert study.asked("do deep research on phi-4 mini benchmarks")
    assert study.asked("deep research into local LLMs")
    assert not study.asked("what is deep research")
