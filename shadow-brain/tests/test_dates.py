from datetime import date

import pytest

from router.classifier import display_tools
from tools.dates import NotADate, date_math, read_date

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
