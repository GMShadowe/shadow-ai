from datetime import date

import pytest

import assistants
import review
import storage

DAY = date(2026, 12, 25)
QUESTIONS = [
    {"question": "Capital of France?", "options": ["Paris", "Lyon"], "answer": "Paris", "explain": "Since 987."},
    {"question": "2 + 2?", "options": ["3", "4"], "answer": "4"},
]


def kept(aid):
    return [q["question"] for q in review.load(aid)]


def test_right_answers_space_a_question_out_and_wrong_ones_start_over():
    aid = assistants.active_id()
    q = {"question": "2 + 2?", "options": ["3", "4"], "answer": 1, "explain": ""}
    review.missed(aid, "c1", [q], "", DAY)
    assert review.due(aid, DAY) == {"due": [], "waiting": 1}
    (ready,) = review.due(aid, date(2026, 12, 26))["due"]
    assert [review.answer(aid, ready["id"], a, DAY)["next"] for a in (1, 1, 0, 1, 1, 1, 1)] == [3, 7, 1, 3, 7, 16, None]
    assert review.load(aid) == []


@pytest.fixture
def quiz(client):
    storage.ensure_conversation("c1", "Quiz")
    mid = storage.add_message("c1", "assistant", "Ready.", {"tools": [
        {"name": "show_quiz", "args": {"title": "Basics", "source": "ch3.pdf", "questions": QUESTIONS}, "result": "Shown"}]})
    return lambda *answers: client.post(f"/messages/{mid}/quiz", json={"index": 0, "answers": list(answers)})


def test_only_a_newly_missed_question_is_kept(client, quiz):
    aid = assistants.active_id()
    assert quiz(0, None).status_code == 200
    assert kept(aid) == []
    quiz(0, 0)
    assert kept(aid) == ["2 + 2?"] and review.load(aid)[0]["source"] == "ch3.pdf"
    review.answer(aid, review.load(aid)[0]["id"], 1)
    quiz(0, 0)
    assert review.load(aid)[0]["step"] == 1


def test_the_questions_go_with_their_chat(client, quiz):
    quiz(1, 0)
    assert len(kept(assistants.active_id())) == 2
    client.delete("/conversations/c1")
    assert kept(assistants.active_id()) == []


def test_answering_and_removing_over_the_api(client, quiz):
    quiz(1, 0)
    first, second = review.load(assistants.active_id())
    assert client.get("/review").json() == {"due": [], "waiting": 2}
    assert client.post(f"/review/{first['id']}", json={"picked": 0}).json() == {"right": True, "next": 3}
    assert client.post(f"/review/{first['id']}", json={"picked": 9}).status_code == 400
    assert client.delete(f"/review/{second['id']}").json() == {"ok": True}
    assert client.post(f"/review/{second['id']}", json={"picked": 0}).status_code == 400
