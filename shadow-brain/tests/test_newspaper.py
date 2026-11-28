"""The Daily 4B, built into Shadow: feeds gathered through netguard, a local
model as the editor, the paper made as a background task and kept with an
archive. Nothing here touches the network or a real model."""
import json
import types
from datetime import date, datetime

import pytest

import tasks
from newspaper import curate, feeds, images, paper

RSS = b"""<?xml version="1.0"?><rss xmlns:media="http://search.yahoo.com/mrss/"><channel>
<item><title>Rocket lands - BBC</title><link>https://example.com/a</link><source>BBC</source>
<description>&lt;p&gt;A rocket <b>landed</b>.&lt;/p&gt;</description><media:content url="https://img.example.com/a.jpg"/></item>
<item><title>Second</title><link>https://example.com/b</link><description>Text</description></item>
</channel></rss>"""
ATOM = b"""<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom">
<entry><title>Atom story</title><link href="https://example.com/c"/><summary>Short</summary></entry></feed>"""


def test_rss_and_atom_are_read():
    rss = feeds.parse_feed(RSS, "Feed", "world")
    assert rss[0] == {"title": "Rocket lands", "link": "https://example.com/a", "summary": "A rocket landed.",
                      "image": "https://img.example.com/a.jpg", "source": "BBC", "category": "world"}
    assert feeds.parse_feed(ATOM, "Blog", "tech")[0]["link"] == "https://example.com/c"
    assert feeds.parse_feed(b"<not xml", "Bad", "tech") == []


def test_gathering_skips_repeats_and_recent_stories(monkeypatch):
    monkeypatch.setattr(feeds, "fetch_feed", lambda url, source, category, limit: feeds.parse_feed(RSS, source, category))
    pool = feeds.gather("Ahmedabad", exclude={"https://example.com/b"})
    assert [s["link"] for s in pool] == ["https://example.com/a"]
    assert any("news.google.com" in url and "Ahmedabad" in url for url, _, _ in feeds.sources("Ahmedabad"))


POOL = [{"title": f"Story {i}", "link": f"https://example.com/{i}", "image": None, "source": "S",
         "category": "world" if i % 2 else "tech", "summary": "x" * 400} for i in range(6)]


def test_the_editor_keeps_only_real_picks(monkeypatch):
    answer = {"headline": "Big day", "digest": "A lot happened.",
              "articles": [{"index": 2, "summary": "Two.", "importance": "high"},
                           {"index": 2, "summary": "again", "importance": "low"},
                           {"index": 99, "summary": "made up", "importance": "low"},
                           {"index": 4, "summary": "Four.", "importance": "huge"}]}
    seen = {}

    def chat(model, messages, temperature=None, fmt=None):
        seen.update(model=model, fmt=fmt, prompt=messages[1]["content"])
        return types.SimpleNamespace(message=types.SimpleNamespace(content=json.dumps(answer)))

    monkeypatch.setattr(curate.providers, "ollama_chat", chat)
    out = curate.curate(POOL, "qwen3.5:4b")
    assert [a["title"] for a in out["articles"]] == ["Story 2", "Story 4"]
    assert out["articles"][1]["importance"] == "low"
    assert seen["fmt"] == curate.SCHEMA and "x" * 161 not in seen["prompt"]


def test_an_editor_that_picks_nothing_says_so(monkeypatch):
    monkeypatch.setattr(curate.providers, "ollama_chat", lambda *a, **k: types.SimpleNamespace(
        message=types.SimpleNamespace(content='{"headline": "", "digest": "", "articles": []}')))
    with pytest.raises(curate.EditorError, match="no stories"):
        curate.curate(POOL, "m")


def test_a_photo_from_the_page_head():
    html = '<head><meta property="og:image" content="/img/p.jpg"></head><body>'
    assert images.find_image(html, "https://news.example.com/a/b") == "https://news.example.com/img/p.jpg"
    assert images.find_image('<meta property="og:image" content="javascript:x">', "https://e.com") is None


def test_yesterdays_paper_moves_to_the_archive():
    first = paper.print_issue({"headline": "One", "digest": "", "articles": [{"link": "https://e.com/1"}]},
                              {"place": ""}, now=datetime(2026, 11, 27, 7))
    paper.print_issue({"headline": "Two", "digest": "", "articles": []}, {"place": ""}, now=datetime(2026, 11, 28, 7))
    assert paper.archive() == ["2026-11-28", "2026-11-27"]
    assert paper.issue("2026-11-27")["headline"] == first["headline"]
    assert paper.recent_links(today=date(2026, 11, 28)) == {"https://e.com/1"}
    assert paper.issue("../../etc/passwd") is None


def test_making_a_paper_is_a_task(monkeypatch):
    monkeypatch.setattr(paper, "_make", lambda log, cancelled, profile: log.append("done") or {"date": "x"})
    monkeypatch.setattr("tools.state.offline", lambda: False)
    tid, said = paper.start("c1", {"name": "Shadow"})
    for _ in range(100):
        if tasks.get(tid)["status"] != "running":
            break
        import time
        time.sleep(0.02)
    assert tasks.get(tid)["status"] == "exited" and "tray" in said
    assert [t["id"] for t in tasks.for_chat("c1")] == [tid]


def test_offline_makes_no_paper(monkeypatch):
    monkeypatch.setattr("tools.state.offline", lambda: True)
    tid, said = paper.start("c1", {})
    assert tid is None and "Offline mode" in said


def test_the_chat_command_starts_it_without_a_model_turn(client, monkeypatch):
    started = []
    monkeypatch.setattr(paper, "start", lambda chat, profile: started.append(chat) or ("t9", "Making today's paper."))
    r = client.post("/chat/stream", json={"conversation_id": "c1", "message": "!newspaper"})
    assert r.status_code == 200 and "Making today's paper." in r.text
    assert started == ["c1"]
