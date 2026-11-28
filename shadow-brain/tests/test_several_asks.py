"""A message with several requests was searched as one sentence: "online
explore colleges for it in ahmedabad uk then compare them their benifits...".
The model writes those queries; a single question keeps the user's words."""
from memory.short_term import ShortTermMemory
from orchestrator import PLAN_SEARCHES, asks_for_several, handle_turn
from tests.helpers import quiet_turn, system_text

COLLEGES = ("help me explore colleges for IT in ahmedabad and uk, then compare them, their benifits "
            "and their prices, lastly give me exchange rate of euros and inr")


def test_several_requests_are_recognised():
    assert asks_for_several(COLLEGES)
    assert asks_for_several("what year did the eiffel tower open? and how tall is it in metres, and who built it?")
    assert not asks_for_several("what's the latest stable version of rust")
    assert not asks_for_several("explain what CRDTs are and link to martin kleppmann's site")


def test_the_model_plans_the_searches(monkeypatch):
    import orchestrator
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": ["research"], "method": "test", "probabilities": None, "ms": 0})
    calls = []
    monkeypatch.setattr(orchestrator, "call_tool", lambda name, args: calls.append(name) or "")
    fake, _ = quiet_turn(monkeypatch, "Let me look.")
    handle_turn(COLLEGES, ShortTermMemory())
    assert calls == []
    assert PLAN_SEARCHES.strip() in system_text(fake.seen[0])
