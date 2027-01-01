"""A big file used to come back as its first 8000 characters and
"...[truncated]", with no way to read the rest. Now it says how many lines
there are and how to get them, and a range can be read directly."""
import pytest

import settings
from tools.files import read_file, search_text


@pytest.fixture
def workspace(tmp_path):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "small.py").write_text("print('hi')\n")
    (ws / "big.py").write_text("".join(f"line {i} " + "x" * 60 + "\n" for i in range(1, 501)))
    (ws / "app.py").write_text("import os\n\ndef total(xs):\n    return sum(xs)\n\nprint(total([1, 2]))\n")
    settings.update_settings({"workspace": str(ws)})
    return ws


def test_a_small_file_is_unchanged(workspace):
    assert read_file("small.py") == "print('hi')\n"


def test_a_big_file_says_how_to_read_the_rest(workspace):
    out = read_file("big.py")
    assert out.startswith("[big.py: lines 1-")
    assert "more lines; read them with start_line=" in out
    assert "line 500 " not in out


def test_a_range_comes_without_numbered_lines(workspace):
    out = read_file("big.py", start_line=120, end_line=122)
    assert out.splitlines() == ["[big.py: lines 120-122 of 500]",
                                "line 120 " + "x" * 60, "line 121 " + "x" * 60, "line 122 " + "x" * 60,
                                "[378 more lines; read them with start_line=123]"]
    assert read_file("big.py", start_line=900).startswith("Error: big.py has only 500 lines")
    assert read_file("big.py", start_line="abc").startswith("Error")


def test_a_few_matches_come_with_the_lines_around_them(workspace):
    out = search_text("def total")
    assert out.splitlines()[:3] == ["app.py-2- ", "app.py:3: def total(xs):", "app.py-4-     return sum(xs)"]


def test_search_inside_one_file(workspace):
    (workspace / "a.txt").write_text("one\nfault E-47: hold reset\nthree\n")
    (workspace / "b.txt").write_text("E-47 here too\n")
    out = search_text("e-47", "a.txt")
    assert "a.txt:2: fault E-47" in out and "b.txt" not in out
    assert search_text("zebra", "a.txt") == "'zebra' isn't in a.txt."
    assert search_text("one", "missing.txt") == "Error: 'missing.txt' does not exist."


def test_search_never_reads_shadows_own_data(workspace, monkeypatch):
    from tools import files
    (workspace / "data").mkdir()
    (workspace / "data" / "auth_token").write_text("secret-token")
    monkeypatch.setattr(files, "DATA_DIR", str(workspace / "data"))
    assert search_text("secret-token") == "No files contain 'secret-token'."
