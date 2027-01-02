import json

import httpx
import pytest

import feedback_send
import netguard
import settings

GOOD = {"kind": "problem", "message": "It froze"}


@pytest.fixture
def wire(monkeypatch):
    sent = []

    def request(method, url, **kw):
        sent.append((method, url, json.loads(kw["body"]), kw))
        if isinstance(wire_answer[0], Exception):
            raise wire_answer[0]
        return netguard.Response(wire_answer[0], url)

    wire_answer = [200]
    monkeypatch.setattr(netguard, "request", request)
    sent_and_answer = type("Wire", (), {"sent": sent, "answer": wire_answer})
    return sent_and_answer


def test_only_what_the_form_showed_is_sent(client, wire):
    assert client.post("/feedback/send", json=GOOD).status_code == 200
    method, url, body, options = wire.sent[0]
    assert (method, url, body) == ("POST", "https://forms.shdw.co.in/feedback-ai", GOOD)
    assert options["follow"] is False


def test_the_request_the_form_shows_is_the_one_that_goes(client, monkeypatch):
    went = {}

    def answer(self, request, **kw):
        went.update(method=request.method, headers=dict(request.headers))
        return httpx.Response(201, request=request)

    monkeypatch.setattr(netguard, "check", lambda url: ("https", feedback_send.HOST, 443, "203.0.113.1"))
    monkeypatch.setattr(httpx.Client, "send", answer)
    shown = client.get("/feedback/details").json()["request"]
    assert client.post("/feedback/send", json=GOOD).status_code == 200
    went["headers"].pop("content-length")
    assert shown["url"] == feedback_send.URL and shown["method"] == went["method"]
    assert {k.lower(): v for k, v in shown["headers"].items()} == went["headers"]


def test_anything_the_form_does_not_know_is_refused(client, wire):
    assert client.post("/feedback/send", json={**GOOD, "chats": ["private"]}).status_code == 422
    assert client.post("/feedback/send", json={**GOOD, "message": ""}).status_code == 422
    assert not wire.sent


def test_offline_mode_sends_nothing(client, wire):
    settings.update_settings({"offline": True})
    answer = client.post("/feedback/send", json=GOOD)
    assert answer.status_code == 502 and "Offline mode" in answer.json()["detail"]
    assert not wire.sent


@pytest.mark.parametrize("answer", [530, 302, httpx.ConnectError("no route"), netguard.Blocked("no address")])
def test_feedback_that_did_not_arrive_is_never_called_sent(client, wire, answer):
    wire.answer[0] = answer
    reply = client.post("/feedback/send", json=GOOD)
    assert reply.status_code == 502 and "wasn't sent" in reply.json()["detail"]


def test_the_log_is_offered_without_the_home_folder(tmp_path, monkeypatch):
    log = tmp_path / "brain.log"
    monkeypatch.setenv("HOME", "/Users/someone")
    monkeypatch.setenv("USERPROFILE", "/Users/someone")
    (tmp_path / "brain.log.old").write_text("crashed in /Users/someone/x")
    log.write_text("fine now")
    monkeypatch.setattr(feedback_send, "LOG", str(log))
    text = feedback_send._log()
    assert "crashed in ~/x" in text and "fine now" in text and "someone" not in text


def test_an_endpoint_of_their_own_is_not_named():
    assert feedback_send._model("byok:my-company") == "one of their own"


def test_it_is_on_the_privacy_page(client):
    row = next(r for r in client.get("/privacy").json()["outbound"] if r["id"] == "feedback")
    assert row["host"] == "forms.shdw.co.in" and row["active"]
