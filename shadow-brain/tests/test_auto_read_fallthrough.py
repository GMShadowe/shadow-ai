"""The automatic first read hit a 403 and the model was left with five
snippets; the next result is read instead."""
from memory.short_term import ShortTermMemory
from orchestrator import handle_turn
from tests.helpers import checked, quiet_turn

RESULTS = ("1. Colleges\n   https://blocked.example/a\n   snippet\n"
           "2. More colleges\n   https://slow.example/b\n   snippet\n"
           "3. A list\n   https://works.example/c\n   snippet\n"
           "4. Another\n   https://never.example/d\n   snippet")


def test_a_failed_read_moves_on_to_the_next_result(monkeypatch):
    import orchestrator
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": ["research"], "method": "test", "probabilities": None, "ms": 0})
    calls = []

    def tool(name, args):
        calls.append((name, (args.get("urls") or args.get("queries"))[0]))
        if name == "web_search":
            return RESULTS
        if "blocked" in args["urls"][0]:
            return "Error fetching https://blocked.example/a: the site answered HTTP 403."
        if "slow" in args["urls"][0]:
            return "Error fetching https://slow.example/b: The read operation timed out"
        return "LDCE: ₹6,000 a year"

    monkeypatch.setattr(orchestrator, "call_tool", checked(tool))
    fake, _ = quiet_turn(monkeypatch, "Here they are.")
    handle_turn("what are the fees at it colleges in ahmedabad", ShortTermMemory())

    assert [c[1] for c in calls if c[0] == "fetch_url"] == [
        "https://blocked.example/a", "https://slow.example/b", "https://works.example/c"]
    assert fake.seen[0][-1]["content"] == "LDCE: ₹6,000 a year"
