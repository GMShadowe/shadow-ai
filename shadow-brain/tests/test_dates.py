from datetime import date

import pytest

from router.classifier import display_tools
from tools.dates import NotADate, date_math, mentioned, read_date, worked_out

SUNDAY = date(2026, 12, 27)


def test_days_after_a_date():
    assert date_math("25 december 2026", days=200) == "Friday 25 December 2026 plus 200 days is Tuesday 13 July 2027."
    assert date_math("2026-01-31", months="1").endswith("Saturday 28 February 2026.")
    assert date_math("2026-03-01", days=-1).endswith("minus 1 day is Saturday 28 February 2026.")


def test_between_two_dates():
    assert date_math("2026-12-25", to="2027-07-13").endswith("200 days later, which is 28 weeks and 4 days.")
    assert "3 days earlier." in date_math("2026-12-25", to="2026-12-22")


@pytest.mark.parametrize("text, wanted", [
    ("2026-05-12", date(2026, 5, 12)), ("12/05/2026", date(2026, 5, 12)), ("march 3", date(2026, 3, 3)),
    ("tomorrow", date(2026, 12, 28)), ("friday", date(2027, 1, 1)), ("last friday", date(2026, 12, 25)),
    ("sunday", SUNDAY), ("next sunday", date(2027, 1, 3)), ("last sunday", date(2026, 12, 20)),
])
def test_dates_as_people_write_them(text, wanted):
    assert read_date(text, SUNDAY) == wanted


@pytest.mark.parametrize("text", ["march 2026", "2026", "soon", "30 february 2026"])
def test_half_a_date_is_not_guessed(text):
    with pytest.raises(NotADate):
        read_date(text, SUNDAY)


@pytest.mark.parametrize("text, wanted", [
    ("if 25 december 2026 is a friday, what day of the week is 200 days after it", True),
    ("how many days until 14 march", True), ("what's the date 6 weeks from now", True),
    ("what day was 15 august 1947", True), ("how long is the great wall", False), ("i slept well for two days", False),
])
def test_date_questions_get_the_tool(text, wanted):
    assert ("date_math" in display_tools(text)) is wanted


def test_a_date_without_a_year_is_the_next_one_or_the_last_one():
    this_year = date.today().year
    assert "earlier" not in date_math("today", to="january 5")
    assert "later" in date_math(f"28 december {this_year}", to="jan 5") and str(this_year + 1) in date_math(f"28 december {this_year}", to="jan 5")
    assert mentioned("my exam is on jan 5", SUNDAY) == [date(2027, 1, 5)]
    assert mentioned("i met her on feb 3, how long ago was that", SUNDAY) == [date(2026, 2, 3)]
    assert mentioned("ive been here since 30 december", SUNDAY) == [date(2025, 12, 30)]


@pytest.mark.parametrize("text", ["you may like 5 of them", "i ate 3 apples", "the 5th question", "31 february", "version 12.5", "march 2026"])
def test_things_that_are_not_dates(text):
    assert mentioned(text, SUNDAY) == []


def test_dates_reach_the_model_already_counted():
    note = worked_out("how many days is that", "my exam is on jan 5", today=SUNDAY)
    assert "Tuesday 5 January 2027 is 9 days from today" in note
    assert "6 days ago" in worked_out("hi", facts=["Met Lara on 21 December 2026"], today=SUNDAY)
    assert worked_out("how do i boil an egg", today=SUNDAY) == ""


def test_a_plan_gets_its_real_days_without_the_ones_they_refused():
    note = worked_out("make me a plan till the 5th, 3 hrs a day but not sunday", today=SUNDAY)
    assert "Monday 28 December, Tuesday 29 December" in note and "Tuesday 5 January" in note
    assert "Sunday 3 January" not in note and "Sunday 27 December," not in note
