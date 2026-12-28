"""A time, number or date Shadow says came from the user has to be in what they said.

Asked "what time did i say i study", the 4B answered "until 10 pm" with nothing
of the sort anywhere. What counts is the text it was given, not how sure it sounds.
It checks that a detail exists, not that it is attached to the right thing."""

import re

ABOUT_YOU_RE = re.compile(
    r"\byou(?:'d|’d|'ve|’ve| had| have| two| both| also| already| never)*\s+"
    r"(?:\w{2,}ed|said|told|were|had|paid|spent|wrote|chose|got|set|went|made|thought|knew|bought|ate|met)\b", re.I)
TIME_RE = re.compile(r"\b(\d{1,2})(?::(\d\d))?\s?([ap])\.?m\b\.?", re.I)
DAY_RE = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)(?:uary|ruary|ch|il|e|y|ust|tember|t|ober|ember)?\b(?=\.?,?\s*\d)"
                    r"|(?<=\d )(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b"
                    r"|\b(mon|tues|wednes|thurs|fri|satur|sun)days?\b", re.I)
NUMBER_RE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
CODE_RE = re.compile(r"```.*?(?:```|\Z)|`[^`]*`|https?://\S+", re.S)
SENTENCE_RE = re.compile(r"(?<=[.!?])\s+|\n+")
TRIES = 1

SEEN = "The reply said you told it something that isn't in your chats ({made_up}). Asked the model again."
NUDGE = ("You wrote that the user said or did something with {made_up} in it, but that is nowhere in what they told you. "
         "Answer their message again using only what they really said, in their own details. If they never told you, say that "
         "plainly. Don't mention this check.")


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip(".") for n in NUMBER_RE.findall(text)}


def _has_time(hour: str, minutes: str | None, half: str, text: str) -> bool:
    late = int(hour) % 12 + (12 if half.lower() == "p" else 0)
    tail = f":{minutes}" if minutes and minutes != "00" else "(?::00)?"
    return bool(re.search(rf"\b{int(hour)}{tail}\s?{half}\.?m\b|\b0?{late}:{minutes or '00'}\b"
                          rf"|\b(?:at|by|till|til|until|around|from|to|after|before) {int(hour)}{tail}\b(?!\s?[ap]\.?m)"
                          rf"|\b{int(hour)}{tail} (?:in the|at night|o'?clock)", text, re.I))


def made_up(reply: str, known: str) -> list[str]:
    """The details in sentences about what the user said or did that nothing backs."""
    numbers, days = _numbers(known), {(a or b or c).lower() for a, b, c in DAY_RE.findall(known)}
    out = []
    for sentence in SENTENCE_RE.split(CODE_RE.sub(" ", reply)):
        if not ABOUT_YOU_RE.search(sentence):
            continue
        out += [m[0].strip(" .") for m in TIME_RE.finditer(sentence) if not _has_time(m[1], m[2], m[3], known)]
        rest = TIME_RE.sub(" ", sentence)
        out += [n for n in NUMBER_RE.findall(rest) if n.replace(",", "").rstrip(".") not in numbers]
        out += [m[0] for m in DAY_RE.finditer(rest) if (m[1] or m[2] or m[3]).lower() not in days]
    return list(dict.fromkeys(out))
