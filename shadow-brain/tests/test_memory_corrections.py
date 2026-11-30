"""A fact that corrects an older one replaces it, instead of both being kept:
"Moved to Pune" and "Lives in Ahmedabad" can't both be true."""
import pytest

from memory import extract, long_term, saver

VECTORS = {
    "Lives in Ahmedabad": [1.0, 0.0, 0.0],
    "Moved to Pune": [0.7, 0.71, 0.0],
    "Likes filter coffee": [0.0, 0.0, 1.0],
    "Has a dog named Bruno": [0.75, 0.0, 0.66],
}


class Reply:
    def __init__(self, text):
        self.message = type("M", (), {"content": text})


@pytest.fixture
def memory(monkeypatch):
    monkeypatch.setattr(long_term, "_embed", lambda text: VECTORS.get(text, [0.0, 1.0, 0.0]))
    long_term.init()
    asked = []

    def judge(model, messages, **kwargs):
        asked.append(messages[0]["content"])
        return Reply(judge.text)

    judge.text = "[1]"
    monkeypatch.setattr(extract.providers, "ollama_chat", judge)
    return judge, asked


def _texts():
    return {m["text"]: m["core"] for m in long_term.all_memories()}


def test_a_correction_replaces_the_old_fact_and_keeps_its_pin(memory):
    long_term.add("Lives in Ahmedabad", core=True)
    long_term.add("Likes filter coffee")
    assert saver._save(extract.Fact("Moved to Pune"), "asked", "default", "default")
    assert _texts() == {"Moved to Pune": True, "Likes filter coffee": False}


def test_a_related_fact_the_model_keeps_stays(memory):
    judge, asked = memory
    judge.text = "[]"
    long_term.add("Lives in Ahmedabad")
    saver._save(extract.Fact("Has a dog named Bruno"), "auto", "default", "default")
    assert set(_texts()) == {"Lives in Ahmedabad", "Has a dog named Bruno"}
    assert '1. Lives in Ahmedabad' in asked[0]


def test_unrelated_facts_never_reach_the_model(memory):
    _, asked = memory
    long_term.add("Likes filter coffee")
    saver._save(extract.Fact("Moved to Pune"), "auto", "default", "default")
    assert asked == [] and len(_texts()) == 2


@pytest.mark.parametrize("reply", ["[7]", "[true]", "not json"])
def test_a_wrong_answer_from_the_model_deletes_nothing(memory, reply):
    memory[0].text = reply
    long_term.add("Lives in Ahmedabad")
    saver._save(extract.Fact("Moved to Pune"), "auto", "default", "default")
    assert set(_texts()) == {"Lives in Ahmedabad", "Moved to Pune"}


def test_the_old_fact_comes_back_if_the_new_one_cant_be_saved(memory, monkeypatch):
    long_term.add("Lives in Ahmedabad", core=True)
    real_add = long_term.add
    monkeypatch.setattr(long_term, "add", lambda text, **kw: False if text == "Moved to Pune" else real_add(text, **kw))
    assert saver._save(extract.Fact("Moved to Pune"), "auto", "default", "default") is False
    assert _texts() == {"Lives in Ahmedabad": True}
