"""Mail on a real turn: the phrases route to it, an email read on a turn makes
tools that change things ask, and a model that sends the conversation out
never gets the mail tools."""
import orchestrator
from memory.short_term import ShortTermMemory
from orchestrator import gate_for_web, handle_turn
from router.classifier import _explicit_routes
from tests.helpers import quiet_turn, system_text



def test_mail_phrases_route_to_mail():
    for text in ["any new emails from ldce?", "check my inbox", "draft a reply to the college",
                 "send an email to riya saying i'll be late", "did they reply to my application"]:
        assert "mail" in _explicit_routes(text), text
    assert "mail" not in _explicit_routes("what is a mail server")


def test_reading_mail_makes_changes_ask():
    ask = []
    moved = gate_for_web(["mail_search", "mail_read", "write_file", "run_command", "mail_send"], ask)
    assert set(moved) == {"write_file", "run_command", "mail_send"}


def test_a_byok_model_gets_no_mail_tools(monkeypatch):
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": ["mail"], "method": "test", "probabilities": None, "ms": 0})
    import custom
    tier = custom.add_byok("https://api.example.com/v1", "gpt-test", "sk-test")["id"]
    seen = []
    real_stream = orchestrator.stream_model

    def spy(messages, tool_names=None, *args, **kwargs):
        seen.append(list(tool_names or []))
        return real_stream(messages, tool_names, *args, **kwargs)

    monkeypatch.setattr(orchestrator, "stream_model", spy)
    fake, _ = quiet_turn(monkeypatch, "Your mail stays on this computer with this model.")
    handle_turn("check my inbox", ShortTermMemory(), tier=tier)
    assert not set(seen[0]) & {"mail_search", "mail_read", "mail_draft", "mail_send"}
    assert "the mail, calendar, notes and reminder tools are off" in system_text(fake.seen[0])
