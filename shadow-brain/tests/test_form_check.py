import pytest

import orchestrator
from form_check import problems
from memory.short_term import ShortTermMemory
from orchestrator import handle_turn
from router.classifier import display_tools
from tests.helpers import quiet_turn

TIPS = "list exactly 3 ways to save water, numbered, each one 5 words or fewer, without using the word water. nothing else"
GOOD = "1. Fix dripping taps.\n2. Take **shorter** showers.\n3. Reuse washing-up rinse."


@pytest.mark.parametrize("question, answer, says", [
    (TIPS, GOOD, []),
    (TIPS, GOOD + "\n4. Skip baths.", ["4 items"]),
    (TIPS, GOOD.replace("Fix dripping taps.", "Fix every dripping tap in the house."), ["is 7 words"]),
    (TIPS, GOOD.replace("taps", "watering cans"), ['the word "water"']),
    (TIPS, "Here you go:\n" + GOOD, ["outside the list"]),
    ("explain tides in under 6 words", "The moon pulls on the sea.", ["the answer is 6 words"]),
    ("explain tides in exactly six words", "The moon pulls on the sea.", []),
    ("say hi, don't use the word 'hello'", "Hello there", ['"hello"']),
    ("a poem, don't use words like very", "I like it", []),
    ("exactly 2 points as bullets", "- One\n  - more on it\n- Two", []),
    ("a numbered list of exactly 2 commands", "```\n1. ls\n2. cd\n3. rm\n```", []),
    ("give me 5 bullet points, under 100 words", "- " + "word " * 40, []),
])
def test_what_can_be_counted_is(question, answer, says):
    found = problems(question, answer)
    assert len(found) == len(says) and all(s in f for s, f in zip(says, found)), found


def turn(monkeypatch, question, *replies):
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": [], "method": "test", "probabilities": None, "ms": 0})
    fake, _ = quiet_turn(monkeypatch, *replies)
    return handle_turn(question, ShortTermMemory())["reply"], fake.seen


def test_a_broken_rule_is_sent_back_with_the_line_that_broke_it(monkeypatch):
    bad = GOOD.replace("Fix dripping taps.", "Fix every dripping tap in the house.")
    reply, seen = turn(monkeypatch, TIPS, bad, GOOD)
    assert reply == GOOD and "Fix every dripping tap in the house." in seen[1][-1]["content"]


def test_it_gives_up_after_a_few_tries(monkeypatch):
    reply, seen = turn(monkeypatch, TIPS, *["1. No."] * 5)
    assert reply == "1. No." and len(seen) == 4


def test_an_ordinary_answer_is_not_checked(monkeypatch):
    _, seen = turn(monkeypatch, "how do i save water", "Fix taps.")
    assert len(seen) == 1


@pytest.mark.parametrize("text, wanted", [
    ("I bought 130 mugs at ₹84 each. 70% sold at ₹150, the rest at 40% off. What did I make?", True),
    ("we were 3 people on 2 bikes for 4 days", False), ("the shop at 12 MG road opens 9 to 5", False),
])
def test_a_sum_told_as_a_story_gets_the_calculator(text, wanted):
    assert ("calculate" in display_tools(text)) is wanted
