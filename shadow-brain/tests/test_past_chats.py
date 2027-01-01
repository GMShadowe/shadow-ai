"""What the user said in any earlier chat is found by meaning: a friend talked about
for an hour was a stranger in the next chat but two."""
import pytest

import storage
from assistants import active_id, update_profile
from memory import past_chats, recent
from memory.short_term import ShortTermMemory
from tests.helpers import quiet_turn, system_text
from tools.registry import SESSION_KEY, call_tool

WORDS = ("birthday", "friend", "exam", "goa")


@pytest.fixture
def chats(monkeypatch):
    """Stand-in embeddings: one direction per word in WORDS."""
    seen = []

    def embed(texts, kind):
        seen.extend(texts)
        return [[float(w in t.lower()) for w in WORDS] for t in texts]

    monkeypatch.setattr(past_chats, "_embed", embed)
    storage.init()
    say("old", "i forgot my best friends birthday", "we talked on the phone for an hour")
    say("trip", "we are going to goa in december")
    return seen


def say(cid, *messages):
    storage.ensure_conversation(cid, messages[0])
    for text in messages:
        storage.add_message(cid, "user", text)
        storage.add_message(cid, "assistant", "A made up reply.")


def titles(query, cid=None, **more):
    return [f["title"] for f in past_chats.search(query, active_id(), cid, **more)]


def test_the_right_chat_is_found_with_what_was_said_around_it(chats):
    found = past_chats.search("when was my friends birthday", active_id())
    assert len(found) == 1 and found[0]["match"] == "i forgot my best friends birthday"
    assert found[0]["said"] == ["we talked on the phone for an hour"]
    assert "made up reply" not in past_chats.lines(found)


def test_this_chat_small_talk_and_other_subjects_find_nothing(chats):
    assert titles("when was my friends birthday", "old") == []
    assert titles("friend birthday") == [] and titles("how long is the exam") == []


def test_a_message_that_leans_on_the_one_before_uses_it(chats):
    assert titles("do you know who that is") == []
    assert titles("do you know who that is", previous="my friend had a birthday") == ["i forgot my best friends birthday"]


def test_the_same_question_asked_before_is_not_an_answer(chats):
    say("again", "when was my friends birthday")
    say("twice", "when was my friends birthday")
    say("other", "what day is my friends birthday on")
    say("other2", "what day is my friends birthday on")
    assert sorted(titles("When was my friends birthday?")) == ["i forgot my best friends birthday", "what day is my friends birthday on"]


def test_deleted_and_edited_messages_are_not_found(chats):
    aid = active_id()
    past_chats.index(aid)
    storage.delete_conversation("old")
    assert titles("when was my friends birthday") == []
    mid = storage.first_message_id("trip")
    storage.update_message(mid, content="we are going to the exam hall")
    assert titles("are we going to goa") == [] and titles("where is the exam hall") != []


def test_turning_it_off_deletes_it_and_finds_nothing(chats):
    aid = active_id()
    past_chats.index(aid)
    update_profile({"recent_chats": False})
    recent.forget(aid)
    with storage._db(aid) as conn:
        assert conn.execute("SELECT COUNT(*) FROM message_vectors").fetchone()[0] == 0
    assert titles("when was my friends birthday") == [] and past_chats.index(aid) == 0 and not past_chats.others(aid, None)


def test_text_from_another_app_is_not_what_the_user_said(chats):
    from selection import MARK
    say("sel", "what does this email mean please" + MARK + "my friend has a birthday")
    past_chats.index(active_id())
    assert not any("birthday" in t for t in chats if "email" in t)


def test_a_new_chat_is_told_and_a_model_that_sends_out_is_not(chats, monkeypatch):
    from orchestrator import handle_turn
    embed = past_chats._embed
    fake, _ = quiet_turn(monkeypatch, "Vihaan.")
    monkeypatch.setattr(past_chats, "_embed", embed)
    handle_turn("when was my friends birthday", ShortTermMemory())
    assert "i forgot my best friends birthday" in system_text(fake.seen[0])
    searched = []
    monkeypatch.setattr("orchestrator.classify_detailed", lambda *a, **k: {"adapters": ["research"], "method": "laya", "probabilities": None, "ms": 0})
    monkeypatch.setattr("orchestrator.call_tool", lambda name, args: searched.append(name) or "")
    handle_turn("when was my friends birthday", ShortTermMemory())
    assert "web_search" not in searched
    asked = {"query": "the user's friend and birthday"}
    local = {"aid": active_id(), "chat": None}
    assert "best friends birthday" in call_tool("search_memory", {**asked, SESSION_KEY: local})
    assert "best friends birthday" not in call_tool("search_memory", {**asked, SESSION_KEY: {**local, "sends_out": True}})


def test_a_rare_word_they_share_counts():
    said = ["rahul didnt eat"] + [f"i want to eat number {i}" for i in range(40)]
    scores = past_chats._shared_words("did rahul eat", said)
    assert scores[0] > 0 and not scores[1:].any()
