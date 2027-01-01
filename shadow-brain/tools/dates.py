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


MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
YEAR = r"(?:,? (?P<{}>\d{{4}}))?"
MONTH_DATE_RE = re.compile(
    rf"\b(?P<d1>\d{{1,2}})(?:st|nd|rd|th)? (?:of )?(?P<m1>{MONTH})\b{YEAR.format('y1')}"
    rf"|\b(?P<m2>{MONTH}) (?:the )?(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\b(?!:){YEAR.format('y2')}", re.I)
NEAR_DATE_RE = re.compile(
    r"\b(?:on|till?|until|by|before|to) the (?P<number>\d{1,2})(?:st|nd|rd|th)\b"
    r"|\b(?:till?|until|by|before) (?P<weekday>(?:next )?(?:mon|tues|wednes|thurs|fri|satur|sun)day)\b"
    r"|\b(?P<named>new year'?s? eve|new year'?s day|christmas(?: eve)?)\b", re.I)
PAST_RE = re.compile(r"\b(?:since|ago|was|were|did|last)\b", re.I)
PLAN_RE = re.compile(r"\b(?:plan|schedule|timetable|routine|day by day|each day|every day|per day|a day)\b", re.I)
SKIP_RE = re.compile(r"\b(?:not|no|except|skip|without|but)(?: on)? ((?:mon|tues|wednes|thurs|fri|satur|sun)day)s?\b", re.I)
MAX_DATES, MAX_CALENDAR = 5, 21


def _no_year(text) -> bool:
    return bool(re.search(MONTH, str(text), re.I)) and not re.search(r"\d{4}", str(text))


def _in_year(day: date, year: int) -> date:
    try:
        return day.replace(year=year)
    except ValueError:
        return day


def mentioned(text: str, today: date, near: bool = True) -> list[date]:
    """The dates written in a text. One without a year is the next one, or the last one when it speaks of the past."""
    past, out = bool(PAST_RE.search(text)), []
    for m in MONTH_DATE_RE.finditer(text):
        try:
            day = read_date(f"{m['d1'] or m['d2']} {m['m1'] or m['m2']} {m['y1'] or m['y2'] or today.year}", today)
        except NotADate:
            continue
        if not (m["y1"] or m["y2"]):
            day = _in_year(day, today.year - 1) if past and day > today else _in_year(day, today.year + 1) if not past and day < today else day
        out.append(day)
    for m in NEAR_DATE_RE.finditer(text) if near and not past else ():
        if m["number"]:
            out += [d for d in (today + timedelta(days=n) for n in range(62)) if d.day == int(m["number"])][:1]
        else:
            out.append(read_date(m["weekday"] or m["named"], today))
    return list(dict.fromkeys(out))


def worked_out(message: str, previous: str = "", facts: list[str] = (), today: date | None = None) -> str:
    """The dates this message is about, already counted, so the model copies instead of counting."""
    today = today or date.today()
    asked = mentioned(message, today)
    known = asked + mentioned(previous or "", today) + [d for f in facts for d in mentioned(f, today, near=False)]
    days = list(dict.fromkeys(known))[:MAX_DATES]
    if not days:
        return ""
    lines = []
    for day in days:
        gap = (day - today).days
        lines.append(f"- {say(day)} is " + ("today" if not gap else f"{_plural(abs(gap), 'day')} {'from today' if gap > 0 else 'ago'}"))
    ahead = [d for d in (asked or days) if 0 < (d - today).days <= MAX_CALENDAR]
    if ahead and PLAN_RE.search(message):
        skipped = {m.lower() for m in SKIP_RE.findall(message)}
        every = [today + timedelta(days=n) for n in range((max(ahead) - today).days + 1)]
        free = [d for d in every if f"{d:%A}".lower() not in skipped]
        lines.append(f"- The days from today to then{', without the ones they said no to' if skipped else ''}: " +
                     ", ".join(f"{d:%A} {d.day} {d:%B}" for d in free) + ". Use exactly these days, in this order.")
    return f"Dates, worked out by the computer (today is {say(today)}). Use these and don't count days yourself:\n" + "\n".join(lines)


def date_math(start="today", days=0, weeks=0, months=0, years=0, to="") -> str:
    try:
        first = read_date(start)
        if str(to or "").strip():
            last = read_date(to)
            # "jan 5" asked in December is next week, not last winter.
            if last < first and _no_year(to):
                last = _in_year(last, last.year + 1)
            elif first > last and _no_year(start):
                first = _in_year(first, first.year - 1)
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
