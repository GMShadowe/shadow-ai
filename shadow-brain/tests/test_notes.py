"""Notes: markdown files in the assistant's own folder or one the user picked,
like an Obsidian vault. Found, read and written only inside that folder, kept
off a model that sends the conversation out, and counted before an assistant
(and its own notes) is deleted."""
import os

import pytest

import assistants
from router.classifier import _explicit_routes
from tools import notes
from tools.registry import call_tool


def write(title, text, mode="append"):
    return call_tool("notes_write", {"title": title, "text": text, "mode": mode})


def test_a_note_is_started_then_added_to_then_found_and_read():
    assert write("Shopping list", "- milk") == "Created the note 'Shopping list'."
    assert write("shopping list", "- eggs") == "Added to the note 'Shopping list'."
    assert "Shopping list" in call_tool("notes_find", {"query": "eggs"})
    assert call_tool("notes_read", {"title": "SHOPPING LIST"}) == "Note: Shopping list\n\n- milk\n- eggs\n"
    assert os.path.isfile(os.path.join(assistants.notes_dir(), "Shopping list.md"))


def test_replacing_a_note_keeps_the_old_version():
    write("Plans", "trip on friday")
    result = write("Plans", "trip on saturday", mode="replace")
    assert "Rewrote the note 'Plans'" in result and "backups" in result
    assert call_tool("notes_read", {"title": "Plans"}).endswith("trip on saturday\n")


def test_nothing_is_written_outside_the_notes_folder(tmp_path):
    for title in ["../../escape", "/etc/passwd", "a/../../b"]:
        write(title, "x")
    root = os.path.realpath(assistants.notes_dir())
    for dirpath, _, filenames in os.walk(os.path.dirname(root)):
        for name in filenames:
            if name.endswith(".md"):
                assert os.path.realpath(os.path.join(dirpath, name)).startswith(root + os.sep)


def test_a_picked_folder_is_read_like_a_vault_and_its_settings_folder_skipped(tmp_path):
    vault = tmp_path / "vault"
    (vault / "Projects").mkdir(parents=True)
    (vault / ".obsidian").mkdir()
    (vault / "Projects" / "Shadow.md").write_text("Launch in December.")
    (vault / ".obsidian" / "hidden.md").write_text("Launch config.")
    assistants.update_profile({"notes_folder": str(vault)})

    found = call_tool("notes_find", {"query": "launch"})
    assert "Projects/Shadow" in found and "hidden" not in found
    assert call_tool("notes_read", {"title": "Shadow"}).startswith("Note: Projects/Shadow")
    write("Projects/Shadow", "Waitlist first.")
    assert (vault / "Projects" / "Shadow.md").read_text() == "Launch in December.\nWaitlist first.\n"


def test_a_picked_folder_must_be_a_real_folder_outside_shadows_data(tmp_path):
    with pytest.raises(assistants.AssistantError):
        assistants.update_profile({"notes_folder": "relative/notes"})
    with pytest.raises(assistants.AssistantError):
        assistants.update_profile({"notes_folder": str(tmp_path / "missing")})
    with pytest.raises(assistants.AssistantError):
        assistants.update_profile({"notes_folder": assistants.ASSISTANTS_DIR})


def test_a_picked_folder_that_went_away_says_so(tmp_path):
    vault = tmp_path / "vault"
    vault.mkdir()
    assistants.update_profile({"notes_folder": str(vault)})
    vault.rmdir()
    assert "isn't there any more" in call_tool("notes_find", {})


def test_the_tool_uses_the_assistant_the_turn_is_pinned_to():
    assistants.active_id()
    other = assistants.create("Nova")["id"]
    notes.notes_write("Pinned", "hi", session={"aid": other})
    assert os.path.isfile(os.path.join(assistants.notes_dir(other), "Pinned.md"))
    assert not os.path.isfile(os.path.join(assistants.notes_dir(), "Pinned.md"))


def test_deleting_an_assistant_counts_its_notes_first():
    write("One", "a")
    write("Two", "b")
    assert assistants.counts(assistants.active_id())["notes"] == 2


def test_notes_phrases_route_to_notes():
    for text in ["add eggs to my shopping list", "what did I write in my notes about the lease",
                 "take a note: call the bank", "search my obsidian vault for rust"]:
        assert "notes" in _explicit_routes(text), text
    assert "notes" not in _explicit_routes("remember that I'm vegetarian")


def test_a_settings_save_with_a_bad_folder_is_a_plain_400(client):
    r = client.put("/settings", json={"notes_folder": "not/absolute"})
    assert r.status_code == 400 and "full path" in r.json()["detail"]
