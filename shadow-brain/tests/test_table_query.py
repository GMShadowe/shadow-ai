import csv
import io
import random

import pytest

import settings
from tools import documents, tables
from tools.registry import call_tool

SPENDING = """date,person,category,amount
2026-03-02,Riya,Food,"1,200"
2026-03-09,Riyansh,food,900
2026-03-31,riya,food,₹300.50
2026-04-01,Riya,food,50
2025-03-10,Kabir,travel,n/a
2026-03-15,Riya,books,
Total,,,99999
"""


@pytest.fixture
def ws(tmp_path):
    folder = tmp_path / "ws"
    folder.mkdir()
    settings.update_settings({"workspace": str(folder)})
    (folder / "s.csv").write_text(SPENDING)
    return folder


def ask(do, column="", where=None, group_by="", path="s.csv", **more):
    return call_tool("table_query", {"path": path, "do": do, "column": column, "where": where, "group_by": group_by, **more})


def test_only_the_rows_that_match_are_added(ws):
    out = ask("sum", "amount", ["person = Riya", "category = food", "date = March"])
    assert out.splitlines()[0] == "sum of amount where person = Riya and category = food and date = March (2 of 7 rows): 1,500.5"


@pytest.mark.parametrize("where, count", [
    (["amount > 500"], 2), (["date = 2026-03"], 4), (["date = March 2026"], 4), (["date >= 2026-03-31"], 2), (["date < 2026"], 1),
    ("person = Riya and category = food", 3), ({"person": "Riya"}, 4), (["person contains riya"], 5), (["person is not Riya"], 2),
    (["amount is > 1,000"], 1), (['category = "travel"'], 1), (["person != Riya", "date > 2026-01-01"], 1),
])
def test_conditions(ws, where, count):
    assert ask("count", where=where).split(": ", 1)[1].startswith(f"{count} of 7 rows")


def test_what_was_left_out_is_said(ws):
    out = ask("sum", "amount")
    assert out.startswith("sum of amount (6 of 7 rows): 2,450.5")
    assert "2 matching rows were left out because amount isn't a number there (1 blank): 'n/a'" in out
    assert "1 total row(s) already in the sheet were not counted" in out
    assert "March matched rows from 2025, 2026" in ask("count", where=["date = March"])


def test_no_match_shows_what_the_column_holds(ws):
    out = ask("sum", "amount", ["person = Ria"])
    assert out.startswith("No rows match") and "Riya, Riyansh" in out
    assert "no row meets all" in ask("count", where=["person = Kabir", "category = food"])


def test_grouped_and_extremes(ws):
    assert ask("sum", "amount", group_by="category").splitlines()[1] == "Food: 2,450.5"
    assert "2025-03: 1\n2026-03: 4\n2026-04: 1" in ask("count", group_by="month")
    assert "Riya | Food | 1,200" in ask("max", "amount")
    assert "2025-03-10" in ask("min", "date").splitlines()[0]
    assert ask("list", "amount", ["amount > 100"]).splitlines()[2].startswith("2026-03-02")


@pytest.mark.parametrize("args, says", [
    (("sum", "cost"), "The columns are: date, person, category, amount"), (("sum",), "needs a column"), (("median", "amount"), "do must be"),
    (("count", "", ["riya"]), "isn't a condition"), (("count", "", ["date = sometime"]), "isn't a date"),
    (("count", "", ["date > March"]), "give the year"), (("count", "", ["person > b"]), "isn't a number"), (("sum", "person"), "no numbers"),
])
def test_a_wrong_question_says_how_to_ask_it(ws, args, says):
    out = ask(*args)
    assert out.startswith("Error") and says in out


def test_unclear_numbers_and_dates(ws):
    assert tables._number("1.234,56") is None and tables._number("12,50") is None and tables._number("1e999999") is None
    assert [tables._say(tables._number(c)) for c in ("(1,200)", "Rs. 15,27,000", "-3.5", "12%")] == ["-1,200", "1,527,000", "-3.5", "12"]
    (ws / "d.csv").write_text("day;n\n03/14/2026;1\n04/05/2026;2\n")
    assert "2 " in ask("count", path="d.csv", where=["day >= 2026-03-14"]).split(": ")[1]
    (ws / "e.csv").write_text("day,n\n03/04/2026,1\n")
    assert "read as day/month" in ask("sum", "n", ["day = april"], path="e.csv")


def test_a_spreadsheet_past_what_read_file_shows(ws):
    pick = random.Random(1)
    rows = [[f"2026-{pick.randrange(1, 13):02d}-10", pick.choice(["Riya", "Kabir"]), pick.randrange(1, 900)] for _ in range(6000)]
    sheet = io.StringIO()
    csv.writer(sheet).writerows([["date", "person", "amount"], *rows])
    (ws / "big.xlsx").write_bytes(documents.xlsx(sheet.getvalue()))
    want = sum(r[2] for r in rows if r[1] == "Riya" and r[0][5:7] == "07")
    assert f": {want:,}" in ask("sum", "amount", ["person = Riya", "date = July"], path="big.xlsx")


def test_the_model_is_pointed_at_it_only_for_long_sheets():
    assert "table_query" in tables.hint("read_file", {"path": "a.csv"}, "x\n" * 30)
    assert tables.hint("read_file", {"path": "a.csv"}, "x\n" * 5) == "" == tables.hint("read_file", {"path": "a.txt"}, "x\n" * 30)
