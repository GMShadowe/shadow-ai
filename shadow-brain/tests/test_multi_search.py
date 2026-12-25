"""The college question took 11 steps, one search or page at a time. Several
searches, or several pages, now go in one call and run at the same time."""
import time

import pytest

import tools.web as web


@pytest.fixture(autouse=True)
def no_stagger(monkeypatch):
    monkeypatch.setattr(web, "STAGGER", 0)


def test_several_queries_run_together(monkeypatch):
    monkeypatch.setattr(web, "offline", lambda: False)

    def slow(query):
        time.sleep(0.3)
        return f"1. About {query}\n   https://example.com/{query}\n   snippet"

    monkeypatch.setattr(web, "_search_one", slow)
    started = time.time()
    out = web.web_search(queries=["colleges", "fees", "rate"])
    assert time.time() - started < 0.6
    assert out.index('Results for "colleges":') < out.index('Results for "fees":') < out.index('Results for "rate":')


def test_every_shape_the_model_sends_works(monkeypatch):
    monkeypatch.setattr(web, "offline", lambda: False)
    seen = []
    monkeypatch.setattr(web, "_search_one", lambda q: seen.append(q) or "1. x\n   https://e.com\n   y")
    web.web_search(query="rust latest")
    web.web_search(queries='["a", "b"]')
    web.web_search(queries=["c", "c", " ", "d", "e", "f", "g"])
    assert seen[0] == "rust latest" and sorted(seen[1:3]) == ["a", "b"]
    assert sorted(seen[3:]) == ["c", "d", "e", "f"]
    assert web.web_search(queries=[]).startswith("Error")


def test_several_pages_are_read_together_and_cut_shorter(monkeypatch):
    monkeypatch.setattr(web, "offline", lambda: False)
    limits = []
    monkeypatch.setattr(web, "_fetch_one", lambda url, limit: limits.append(limit) or f"text of {url}")
    out = web.fetch_url(urls=["https://a.example", "https://b.example"])
    assert "Page https://a.example:\ntext of https://a.example" in out
    assert limits == [web.MAX_PAGE_TEXT * 2 // 3] * 2
    assert web.fetch_url(url="https://a.example") == "text of https://a.example"
