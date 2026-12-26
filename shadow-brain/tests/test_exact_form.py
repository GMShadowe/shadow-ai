import pytest

import orchestrator
from memory.short_term import ShortTermMemory
from orchestrator import handle_turn
from router.classifier import display_tools, exact_form
from tests.helpers import quiet_turn, system_text


@pytest.mark.parametrize("text", [
    "list 4 fruits as a numbered list", "top 3 rivers, one per line, nothing else", "list the planets, comma separated",
    "give me exactly 5 names for a cat in a list", "list some uses of salt, each item must be under 5 words",
    "a list of verbs, don't use the word run",
])
def test_an_exact_form_is_written_out_not_put_on_a_card(text):
    assert exact_form(text) and "show_list" not in display_tools(text)


@pytest.mark.parametrize("text", [
    "make a list of tech brands", "top 5 languages", "what is json", "how exactly does a kettle work", "i said nothing to her"])
def test_an_ordinary_question_is_left_alone(text):
    assert not exact_form(text)


@pytest.mark.parametrize("adapters, told", [([], True), (["coding"], False)])
def test_the_model_is_told_to_keep_to_the_form(monkeypatch, adapters, told):
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": adapters, "method": "test", "probabilities": None, "ms": 0})
    fake, _ = quiet_turn(monkeypatch, "1. Dog")
    handle_turn("name animals in exactly 1 line", ShortTermMemory())
    assert ("Follow every one of those rules" in system_text(fake.seen[0])) is told
