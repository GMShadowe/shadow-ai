"""People: a name, a short brief and an email, per assistant. The email is
only for mailing them: the mail tools fill it in from the name, the model never
reads it back, and the approval card is the one place it shows."""
import json

import assistants
import orchestrator
from memory.short_term import ShortTermMemory
from orchestrator import CHANGES_THINGS, handle_turn
from router.classifier import _explicit_routes
from tests.helpers import quiet_turn, system_text
from tools import mail, people
from tools.registry import call_tool, preview

RIYA = "riya.shah@example.com"


def save_riya():
    return call_tool("people_save", {"name": "Riya Shah", "brief": "my sister, studies in Pune", "email": RIYA})


def test_a_person_is_saved_and_found_without_their_email():
    assert save_riya() == "Saved Riya Shah with their email."
    found = call_tool("people_find", {"query": "sister"})
    assert "Riya Shah: my sister, studies in Pune (email saved)" in found
    assert RIYA not in found


def test_saving_under_a_first_name_updates_that_person():
    save_riya()
    assert call_tool("people_save", {"name": "riya", "brief": "my sister, moved to Mumbai"}) == "Updated Riya Shah with their email."
    [riya] = people.load()
    assert riya["brief"] == "my sister, moved to Mumbai" and riya["email"] == RIYA


def test_two_people_with_one_first_name_need_the_full_name():
    save_riya()
    people.upsert({"name": "Riya Patel", "brief": "college friend"})
    assert "several saved people" in call_tool("people_save", {"name": "Riya", "brief": "x"})
    assert "Use the full name" in mail._recipients("Riya")


def test_a_bad_email_is_refused():
    assert call_tool("people_save", {"name": "Ana", "email": "not-an-address"}).startswith("Error:")
    assert people.load() == []


def test_mail_fills_in_a_saved_persons_address_and_tells_the_model_only_the_name(monkeypatch):
    save_riya()
    sent = []
    monkeypatch.setattr(mail.account, "configured", lambda: True)
    monkeypatch.setattr(mail.account, "account", lambda: {"address": "me@example.com"})

    class FakeSMTP:
        def send_message(self, message):
            sent.append(message)

        def quit(self):
            pass

    monkeypatch.setattr(mail.account, "smtp", lambda data: FakeSMTP())
    result = call_tool("mail_send", {"to": "Riya", "subject": "Trip", "body": "See you friday."})
    assert result == 'Sent to Riya Shah, subject "Trip".'
    assert RIYA in sent[0]["To"]
    assert RIYA in preview("mail_send", {"to": "Riya", "subject": "Trip", "body": "x"})


def test_an_unsaved_name_is_never_guessed_into_an_address():
    assert "isn't an email address or a saved person" in mail._recipients("Kabir")
    people.upsert({"name": "Kabir", "brief": "neighbour"})
    assert "saved without an email" in mail._recipients("Kabir")


def test_a_named_person_is_in_that_turns_instructions_without_their_email(monkeypatch):
    save_riya()
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": [], "method": "test", "probabilities": None, "ms": 0})
    fake, _ = quiet_turn(monkeypatch, "Sure.")
    handle_turn("what should I get riya for her birthday", ShortTermMemory())
    prompt = system_text(fake.seen[0])
    assert "Riya Shah: my sister, studies in Pune" in prompt and RIYA not in json.dumps(fake.seen[0])


def test_a_byok_turn_hears_nothing_about_people(monkeypatch):
    save_riya()
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": ["people"], "method": "test", "probabilities": None, "ms": 0})
    import custom
    tier = custom.add_byok("https://api.example.com/v1", "gpt-test", "sk-test")["id"]
    fake, _ = quiet_turn(monkeypatch, "Sure.")
    handle_turn("what should I get riya for her birthday", ShortTermMemory(), tier=tier)
    assert "Riya" not in system_text(fake.seen[0]) and "people_find" not in fake.tools[0]


def test_an_email_read_this_turn_cant_quietly_change_someone():
    assert "people_save" in CHANGES_THINGS


def test_telling_shadow_about_someone_routes_to_people():
    assert "people" in _explicit_routes(f"riya is my sister, her email is {RIYA}")
    assert "people" in _explicit_routes("add a contact for my dentist")


def test_deleting_an_assistant_counts_its_people_first():
    save_riya()
    assert assistants.counts(assistants.active_id())["people"] == 1


def test_the_people_section_adds_edits_and_removes(client):
    r = client.post("/people", json={"name": "Ana", "brief": "my manager", "email": "ana@example.com"})
    assert r.status_code == 200
    pid = r.json()["person"]["id"]
    assert client.post("/people", json={"id": pid, "name": "Ana Silva", "brief": "my manager"}).status_code == 200
    assert [p["name"] for p in client.get("/people").json()["people"]] == ["Ana Silva"]
    assert client.post("/people", json={"name": "Bo", "email": "nope"}).status_code == 400
    assert client.delete(f"/people/{pid}").status_code == 200
    assert client.get("/people").json()["people"] == []


def plain_chat(monkeypatch):
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": [], "method": "test", "probabilities": None, "ms": 0})
    fake, _ = quiet_turn(monkeypatch, "Sure.")
    return fake


def test_asking_about_your_people_routes_to_them():
    for text in ["who are my friends?", "tell me about my family", "what does my friend riya do"]:
        assert "people" in _explicit_routes(text), text
    assert "people" not in _explicit_routes("who is my MP")


def test_once_someone_is_saved_every_turn_can_look_them_up(monkeypatch):
    fake = plain_chat(monkeypatch)
    handle_turn("hmm, who do I hang out with", ShortTermMemory())
    assert "people_find" not in fake.tools[0]
    save_riya()
    fake = plain_chat(monkeypatch)
    handle_turn("hmm, who do I hang out with", ShortTermMemory())
    assert "people_find" in fake.tools[0]


def test_with_no_one_saved_shadow_says_how_to_add_someone():
    assert "Settings - People" in call_tool("people_find", {})


def test_email_followed_by_a_name_is_a_mail_command():
    for text in ["email vihaan to hangout yesterday after school in your own words", "please mail mom that im late",
                 "can you email riya the plan"]:
        assert "mail" in _explicit_routes(text), text
    assert _explicit_routes("email is down again") == []


def test_mailing_a_saved_person_anywhere_in_a_message_gets_the_mail_tools(monkeypatch):
    save_riya()
    fake = plain_chat(monkeypatch)
    handle_turn("could you shoot riya a quick mail about friday", ShortTermMemory())
    assert "mail_send" in fake.tools[0]
    fake = plain_chat(monkeypatch)
    handle_turn("could you shoot kabir a quick mail about friday", ShortTermMemory())
    assert "mail_send" not in fake.tools[0]


def mail_turn(monkeypatch, text):
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": ["mail"], "method": "test", "probabilities": None, "ms": 0})
    fake, _ = quiet_turn(monkeypatch, "Sure.")
    handle_turn(text, ShortTermMemory())
    return fake


def test_writing_to_a_saved_person_sends_by_name_without_searching_first(monkeypatch):
    people.upsert({"name": "vihaan", "brief": "friend", "email": "vihaan@example.com"})
    for text in ["send an email to vihaan to hangout after college tomorrow",
                 "email vihaan to hangout yesterday after school in your own words"]:
        fake = mail_turn(monkeypatch, text)
        assert "mail_search" not in fake.tools[0] and "mail_send" in fake.tools[0], text
        prompt = system_text(fake.seen[0])
        assert 'call mail_send with to: "vihaan"' in prompt and "vihaan@example.com" not in json.dumps(fake.seen[0])


def test_reading_mail_about_a_saved_person_still_searches(monkeypatch):
    people.upsert({"name": "vihaan", "brief": "friend", "email": "vihaan@example.com"})
    fake = mail_turn(monkeypatch, "did vihaan reply to my email")
    assert "mail_search" in fake.tools[0]
    assert 'call mail_send with to: "vihaan"' not in system_text(fake.seen[0])
