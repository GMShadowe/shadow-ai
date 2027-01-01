import os

import pytest

import permissions
import small_change
from config import get_workspace
from tests.helpers import call
from tests.test_self_check import play

PAGE = "\n".join(["<h1>Countdown</h1>", "<style>", ".n { font-size: 20px }", ".n { color: red }", "</style>",
                  "<p class=n id=n></p>", "<script>", "const end = '2027-01-05'", "show(end)", "</script>"])
BIGGER = PAGE.replace("20px", "60px")
DRIFTED = BIGGER.replace("2027-01-05", "2027-01-01")
TOOLS = ("write_file", "edit_file")
REWRITE = call("write_file", {"path": "c.txt", "content": DRIFTED})
EDIT = call("edit_file", {"path": "c.txt", "find": "20px", "replace": "60px"})


@pytest.fixture(autouse=True)
def page():
    path = os.path.join(get_workspace(), "c.txt")
    with open(path, "w", encoding="utf-8") as f:
        f.write(PAGE)
    yield path
    os.remove(path)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def test_a_rewrite_that_also_changes_something_else_is_held(monkeypatch, page):
    final, checked, asked = play(monkeypatch, REWRITE, EDIT, "Bigger now.", tools=TOOLS)
    assert "2027-01-01" in asked[1][-1]["content"] and "60px" in asked[1][-1]["content"]
    assert read(page) == BIGGER and final == "Bigger now." and checked == []


def test_the_same_rewrite_again_is_saved(monkeypatch, page):
    play(monkeypatch, REWRITE, REWRITE, "Done.", tools=TOOLS)
    assert read(page) == DRIFTED


def test_done_with_nothing_saved_is_sent_back_once(monkeypatch, page):
    final, checked, _ = play(monkeypatch, REWRITE, "Done!", "It isn't done.", tools=TOOLS)
    assert checked == [small_change.SEEN.format(files="c.txt")] and final == "It isn't done."


def test_a_file_this_turn_already_changed_is_not_held(monkeypatch, page):
    play(monkeypatch, EDIT, REWRITE, "Done.", tools=TOOLS)
    assert read(page) == DRIFTED


def test_without_edit_file_nothing_is_held(monkeypatch, page):
    play(monkeypatch, REWRITE, "Done.", tools=("write_file",))
    assert read(page) == DRIFTED


def test_a_denied_edit_is_not_asked_for_again(monkeypatch, page):
    monkeypatch.setattr(permissions, "wait", lambda pid: "deny")
    _, checked, _ = play(monkeypatch, REWRITE, EDIT, "I left it alone.", tools=TOOLS, ask=["edit_file"])
    assert read(page) == PAGE and checked == []


@pytest.mark.parametrize("new", [
    BIGGER,
    PAGE.replace("</style>", ".b { color: blue }\n</style>").replace("show(end)", "show(end)\nshow('b')"),
    "a whole new page\n" * 10,
    PAGE.replace("\n", "  \n"),
])
def test_one_change_added_lines_and_new_versions_go_through(new):
    assert small_change.places(PAGE, new) == []
