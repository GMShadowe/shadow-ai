"""Renaming across files and sorting a folder, in one step each, and undone like any other change."""
import pytest

from self_check import SelfCheck, syntax_note
from tests.test_changes import old, reply, seen, workspace  # noqa: F401
from tools import bulk, files
from tools.registry import call_tool, preview


def put(ws, **more):
    for name, text in {"shop/price.py": "def calc(a):\n    return a\n", "main.py": "from shop.price import calc\nprint(calc(1), 'recalculated')\r\n",
                       "notes.md": "Calc is fine\n", "shop/.env": "calc=1\n", **more}.items():
        old(ws, name, text)


def test_a_name_is_replaced_everywhere_as_a_whole_word(workspace):
    put(workspace)
    (workspace / "pic.bin").write_bytes(b"\0calc")
    assert preview("replace_everywhere", {"find": "calc", "replace": "tax"}).endswith("in 2 file(s): main.py (2), shop/price.py (1)")
    out = call_tool("replace_everywhere", {"find": "calc", "replace": "tax"})
    assert out.splitlines()[0].startswith("Edited main.py: replaced 2 occurrences. The previous version was kept")
    assert "recalculated" in out.splitlines()[-1] and "Calc" in out.splitlines()[-1]
    assert (workspace / "main.py").read_bytes() == b"from shop.price import tax\nprint(tax(1), 'recalculated')\r\n"
    assert (workspace / "shop/.env").read_text() == "calc=1\n" and (workspace / "pic.bin").read_bytes() == b"\0calc"


@pytest.mark.parametrize("args, says", [
    ({"find": "", "replace": "x"}, "Error: find can't be empty"), ({"find": "calc", "replace": "calc"}, "Error: find and replace"),
    ({"find": "zebra", "replace": "x"}, "Nothing was changed"), ({"find": "calc", "replace": "x", "path": "../"}, "Error: Path escapes"),
    ({"find": "calc", "replace": "x", "path": "gone"}, "Error: 'gone' does not exist"),
])
def test_a_replace_that_cant_happen_changes_nothing(workspace, args, says):
    put(workspace)
    before = seen(workspace)
    assert call_tool("replace_everywhere", args).startswith(says) and seen(workspace) == before


def test_too_many_files_are_refused_before_any_change(workspace, monkeypatch):
    monkeypatch.setattr(bulk, "MAX_FILES", 1)
    put(workspace)
    before = seen(workspace)
    assert "Nothing was changed" in call_tool("replace_everywhere", {"find": "calc", "replace": "x"}) and seen(workspace) == before


def test_the_replacement_is_taken_literally(workspace):
    old(workspace, "a.txt", "cost: $5.00\n")
    call_tool("replace_everywhere", {"find": "$5.00", "replace": r"\1 (\g<0>)"})
    assert (workspace / "a.txt").read_text() == "cost: \\1 (\\g<0>)\n"


def mess(ws):
    for name in ["d/a.JPG", "d/b.png", "d/c.txt", "d/Road to Goa.png", "d/images/b.png", "d/.hidden.png"]:
        old(ws, name, name)


def test_a_folder_is_sorted_in_one_call(workspace):
    mess(workspace)
    out = call_tool("move_files", {"sources": ["d/*.{jpg,png}"], "dest_folder": "d/images"})
    assert out.splitlines()[:2] == ["Moved d/a.JPG to d/images/a.JPG.", "Moved d/Road to Goa.png to d/images/Road to Goa.png."]
    assert "Not moved: 'd/b.png' stayed where it was: there is already a b.png" in out
    assert (workspace / "d/b.png").read_text() == "d/b.png" and (workspace / "d/images/b.png").read_text() == "d/images/b.png"
    assert (workspace / "d/.hidden.png").exists() and (workspace / "d/c.txt").exists()


def test_everything_can_go_into_a_folder_beside_it(workspace):
    mess(workspace)
    call_tool("move_files", {"sources": "d/*", "dest_folder": "d/images/old"})
    assert (workspace / "d/images/old/c.txt").exists() and (workspace / "d/images/b.png").exists()


@pytest.mark.parametrize("args, says", [
    ({"sources": ["d/*.zip"], "dest_folder": "z"}, "nothing matches"), ({"sources": ["d"], "dest_folder": "d/images"}, "can't be moved there"),
    ({"sources": ["d/c.txt"], "dest_folder": "d"}, "already in d"), ({"sources": ["d/c.txt"], "dest_folder": "d/b.png"}, "is a file"),
    ({"sources": ["../x"], "dest_folder": "z"}, "escapes"), ({"sources": ["d/c.txt"], "dest_folder": "../z"}, "escapes"), ({"sources": [], "dest_folder": "z"}, "nothing was moved"),
])
def test_a_move_that_cant_happen_leaves_everything(workspace, args, says):
    mess(workspace)
    before = seen(workspace)
    out = call_tool("move_files", args)
    assert out.startswith("Error") and says in out and seen(workspace) == before and not (workspace / "z").exists()


def test_a_folder_holding_shadows_data_is_not_moved(workspace, monkeypatch):
    old(workspace, "app/data/key", "k")
    monkeypatch.setattr(files, "DATA_DIR", str(workspace / "app" / "data"))
    assert "can't be moved" in call_tool("move_files", {"sources": ["app"], "dest_folder": "z"})


def test_both_are_listed_and_undone(client, workspace):
    put(workspace)
    mess(workspace)
    before = seen(workspace)
    mid = reply(("replace_everywhere", {"find": "calc", "replace": "tax"}),
                ("move_files", {"sources": ["shop/*.py", "d/*.png"], "dest_folder": "lib"}),
                ("edit_file", {"path": "lib/price.py", "find": "return a", "replace": "return 2 * a"}))
    rows = {f["path"]: f["status"] for f in client.get(f"/messages/{mid}/changes").json()["files"]}
    assert rows == {"main.py": "edited", "lib/price.py": "edited", "lib/b.png": "moved", "lib/Road to Goa.png": "moved"}
    assert client.post(f"/messages/{mid}/undo").status_code == 200
    assert seen(workspace) == before


def test_code_changed_everywhere_still_gets_run(workspace):
    put(workspace)
    out = call_tool("replace_everywhere", {"find": "calc", "replace": "not a name"})
    checks = SelfCheck()
    checks.saw("replace_everywhere", {"find": "calc"}, out)
    assert checks.due() == "untested" and checks.files == ["main.py", "price.py"]
    assert "main.py has a syntax error on line 1" in syntax_note("replace_everywhere", {}, out)
