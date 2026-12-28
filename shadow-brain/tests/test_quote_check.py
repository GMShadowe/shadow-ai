"""A detail Shadow says the user gave has to be in what they said ("until 10 pm" was made up)."""
import pytest

import model
import quote_check
from providers import Chunk, Msg

KNOWN = "i only get like 3 hours a day. remind me at 7 in the evening. bill was 2840. On Sunday 27 December 2026 the user said"


@pytest.mark.parametrize("reply, invented", [
    ("You said you'd study until 10 pm.", ["10 pm"]),
    ("You told me the bill was 2,840.", []),
    ("You wanted a reminder at 7 pm.", []),
    ("You said 3 hours a day on Sunday 27 December.", []),
    ("You planned it for Friday, and paid 900.", ["900", "Friday"]),
    ("You mentioned it on 5 January.", ["5", "January"]),
    ("Boil it for 9 minutes.", []),
    ("You asked for a script:\n```\nx = 4471\n```", []),
    ("You may like it.", []),
])
def test_details_nobody_gave_are_found(reply, invented):
    assert quote_check.made_up(reply, KNOWN) == invented


def play(monkeypatch, *replies, known="3 hours a day"):
    queue, asked = list(replies), []

    def fake(name, messages, schemas, temperature, provider=None, think=False):
        asked.append(messages[-1]["content"])
        return iter([Chunk(Msg(content=queue.pop(0)))])

    monkeypatch.setattr(model, "_chat_stream", fake)
    session = {} if known is None else {"known": known}
    events = list(model.stream_model([{"role": "user", "content": "what time did i say i study"}], [], max_steps=6, session=session))
    return events[-1]["text"], asked


def test_a_made_up_detail_is_sent_back_once(monkeypatch):
    final, asked = play(monkeypatch, "You said until 10 pm.", "You never told me a time, only 3 hours a day.")
    assert final.startswith("You never told me") and "10 pm" in asked[1]
    assert play(monkeypatch, "You said until 10 pm.", "You said until 10 pm.")[0] == "You said until 10 pm."


def test_a_true_detail_and_a_turn_without_memory_are_left_alone(monkeypatch):
    assert len(play(monkeypatch, "You said 3 hours a day.")[1]) == 1
    assert len(play(monkeypatch, "You said until 10 pm.", known=None)[1]) == 1
