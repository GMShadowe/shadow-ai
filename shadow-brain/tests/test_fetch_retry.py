"""Three of seven college pages answered 403 to Shadow's own agent, and which
agent a site refuses changes by the minute."""
import types

import netguard
import tools.web as web


def test_a_refusal_is_tried_once_as_a_browser(monkeypatch):
    seen = []

    def request(method, url, headers, max_bytes, timeout):
        seen.append(headers["User-Agent"])
        status = 403 if len(seen) == 1 else 200
        return types.SimpleNamespace(status=status, text=lambda: "<title>Fees</title><main><p>£31,000</p></main>")

    monkeypatch.setattr(netguard, "request", request)
    monkeypatch.setattr(web, "offline", lambda: False)
    assert "£31,000" in web.fetch_url("https://example.com/fees")
    assert seen[0] == "Shadow/0.1" and "Mozilla" in seen[1]


def test_a_page_that_loads_is_fetched_once(monkeypatch):
    seen = []
    monkeypatch.setattr(netguard, "request", lambda *a, **k: seen.append(1) or types.SimpleNamespace(status=200, text=lambda: "<p>ok</p>"))
    monkeypatch.setattr(web, "offline", lambda: False)
    web.fetch_url("https://example.com")
    assert len(seen) == 1
