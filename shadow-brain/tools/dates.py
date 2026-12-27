"""Dates worked out by the computer. A small model counting 200 days on in its
head gets the date wrong, the weekday wrong, or both."""
import re
from datetime import date, datetime, timedelta

from dateutil import parser
from dateutil.relativedelta import relativedelta

from tools.reminders import _weekday


class NotADate(ValueError):
    pass


def read_date(text, today: date | None = None) -> date:
    today = today or date.today()
    words = str(text or "").strip().lower().rstrip(".")
    if words in ("", "today", "now"):
        return today
    # "2027-12-31" is what the 4B sent for this year's New Year's Eve.
    named = re.fullmatch(r"(?:this |the |next )?(new year'?s? eve|new year'?s?(?: day)?|christmas(?: eve| day)?)", words)
    if named:
        month, day = (12, 31) if "year" in named[1] and "eve" in named[1] else (1, 1) if "year" in named[1] else (12, 24 if "eve" in named[1] else 25)
        this_year = date(today.year, month, day)
        return this_year if this_year >= today else date(today.year + 1, month, day)
    if words in ("tomorrow", "yesterday"):
        return today + timedelta(days=1 if words == "tomorrow" else -1)
    past = re.match(r"(?:last|past)\s+", words)
    day = _weekday(re.sub(r"^(?:last|past|this|next|coming|on)\s+", "", words))
    if day is not None:
        ahead = (day - today.weekday()) % 7
        return today + timedelta(days=ahead - 7 if past else ahead or 7 * words.startswith("next"))
    try:
        # Before dateutil, which reads 2026-05-12 as 5 December when days come first.
        return date.fromisoformat(words[:10] if re.match(r"\d{4}-\d\d-\d\d[t ]", words) else words)
    except ValueError:
        pass
    try:
        # Read against two different defaults: a part the text leaves out comes out different.
        found = [parser.parse(words, dayfirst=True, default=datetime(today.year, month, month)).date() for month in (1, 2)]
    except (ValueError, OverflowError) as e:
        raise NotADate(f"'{text}' isn't a date. Give it as YYYY-MM-DD") from e
    if found[0] != found[1]:
        raise NotADate(f"'{text}' needs a day and a month. Give it as YYYY-MM-DD")
    return found[0]


def say(day: date) -> str:
    return f"{day:%A} {day.day} {day:%B} {day.year}"


def _plural(count: int, unit: str) -> str:
    return f"{count} {unit}" + ("" if abs(count) == 1 else "s")


def date_math(start="today", days=0, weeks=0, months=0, years=0, to="") -> str:
    try:
        first = read_date(start)
        if str(to or "").strip():
            last = read_date(to)
            gap = (last - first).days
            whole, left = divmod(abs(gap), 7)
            in_weeks = f", which is {_plural(whole, 'week')}" + (f" and {_plural(left, 'day')}" if left else "") if whole else ""
            way = "the same day" if not gap else f"{_plural(abs(gap), 'day')} {'later' if gap > 0 else 'earlier'}{in_weeks}"
            return f"{say(first)} to {say(last)}: {way}."
        amounts = {}
        for unit, value in (("year", years), ("month", months), ("week", weeks), ("day", days)):
            number = float(value or 0)
            if number != int(number):
                return f"Error: {unit}s must be a whole number."
            if number:
                amounts[unit] = int(number)
        if not amounts:
            return f"{say(first)}."
        last = first + relativedelta(**{unit + "s": n for unit, n in amounts.items()})
        return f"{say(first)} {' and '.join(('plus ' if n > 0 else 'minus ') + _plural(abs(n), u) for u, n in amounts.items())} is {say(last)}."
    except NotADate as e:
        return f"Error: {e}."
    except (ValueError, OverflowError) as e:
        return f"Error: couldn't work that out: {e}. Use whole numbers and dates between the years 1 and 9999."
