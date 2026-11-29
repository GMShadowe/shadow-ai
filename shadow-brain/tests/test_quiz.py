import json

import pytest

from orchestrator import DISPLAY_NOTES
from router.classifier import display_tools
from tools import display
from tools.registry import call_tool

QUESTIONS = [
    {"question": "Capital of France?", "options": ["Paris", "Lyon", "Nice"], "answer": "Paris",
     "explain": "Paris has been the capital since 987."},
    {"question": "2 + 2?", "options": ["3", "4"], "answer": "B"},
]


@pytest.mark.parametrize("text, wanted", [
    ("quiz me on the french revolution", ["show_quiz"]),
    ("make 10 MCQs on photosynthesis", ["show_quiz"]),
    ("test me on chapter3.pdf", ["show_quiz"]),
    ("give me practice questions from https://example.com/notes", ["show_quiz", "fetch_url"]),
    ("run the tests", []),
    ("what's the latest test match score", []),
])
def test_a_quiz_is_granted_only_when_asked_for(text, wanted):
    assert display_tools(text) == wanted


def test_a_quiz_is_shown_and_its_answers_are_not_echoed():
    out = call_tool("show_quiz", {"title": "Basics", "questions": QUESTIONS})
    assert out.startswith('Shown: a quiz titled "Basics" with 2 questions')
    assert "Paris" not in out


def test_answers_are_read_as_option_text_or_letter():
    rows = display.quiz_questions(json.dumps(QUESTIONS))
    assert [r["answer"] for r in rows] == [0, 1]
    assert display.answer_index("paris ", ["Paris", "Lyon"]) == 0
    assert display.answer_index("c)", ["a", "b", "c"]) == 2


@pytest.mark.parametrize("answer", [1, "Marseille", "E", ""])
def test_an_answer_that_isnt_an_option_is_an_error_the_model_can_fix(answer):
    out = call_tool("show_quiz", {"title": "x", "questions": [
        {"question": "Capital?", "options": ["Paris", "Lyon"], "answer": answer}]})
    assert out.startswith("Error:") and "exact text of one of its options" in out


@pytest.mark.parametrize("question, problem", [
    ({"question": "Q?", "options": ["only one"], "answer": "only one"}, "at least 2 options"),
    ({"question": "Q?", "options": ["a", "A"], "answer": "a"}, "same option twice"),
    ({"question": "", "options": ["a", "b"], "answer": "a"}, "no question text"),
])
def test_a_broken_question_says_which_and_why(question, problem):
    out = call_tool("show_quiz", {"title": "x", "questions": [QUESTIONS[0], question]})
    assert out.startswith("Error: question 2") and problem in out


def test_the_note_keeps_questions_grounded_and_out_of_the_reply():
    note = DISPLAY_NOTES["show_quiz"]
    assert "read it first" in note and "never write the questions or answers" in note


def _quiz_reply(storage):
    storage.ensure_conversation("c1", "quiz me")
    storage.add_message("c1", "user", "quiz me")
    return storage.add_message("c1", "assistant", "Ready.", {"tools": [
        {"name": "web_search", "args": {}, "result": "x"},
        {"name": "show_quiz", "args": {"title": "Basics", "questions": QUESTIONS}, "result": "Shown"}]})


def test_picked_answers_are_kept_on_the_reply(client):
    import storage
    mid = _quiz_reply(storage)
    r = client.post(f"/messages/{mid}/quiz", json={"index": 1, "answers": [0, None]})
    assert r.status_code == 200
    assert storage.get_message(mid)["meta"]["quiz"] == {"1": [0, None]}


@pytest.mark.parametrize("body", [
    {"index": 0, "answers": [0]},
    {"index": 5, "answers": [0]},
    {"index": 1, "answers": [0, 2]},
    {"index": 1, "answers": [0, 1, 0]},
])
def test_answers_that_dont_fit_the_quiz_are_refused(client, body):
    import storage
    mid = _quiz_reply(storage)
    assert client.post(f"/messages/{mid}/quiz", json=body).status_code == 400
    assert "quiz" not in storage.get_message(mid)["meta"]
