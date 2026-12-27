"""Totals, counts and filters over a spreadsheet, worked out by the computer.

Asked what Riya spent on food in March from 420 rows, the 4B read some of them
and guessed. Here every row is read, and the answer says which ones counted."""
import csv
import io
import os
import re
from datetime import date
from decimal import Decimal, InvalidOperation

from dateutil import parser

from tools import documents
from tools.files import _safe_path

TABLES = {".csv", ".tsv", ".xlsx"}
DO = {"total": "sum", "add": "sum", "avg": "average", "mean": "average", "minimum": "min", "lowest": "min",
      "maximum": "max", "highest": "max", "rows": "list", "show": "list", "filter": "list", "find": "list"}
KINDS = ("sum", "count", "average", "min", "max", "list")
SHOWN_ROWS = 50
SHOWN_GROUPS = 60
HINT_LINES = 20
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
NUMBER = re.compile(r"[+-]?(?:\d+|\d{1,3}(?:,\d{2,3})*,\d{3})?(?:\.\d+)?(?:e[+-]?\d+)?", re.I)
CONDITION = re.compile(r"(.+?)\s*(?:\bis\s+)?(!=|<>|>=|<=|==|=|>|<|\bis not\b|\bcontains\b|\blike\b|\bis\b)\s*(.*)", re.I | re.S)
AND = re.compile(r"\s+and\s+(?=[^=<>]{1,60}?(?:[=<>]|\bis\b|\bcontains\b))", re.I)
SAME_AS = {"==": "=", "is": "=", "like": "contains", "<>": "!=", "is not": "!="}
TOTAL_ROW = re.compile(r"(?:grand |sub[- ]?)?totals?:?", re.I)


class TableError(ValueError):
    pass


def _number(cell: str) -> Decimal | None:
    """None for anything that isn't clearly a number: 1.234,56 is left out and
    reported rather than read as 1.23456."""
    text = re.sub(r"[₹$€£\s]|^(?:Rs\.?|INR|USD|EUR)|(?:INR|USD|EUR)$|%$", "", cell.strip(), flags=re.I)
    negative = text.startswith("(") and text.endswith(")")
    text = text.strip("()") if negative else text
    if not re.search(r"\d", text) or not NUMBER.fullmatch(text):
        return None
    try:
        value = Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None
    if value.adjusted() > 20:
        return None
    return -value if negative else value


def _say(value) -> str:
    if isinstance(value, date):
        return value.isoformat()
    # A spreadsheet stores 0.3 as 0.30000000000000004.
    text = f"{round(value, 6):,f}"
    return text.rstrip("0").rstrip(".") if "." in text else text


def _plain(text: str) -> str:
    return " ".join(str(text).split()).casefold()


# --- reading ---------------------------------------------------------------

def _rows(full: str, sheet: str) -> tuple[list[list[str]], list[str]]:
    if os.path.getsize(full) > documents.MAX_BYTES:
        raise TableError(f"it is over {documents.MAX_BYTES // (1024 * 1024)} MB")
    if documents.extension(full) == ".xlsx":
        try:
            sheets = [(name, rows) for name, rows, _ in documents.xlsx_rows(full)]
        except Exception as e:
            raise TableError(f"it couldn't be read as a spreadsheet ({e})") from e
        names = [name for name, _ in sheets]
        wanted = [s for s in sheets if _plain(s[0]) == _plain(sheet)] if sheet else [s for s in sheets if s[1]]
        if not wanted:
            raise TableError(f"there's no sheet called '{sheet}'. The sheets are: {', '.join(names)}" if sheet else "it is empty")
        others = [n for n in names if n != wanted[0][0]]
        return wanted[0][1], [f"This is the sheet '{wanted[0][0]}'. Not looked at: {', '.join(others)}."] if others else []
    with open(full, "rb") as f:
        data = f.read()
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252", errors="replace")
    first = next((line for line in text.splitlines() if line.strip()), "")
    mark = max(",;\t|", key=first.count)
    try:
        return [row for row in csv.reader(io.StringIO(text), delimiter=mark) if any(c.strip() for c in row)], []
    except csv.Error as e:
        raise TableError(f"it couldn't be read as a table ({e})") from e


class Table:
    def __init__(self, rows: list[list[str]]):
        # A title above the table fills one cell; the header is the first row that fills more.
        top = next((i for i, r in enumerate(rows) if sum(bool(c.strip()) for c in r) > 1), 0)
        if not rows:
            raise TableError("it is empty")
        width = max(len(r) for r in rows[top:])
        self.header = [c.strip() or f"column {i}" for i, c in enumerate(rows[top] + [""] * (width - len(rows[top])), start=1)]
        self.rows = [[c.strip() for c in r] + [""] * (width - len(r)) for r in rows[top + 1:]]
        self._dates: dict[int, list[date | None] | None] = {}
        self.notes: list[str] = []

    def column(self, name: str) -> int:
        plain = [_plain(h) for h in self.header]
        squeezed = [re.sub(r"[\W_]+", "", h) for h in plain]
        wanted = _plain(str(name).strip("\"'` "))
        small = re.sub(r"[\W_]+", "", wanted)
        for found in ([i for i, h in enumerate(plain) if h == wanted],
                      [i for i, h in enumerate(squeezed) if small and h == small],
                      [i for i, h in enumerate(squeezed) if small and small in h]):
            if len(found) == 1:
                return found[0]
            if found:
                raise TableError(f"'{name}' could be any of these columns: {', '.join(self.header[i] for i in found)}")
        # "month = May" about a sheet whose one date column is called something else.
        if wanted in ("date", "day", "month", "year", "when", "time"):
            dated = [i for i in range(len(self.header)) if self.dates(i) is not None]
            if len(dated) == 1:
                return dated[0]
        raise TableError(f"there's no column '{name}'. {self.about()}")

    def about(self) -> str:
        """The columns and what they hold: a small model asks before it has looked at the sheet."""
        parts = []
        for i, name in enumerate(self.header):
            held = list(dict.fromkeys(r[i] for r in self.rows if r[i]))
            if self.dates(i) is not None:
                what = f"dates like {held[0]}"
            elif held and sum(_number(c) is not None for c in held) > len(held) / 2:
                what = f"numbers like {held[0]}"
            else:
                what = ", ".join(c[:30] for c in held[:8]) + (f" and {len(held) - 8} more" if len(held) > 8 else "") or "empty"
            parts.append(f"{name} ({what})")
        return f"The columns are: {'; '.join(parts)}. Call table_query again with these, and a condition for each thing the user named"

    def dates(self, column: int) -> list[date | None] | None:
        """The column as dates, or None when it doesn't hold dates."""
        if column not in self._dates:
            cells = [r[column] for r in self.rows]
            filled = [c for c in cells if c]
            parts = [m for m in (SLASHED.fullmatch(c) for c in filled) if m]
            month_first = any(int(m[2]) > 12 for m in parts) and not any(int(m[1]) > 12 for m in parts)
            seen: dict[str, date | None] = {}
            for c in filled:
                if c not in seen:
                    seen[c] = _date(c, month_first)
            good = sum(seen[c] is not None for c in filled)
            is_dates = bool(filled) and good >= 0.6 * len(filled)
            if is_dates and parts and not month_first and not any(int(m[1]) > 12 for m in parts):
                self.notes.append(f"Dates like {parts[0][0]} in {self.header[column]} were read as day/month.")
            self._dates[column] = [seen.get(c) for c in cells] if is_dates else None
        return self._dates[column]


SLASHED = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})(?:[ T].*)?")
WRITTEN = re.compile(r"(?=.*\d)(?=.*(?:" + "|".join(m[:3] for m in MONTHS) + r"))[\w ,.'/:-]{5,40}", re.I)


def _date(cell: str, month_first: bool = False) -> date | None:
    try:
        iso = re.match(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?!\d)", cell)
        if iso:
            return date(int(iso[1]), int(iso[2]), int(iso[3]))
        parts = SLASHED.fullmatch(cell)
        if parts:
            day, month = (parts[2], parts[1]) if month_first else (parts[1], parts[2])
            year = int(parts[3]) + (2000 if len(parts[3]) == 2 else 0)
            return date(year, int(month), int(day))
        # A day and a year both, or dateutil fills the missing one in from today.
        if WRITTEN.fullmatch(cell) and len(re.findall(r"\d+", cell)) > 1:
            return parser.parse(cell, dayfirst=True).date()
    except (ValueError, OverflowError):
        pass
    return None


# --- conditions ------------------------------------------------------------

def _conditions(where) -> list[tuple[str, str, str]]:
    if isinstance(where, dict):
        where = [f"{k} = {v}" for k, v in where.items()] if "column" not in where else [where]
    if isinstance(where, str):
        inside = re.findall(r"\"([^\"]+)\"", where) if where.strip().startswith("[") else []
        where = inside or [where]
    out = []
    for item in where or []:
        if isinstance(item, dict):
            out.append((str(item.get("column", "")), str(item.get("op") or "="), str(item.get("value", ""))))
            continue
        for part in AND.split(str(item)):
            if not part.strip():
                continue
            found = CONDITION.fullmatch(part.strip())
            if not found:
                raise TableError(f"'{part.strip()}' isn't a condition. Write one like: person = Riya, amount > 500, date = March 2026")
            out.append((found[1], " ".join(found[2].lower().split()), found[3]))
    return [(c.strip(), SAME_AS.get(op, op), v.strip().strip("\"'%*")) for c, op, v in out]


def _meant(table: Table, name: str, op: str, value: str) -> int:
    """The column a condition is about. "person = Tara" on a sheet that calls people
    members is the one column holding Tara."""
    try:
        return table.column(name)
    except TableError:
        holding = [i for i in range(len(table.header)) if op == "=" and _number(value) is None
                   and any(_plain(r[i]) == _plain(value) for r in table.rows)]
        if len(holding) == 1:
            return holding[0]
        raise


def _not_narrowed(table: Table, used: set[int], picked: list[int]) -> str:
    """What the rows still mix together. The 4B left "May" out of its second try and gave the whole year's total."""
    mixed = []
    for i, name in enumerate(table.header):
        held = list(dict.fromkeys(table.rows[p][i] for p in picked if table.rows[p][i]))
        if i in used or len(held) < 2:
            continue
        if (days := table.dates(i)) is not None:
            known = sorted(days[p] for p in picked if days[p])
            mixed.append(f"{name} ({known[0]} to {known[-1]})" if known else name)
        elif len(held) <= 12 and all(_number(c) is None for c in held):
            mixed.append(f"{name} ({', '.join(held)})")
    return ("" if not mixed else f"This still includes every {' and every '.join(mixed)}. If the user asked about only some "
            "of that, call again with a condition for it.")


def _missed(table: Table, do: str, used: set[int], question: str) -> tuple[list[str], str | None]:
    """(conditions for what the user named and the call left out, the column they
    asked how many of). Told only that the total still held every kind, the 4B gave
    it as the gym total anyway."""
    said = _plain(question)
    conditions, instead = [], None
    for i, name in enumerate(table.header):
        held = list(dict.fromkeys(_plain(r[i]) for r in table.rows if r[i]))
        if i in used:
            continue
        if table.dates(i) is not None:
            named = [m for m in MONTHS if re.search(rf"\b(?:in|for|during|of|since|from|last|this)\s+(?:{m}|{m[:3]})\b", said)]
        elif len(held) <= 60 and all(_number(v) is None for v in held):
            named = [v for v in held if len(v) > 1 and re.search(rf"(?<!\w){re.escape(v)}(?:s|ing)?(?!\w)", said)]
        else:
            named = []
            if do in ("count", "list") and re.search(rf"\bhow (?:many|much) {re.escape(_plain(name))}\b", said):
                instead = name
        # Two named kinds is a comparison, which one condition can't say.
        if len(named) == 1:
            conditions.append(f"{name} = {named[0]}")
    return conditions, instead


def _ranks(table: Table, question: str) -> str | None:
    """The column to group by for "who spent the most": the 4B summed one person and named them."""
    said = _plain(question)
    if not re.search(r"\b(?:who|which|what)\b.{0,40}\b(?:most|least|highest|lowest|biggest|smallest|more|less)\b", said):
        return None
    for i, name in enumerate(table.header):
        plain = _plain(name)
        if table.dates(i) is None and re.search(rf"\b(?:which|what) {re.escape(plain)}\b", said):
            return name
        if re.search(r"\bwho\b", said) and re.search(r"\b(?:who|name|person|member|people|friend|payer|paid by|employee|customer|student)\b", plain):
            return name
    return None


def _period(value: str, column: str):
    """(first day, last day) of a day, month or year, or a month's number when it has no year."""
    text = _plain(value).replace(",", "")
    named = re.fullmatch(r"(?:([a-z]{3,9})\.? ?(\d{4})?|(\d{4})-(\d{1,2}))", text)
    if named:
        month = int(named[4]) if named[4] else next((i for i, m in enumerate(MONTHS, 1) if m.startswith(named[1])), 0)
        year = named[2] or named[3]
        if 1 <= month <= 12:
            if not year:
                return month
            start = date(int(year), month, 1)
            return start, date.fromordinal(date(start.year + month // 12, month % 12 + 1, 1).toordinal() - 1)
    if re.fullmatch(r"\d{4}", text):
        return date(int(text), 1, 1), date(int(text), 12, 31)
    day = _date(value.strip())
    if not day:
        raise TableError(f"'{value}' isn't a date for the column {column}. Write it like 2026-03-14, March 2026 or March")
    return day, day


def _matches(table: Table, column: int, op: str, value: str) -> list[bool]:
    cells = [r[column] for r in table.rows]
    if op == "contains":
        if table.dates(column) is not None and re.match(r"[a-z]{3}", _plain(value)):
            return _matches(table, column, "=", value)
        return [_plain(value) in _plain(c) for c in cells]
    if op not in ("=", "!=", "<", ">", "<=", ">="):
        raise TableError(f"'{op}' isn't supported. Use = != < > <= >= or contains")
    days = table.dates(column) if value else None
    if days is not None:
        period = _period(value, table.header[column])
        if isinstance(period, int):
            if op not in ("=", "!="):
                raise TableError(f"give the year too, like {value} 2026")
            years = sorted({d.year for d in days if d and d.month == period})
            if op == "=" and len(years) > 1:
                table.notes.append(f"{value} matched rows from {', '.join(map(str, years))}. Add the year to get one of them.")
            return [d is not None and (d.month == period) == (op == "=") for d in days]
        first, last = period
        test = {"=": lambda d: first <= d <= last, "!=": lambda d: not first <= d <= last, "<": lambda d: d < first,
                ">": lambda d: d > last, "<=": lambda d: d <= last, ">=": lambda d: d >= first}[op]
        return [d is not None and test(d) for d in days]
    number = _number(value)
    if op in ("=", "!="):
        same = [_plain(c) == _plain(value) or (number is not None and _number(c) == number) for c in cells]
        return [s == (op == "=") for s in same]
    if number is None:
        raise TableError(f"'{value}' isn't a number, so {op} can't be used on the column {table.header[column]}")
    test = {"<": Decimal.__lt__, ">": Decimal.__gt__, "<=": Decimal.__le__, ">=": Decimal.__ge__}[op]
    return [n is not None and test(n, number) for n in map(_number, cells)]


# --- the answer ------------------------------------------------------------

def _values(table: Table, column: int, picked: list[int], do: str) -> list[tuple[int, Decimal | date]]:
    if do in ("min", "max") and (days := table.dates(column)) is not None:
        found = {i: days[i] for i in picked}
    else:
        found = {i: _number(table.rows[i][column]) for i in picked}
    bad = [table.rows[i][column] for i, v in found.items() if v is None]
    if bad:
        blank = sum(not b for b in bad)
        examples = ", ".join(repr(b) for b in dict.fromkeys(b for b in bad if b))[:120]
        kind = "a number or date" if do in ("min", "max") else "a number"
        table.notes.append(f"{len(bad)} matching rows were left out because {table.header[column]} isn't {kind} there"
                           + (f" ({blank} blank)" if blank else "") + (f": {examples}" if examples else "") + ".")
    good = [(i, v) for i, v in found.items() if v is not None]
    if not good:
        raise TableError(f"the column {table.header[column]} has no numbers in those rows, so there's nothing to {do}")
    return good


def _work(do: str, values: list) -> str:
    if do == "sum":
        return _say(sum(values, Decimal(0)))
    if do == "average":
        return _say(round(sum(values, Decimal(0)) / len(values), 4))
    return _say(min(values) if do == "min" else max(values))


def _groups(table: Table, name: str) -> tuple[str, list[str]]:
    if _plain(name) in ("month", "year") and not any(_plain(name) in _plain(h) for h in table.header):
        dated = [i for i in range(len(table.header)) if table.dates(i) is not None]
        if len(dated) == 1:
            cut = 7 if _plain(name) == "month" else 4
            return _plain(name), [d.isoformat()[:cut] if d else "(no date)" for d in table.dates(dated[0])]
    try:
        column = table.column(name)
    except TableError as e:
        kinds = [h for i, h in enumerate(table.header) if table.dates(i) is None and all(_number(r[i]) is None for r in table.rows)]
        raise TableError(f"there's no column '{name}' to group by. Call table_query again with group_by = one of: {', '.join(kinds + ['month'])}") from e
    # "Food" and "food " are one group, under the way it was first written.
    first: dict[str, str] = {}
    return table.header[column], [first.setdefault(_plain(r[column]), r[column] or "(blank)") for r in table.rows]


def _nothing(table: Table, conditions: list[tuple[int, str, str]]) -> str:
    lines = ["No rows match. Nothing was counted."]
    for column, op, value in conditions:
        if any(_matches(table, column, op, value)):
            continue
        held = list(dict.fromkeys(r[column] for r in table.rows if r[column]))
        lines.append(f"Nothing has {table.header[column]} {op} {value}. That column holds: {', '.join(held[:25])}"
                     + (f" and {len(held) - 25} more" if len(held) > 25 else "") + ".")
    if len(lines) == 1:
        lines.append("Each condition matches some rows, but no row meets all of them.")
    return "\n".join(lines)


def _listed(table: Table, picked: list[int]) -> str:
    rows = [" | ".join(table.rows[i]) for i in picked[:SHOWN_ROWS]]
    more = f"\n[{len(picked) - SHOWN_ROWS} more rows not shown]" if len(picked) > SHOWN_ROWS else ""
    return " | ".join(table.header) + "\n" + "\n".join(rows) + more


def table_query(path: str, do: str, column: str = "", where=None, group_by: str = "", sheet: str = "", session=None) -> str:
    full = _safe_path(path)
    if not os.path.isfile(full):
        return f"Error: file '{path}' does not exist."
    if documents.extension(full) not in TABLES:
        return f"Error: table_query reads {', '.join(sorted(TABLES))} files. For '{path}', use read_file."
    do = DO.get(_plain(do), _plain(do))
    if do not in KINDS:
        return f"Error: do must be one of {', '.join(KINDS)}."
    if do == "list" and str(group_by or "").strip():
        return "Error: list gives rows, not groups. For one result for each, use do = sum or count with group_by."
    try:
        rows, notes = _rows(full, sheet)
        table = Table(rows)
        table.notes += notes
        column = str(column or "").strip()
        if not column and do not in ("count", "list"):
            numeric = [h for i, h in enumerate(table.header) if table.dates(i) is None and any(_number(r[i]) is not None for r in table.rows)]
            if len(numeric) != 1:
                raise TableError(f"{do} needs a column, the one with the numbers. {table.about()}")
            column = numeric[0]
        return _answer(table, do, column, where, str(group_by or "").strip(), session)
    except TableError as e:
        return f"Error: {path}: {e}."


def _answer(table: Table, do: str, column: str, where, group_by: str, session: dict | None) -> str:
    conditions = [(_meant(table, name, op, value), op, value) for name, op, value in _conditions(where)]
    keep = [True] * len(table.rows)
    for condition in conditions:
        keep = [a and b for a, b in zip(keep, _matches(table, *condition))]
    totals = [i for i, r in enumerate(table.rows) if any(TOTAL_ROW.fullmatch(c) for c in r)]
    left_out = [i for i in totals if keep[i]]
    for i in left_out:
        keep[i] = False
    if left_out:
        table.notes.append(f"{len(left_out)} total row(s) already in the sheet were not counted.")
    picked = [i for i, k in enumerate(keep) if k]
    if not picked:
        return _nothing(table, conditions)
    about = " and ".join(f"{table.header[c]} {op} {value}" for c, op, value in conditions)
    scope = (f" where {about}" if about else "") + f" ({len(picked)} of {len(table.rows)} rows)"
    at = table.column(column) if column else None
    if do in ("sum", "count", "average", "list"):
        grouped_by = {i for i, h in enumerate(table.header) if group_by and (_plain(h) == _plain(group_by) or (
            _plain(group_by) in ("month", "year") and table.dates(i) is not None))}
        used = {c for c, _, _ in conditions} | grouped_by | {at}
        missed, instead = _missed(table, do, used, (session or {}).get("asked", ""))
        call = f"{do} {column} {sorted(conditions)} {group_by}"
        ranked = _ranks(table, (session or {}).get("asked", "")) if do == "sum" and not group_by else None
        if ranked and session.get("table_ranked") != session["asked"]:
            session["table_ranked"] = session["asked"]
            table.notes.append(f"The user also asked which {ranked} has the most or least. This total doesn't say: before you "
                               f"answer, call table_query with do = sum, column = {column}, group_by = {ranked}. Never judge it "
                               "from the rows you read.")
        # Held back once: the same call again means the model stands by it.
        # A list may well be meant to be wider than what was asked; a list to add up by eye never is.
        if (instead or missed and do != "list") and session.get("table_held") != (session["asked"], call):
            session["table_held"] = (session["asked"], call)
            every = [f"{table.header[c]} {op} {value}" for c, op, value in conditions] + missed
            return ("Not worked out yet: the call leaves out part of what the user asked. Call table_query again with "
                    + (f"do = sum, column = {instead}" if instead else f"do = {do}" + (f", column = {column}" if column else ""))
                    + (f", where = {every}" if every else "") + (f", group_by = {group_by}" if group_by else "")
                    + ". If the user really meant it the way you had it, make the same call again.")
        still = _not_narrowed(table, used, picked)
        if still and do != "list":
            table.notes.append(still)

    if do == "list":
        if at is not None:
            size = {i: _number(table.rows[i][at]) for i in picked}
            picked.sort(key=lambda i: (size[i] is None, -(size[i] or 0)))
        out = f"Rows{scope}:\n{_listed(table, picked)}"
        if len(picked) > 3:
            table.notes.append("If the user wants a total or a count from these, don't add them up by eye: call table_query again "
                               "with do = sum or count, and a condition for each thing they named.")
    elif group_by:
        label, names = _groups(table, group_by)
        values = dict(_values(table, at, picked, do)) if do != "count" else dict.fromkeys(picked, Decimal(1))
        grouped: dict[str, list] = {}
        for i, value in values.items():
            grouped.setdefault(names[i], []).append(value)
        size = {name: (sum(v) if do in ("sum", "count") else None) for name, v in grouped.items()}
        by_time = label in ("month", "year")
        ordered = sorted(grouped, key=lambda n: n if by_time else -size[n]) if by_time or do in ("sum", "count") else list(grouped)
        lines = [f"{n}: {_work('sum' if do == 'count' else do, grouped[n])}" for n in ordered[:SHOWN_GROUPS]]
        what = "count" if do == "count" else f"{do} of {table.header[at]}"
        out = f"{what} for each {label}{scope}:\n" + "\n".join(lines)
        if len(ordered) > SHOWN_GROUPS:
            out += f"\n[{len(ordered) - SHOWN_GROUPS} more not shown]"
    elif do == "count":
        out = f"count{' where ' + about if about else ''}: {len(picked):,} of {len(table.rows):,} rows"
    else:
        values = _values(table, at, picked, do)
        result = _work(do, [v for _, v in values])
        out = f"{do} of {table.header[at]}{scope}: {result}"
        if do in ("min", "max"):
            best = (min if do == "min" else max)(v for _, v in values)
            ties = [i for i, v in values if v == best]
            out += f"\nFound in:\n{_listed(table, ties[:5])}" + (f"\n[{len(ties) - 5} more rows share it]" if len(ties) > 5 else "")
    return "\n".join([out, *dict.fromkeys(table.notes)])


def hint(name: str, args: dict, result: str) -> str:
    """Added to what the model reads after it opens a sheet with too many rows to add up by eye."""
    path = str((args or {}).get("path", ""))
    if name != "read_file" or documents.extension(path) not in TABLES or result.count("\n") < HINT_LINES:
        return ""
    return ("\n[To add up, count, average or filter these rows, call table_query. It reads every row; "
            "don't work it out from the lines above.]")
