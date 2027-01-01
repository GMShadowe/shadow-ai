"""What people really wrote in the 27 December test chats, and what Shadow should take it for."""
from datetime import date

import pytest

import talk
from assistants import active_id
from memory import long_term, recent, saver
from model import claims_action
from router import classifier
from tests.helpers import quiet_turn, system_text
from tools import tables
from tools.dates import read_date


@pytest.mark.parametrize("text, leans", [
    ("which of those actually matters tho", True), ("why that one", True), ("is it good for gaming", True),
    ("bro what was that laws of thought thing, i meant which of the nvidia news matters", True),
    ("whats the news on nvidia", False), ("best phone under 30k rn", False), ("is the rtx 3060 still worth buying", False)])
def test_follow_ups_lean_on_the_chat(text, leans):
    assert talk.leans_on_chat(text) is leans


@pytest.mark.parametrize("text, personal", [
    ("hey, u there? had kind of a bad day", True), ("i cant sleep", True),
    ("my best friend hasnt talked to me properly in like 2 weeks", True), ("im kinda nervous about launching tbh", True),
    ("you keep saying what i did wrong lol. i feel bad already", True), ("everyone thinks its dumb", True),
    ("i just feel like im losing everyone since i started working on this project", True),
    ("some days i dont even see the point of anything", True),
    ("kill the process on port 3000", False), ("fix the bad request error", False), ("what's the point of a base case", False),
    ("the server died, restart it", False), ("explain hard drives", False)])
def test_personal_messages(text, personal):
    assert talk.shares_feelings(text) is personal


@pytest.mark.parametrize("text, low", [
    ("some days i dont even see the point of anything", True), ("i dont want to be here anymore", True), ("i want to die", True),
    ("whats the point of recursion", False), ("i dont see the point of tests", False), ("no not like that lol im safe", False),
    ("this bug makes me tired", False)])
def test_sounding_low(text, low):
    assert talk.sounds_low(text) is low


@pytest.mark.parametrize("text, name", [
    ("im good, kinda tired. im ayaan btw, been coding all week", "Ayaan"), ("my name is Riya", "Riya"), ("hey im kabir", "Kabir"),
    ("call me Sam", "Sam"), ("im tired btw", None), ("hey im back", None), ("call me when its done", None),
    ("im going to sleep", None), ("my name is not important", None)])
def test_names_people_give(text, name):
    assert talk.introduces(text) == name


def test_a_name_is_kept_with_auto_memory_off(client, monkeypatch):
    kept = []
    monkeypatch.setattr(long_term, "close", lambda *a, **k: [])
    monkeypatch.setattr(long_term, "add", lambda text, source, aid, core: kept.append((str(text), core)) or True)
    saver.name("Ayaan", None, active_id()).result()
    assert kept == [("The user's name is Ayaan", True)]


@pytest.mark.parametrize("text, claims", [
    ("I'm sorry I made you feel worse.", False), ("I made a mistake there.", False), ("I've made things harder for you.", False),
    ("I made the file.", True), ("I've made a script for you.", True)])
def test_saying_sorry_is_not_a_claim_of_work(text, claims):
    assert claims_action(text) is claims


@pytest.mark.parametrize("text, top", [
    ("write a msg to the group asking for the money, dont make it awkward", "coding"),
    ("me and 3 friends went out, bill was 2840 and i paid 500 extra for the cab. how much does each owe me", "research")])
def test_messages_and_bills_need_no_web_or_file(text, top, monkeypatch):
    monkeypatch.setattr(classifier, "router_in_use", lambda: "laya")
    from router import laya_router
    monkeypatch.setattr(laya_router, "predict_routes", lambda *a: ({top: .9, "chat": .05, "system": .02}, 1))
    assert not {"research", "coding"} & set(classifier.classify_detailed(text)["adapters"])


def test_a_commit_message_is_still_code():
    assert not classifier.MESSAGE_RE.search("write a commit message for this")
    assert not classifier.MESSAGE_RE.search("write a message queue in python for the workers")


def test_new_years_eve_is_this_year():
    assert read_date("new year's eve", date(2026, 12, 27)) == date(2026, 12, 31)
    assert read_date("christmas", date(2026, 12, 27)) == date(2027, 12, 25)
    assert "date_math" in classifier.display_tools("and new years eve is a thursday no?")


def test_who_spent_the_most_points_at_a_group(client, monkeypatch):
    from config import get_workspace
    with open(f"{get_workspace()}/trip.csv", "w") as f:
        f.write("Date,Who,Amount\n2026-11-05,Rahul,10\n2026-11-05,Kabir,90\n2026-11-06,Rahul,20\n")
    session = {"asked": "how much did we spend in total and who spent the most"}
    from tools.registry import SESSION_KEY, call_tool
    out = call_tool("table_query", {"path": "trip.csv", "do": "sum", "column": "Amount", SESSION_KEY: session})
    assert "120" in out and "group_by = Who" in out


def test_a_chat_just_left_is_known_before_its_summary(client):
    import storage
    storage.init()
    storage.ensure_conversation("a", "hi")
    storage.add_message("a", "user", "my best friend is upset because i missed his birthday last week")
    recent.later("a", active_id(), None, quiet=60)
    try:
        assert "missed his birthday" in recent.for_chat(active_id(), "b")[0]["summary"]
        assert recent.for_chat(active_id(), "a") == []
    finally:
        recent.forget_chat(active_id(), "a")


def test_low_messages_get_only_the_safety_note(client, monkeypatch):
    from memory.short_term import ShortTermMemory
    from orchestrator import handle_turn
    fake, _ = quiet_turn(monkeypatch, "I'm glad you told me.", "Okay, I believe you.")
    memory = ShortTermMemory()
    handle_turn("some days i dont even see the point of anything", memory)
    handle_turn("no not like that lol im safe", memory)
    first, second = (system_text(m) for m in fake.seen[:2])
    assert talk.LOW_NOTE in first and talk.FEELING_NOTE not in first
    assert talk.AFTER_LOW_NOTE in second and talk.LOW_NOTE not in second


def test_workings_on_one_line_are_read_apart():
    from tools.calc import calculate
    assert "each = 1,071.67" in calculate("food = 2840 / 3, cab = 500 / 4, each = food + cab")


@pytest.mark.parametrize("text, route", [
    ("best phone under 30k rn", "research"), ("is the rtx 3060 still worth buying for running ai at home", "research"),
    ("theres a trip folder in the workspace, whats in it", "files"), ("whats in the trip folder", "files")])
def test_shopping_and_folders_dont_wait_on_the_router(text, route, monkeypatch):
    monkeypatch.setattr(classifier, "router_in_use", lambda: "keywords")
    monkeypatch.setattr(classifier, "classify_keywords", lambda t: None)
    assert route in classifier.classify_detailed(text)["adapters"]


def test_best_way_is_not_shopping():
    assert not classifier.SHOPPING_RE.search("best way to sort a list of 30 items")
