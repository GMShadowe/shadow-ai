""""what is inside ai.shdw.co.in? check it for me" went to the files adapter at
0.92: a bare domain looked like a file name. It searched the workspace for the
domain and said it couldn't visit sites. A named site is read from the web,
the page itself and not a search for its name."""
import pytest

from memory.short_term import ShortTermMemory
from orchestrator import handle_turn
from router import classifier
from router.classifier import named_sites
from tests.helpers import checked, quiet_turn


@pytest.mark.parametrize("text, sites", [
    ("what is inside ai.shdw.co.in? check it for me", ["https://ai.shdw.co.in"]),
    ("summarize https://example.com/a.html.", ["https://example.com/a.html"]),
    ("check google.com and github.io", ["https://google.com", "https://github.io"]),
    ("read notes.md", []),
    ("node.js vs deno", []),
    ("email me at a@b.com", []),
    ("e.g. use v1.2", []),
    ("fix app.py, it calls api.foo.com", []),
])
def test_sites_are_told_apart_from_files(text, sites):
    assert named_sites(text) == sites


def laya_says(monkeypatch, *adapters):
    monkeypatch.setattr(classifier, "router_in_use", lambda: "laya")
    import router.laya_router as laya
    probs = {a: 0.9 if a in adapters else 0.02 for a in ["chat", "coding", "files", "system", "research"]}
    monkeypatch.setattr(laya, "predict_routes", lambda text, previous=None: (probs, 1))


def test_a_named_site_goes_to_research_not_files(monkeypatch):
    laya_says(monkeypatch, "files")
    assert classifier.classify_detailed("what is inside ai.shdw.co.in? check it for me")["adapters"] == ["research"]


def test_building_something_with_a_site_stays_coding(monkeypatch):
    laya_says(monkeypatch, "coding")
    assert classifier.classify_detailed("write a scraper for news.ycombinator.com")["adapters"] == ["coding"]


def test_the_named_page_is_read_instead_of_searched_for(monkeypatch):
    import orchestrator
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": ["research"], "method": "test", "probabilities": None, "ms": 0})
    calls = []
    monkeypatch.setattr(orchestrator, "call_tool",
                        checked(lambda name, args: calls.append((name, args)) or "Own your data. Join the waitlist"))
    fake, _ = quiet_turn(monkeypatch, "It's Shadow's waitlist page.")
    handle_turn("what is inside ai.shdw.co.in? check it for me", ShortTermMemory())

    assert calls == [("fetch_url", {"urls": ["https://ai.shdw.co.in"]})]
    assert fake.seen[0][-1]["content"] == "Own your data. Join the waitlist"


def chat_after(reply: str) -> ShortTermMemory:
    memory = ShortTermMemory()
    memory.add("user", "explain this video")
    memory.add("assistant", reply)
    return memory


def read_in_turn(monkeypatch, text, memory):
    import orchestrator
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": ["research"], "method": "test", "probabilities": None, "ms": 0})
    calls = []
    monkeypatch.setattr(orchestrator, "call_tool",
                        checked(lambda name, args: calls.append((name, args)) or "Own your data. Join the waitlist"))
    quiet_turn(monkeypatch, "It's Shadow's waitlist page.")
    handle_turn(text, memory)
    return calls


def test_a_short_follow_up_naming_the_site_still_reads_it(monkeypatch):
    # "i meant ai.shdw.co.in" was searched instead, and the site said not to exist.
    calls = read_in_turn(monkeypatch, "i meant ai.shdw.co.in", chat_after("Two products are called Shadow."))
    assert calls == [("fetch_url", {"urls": ["https://ai.shdw.co.in"]})]


@pytest.mark.parametrize("text", ["fetch the website whats the website about", "lookup", "open the link"])
def test_pointing_at_the_site_reads_the_one_the_chat_named(monkeypatch, text):
    reply = "It's a demo of Shadow. Join the waitlist at ai.shdw.co.in."
    assert read_in_turn(monkeypatch, text, chat_after(reply)) == [("fetch_url", {"urls": ["https://ai.shdw.co.in"]})]


def test_pointing_at_the_site_goes_to_research_not_files(monkeypatch):
    laya_says(monkeypatch, "files")
    assert classifier.classify_detailed("fetch the website whats the website about")["adapters"] == ["research"]
    assert not classifier.refers_to_site("read the page component in app.tsx")
