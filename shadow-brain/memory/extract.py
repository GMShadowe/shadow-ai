"""Extracts durable facts worth remembering from a turn.
Used for "remember ..." and, when it is on, auto-memory. Kept deliberately strict."""

import json
import re
from datetime import date, timedelta

import providers
import usage
from config import load_tier_config
from router.classifier import REMEMBER_RE

PROMPT = """You decide what is worth remembering long-term about the user, from one message.

Remember ONLY durable facts about the user: their name, what they do, their
preferences, their projects, their tools, ongoing goals.

Do NOT remember: one-off requests, questions, small talk, anything about you
(the assistant), or temporary things ("open this file").

User message: "{text}"

Reply with a JSON array. Each item is {{"fact": "...", "core": true|false}},
the fact short and in third person ("Uses Python", "Building an app called
Shadow"). core is true only for who the user is: their name, where they live,
what they do or study, and how they want replies written. Everything else is
false. If nothing is worth remembering, reply with an empty array [].
Reply with ONLY the JSON array, nothing else."""


ASKED_PROMPT = """The user asked their assistant to remember something.
Write down everything they want kept, as short facts in third person about the
user, so each one still makes sense on its own months from now. Keep every name,
number and date they gave, exactly as written.

User message: "{text}"

Reply with a JSON array. Each item is {{"fact": "...", "core": true|false}}. core is
true only for who the user is: their name, where they live, what they do or
study, and how they want replies written. Reply with ONLY the JSON array."""

# At least one: allowed to answer [], the 4B did so for every message, a locker code included.
ASKED_FORMAT = {"type": "array", "minItems": 1, "maxItems": 5, "items": {
    "type": "object", "properties": {"fact": {"type": "string"}, "core": {"type": "boolean"}}, "required": ["fact", "core"]}}


REPLACE_PROMPT = """A new fact about the user was just learned:
"{new}"

Facts already remembered:
{old}

Which remembered facts does the new fact make untrue or out of date? Only a
fact about the same thing that now has a different answer: a new city, a new
job, a changed preference. A fact that is only related, or still true beside
the new one, is not out of date. Reply with a JSON array of their numbers, or
[] if none. Reply with ONLY the JSON array."""


class Fact(str):
    """A fact's text, carrying whether the model thought it core."""
    core = False


def _fact(item) -> Fact | None:
    text, core = (item.get("fact"), item.get("core") is True) if isinstance(item, dict) else (item, False)
    if not isinstance(text, str) or not text.strip():
        return None
    fact = Fact(text.strip())
    fact.core = core
    return fact


def _ask(cfg: dict, prompt: str, fmt: dict | None = None) -> str:
    messages = [{"role": "user", "content": prompt}]
    if cfg.get("kind") == "byok":
        from model import _record

        usage.check(cfg, 0)
        text = ""
        for chunk in providers.openai_stream(cfg, messages, None, 0):
            text += chunk.message.content or ""
            if chunk.usage is not None:
                _record(cfg, chunk.usage)
        return text
    resp = providers.ollama_chat(cfg["base_model"], messages, temperature=0, **({"fmt": fmt} if fmt else {}))
    return resp.message.content or ""


def extract_facts(user_text: str, tier: str | None = None) -> list[Fact]:
    return _extract(PROMPT.format(text=user_text[:800]), tier)


MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
DAY_RE = re.compile(rf"(?<!last )(?<!every )\b(?:(today|tonight|tomorrow)|({'|'.join(DAYS)})|the (\d{{1,2}})(?:st|nd|rd|th)\b"
                    rf"(?! (?:of )?{MONTH}\b))\b", re.I)


def _with_dates(text: str, today: date) -> str:
    """"the 5th" said on 28 December is 5 January; the 4B wrote 5 December."""
    def dated(m: re.Match) -> str:
        near, weekday, number = m[1], m[2], m[3]
        # A month named just before ("january the 5th") already says which one.
        if number and re.search(rf"\b{MONTH} $", text[:m.start()], re.I):
            return m[0]
        ahead = range(1 if (near or "").lower() == "tomorrow" else 0, 63)
        for day in (today + timedelta(days=n) for n in ahead):
            if near or weekday and DAYS[day.weekday()] == weekday.lower() or number and day.day == int(number):
                return f"{'' if weekday or number else 'on '}{day.strftime('%A')} {day.day} {day.strftime('%B %Y')}"
        return m[0]
    return DAY_RE.sub(dated, text)


def asked_facts(user_text: str, tier: str | None = None) -> list[Fact]:
    """They said "remember", so what is worth keeping is already decided: judged as
    durable facts, "my exam is on the 5th" was thrown away and nobody was told."""
    words = REMEMBER_RE.sub("", user_text).strip(" ,:.-")
    # "remember this?" and "remember when we met?" ask something; there is nothing in them to keep.
    if words.endswith("?") or len(words.split()) < 2:
        return []
    prompt = ASKED_PROMPT.format(text=_with_dates(user_text[:800], date.today()))
    return _extract(prompt, tier, ASKED_FORMAT) or [Fact(f"The user asked to remember: {words}")]


def _extract(prompt: str, tier: str | None, fmt: dict | None = None) -> list[Fact]:
    try:
        cfg = load_tier_config(tier)
        content = _ask(cfg, prompt, fmt).strip()
    except Exception as e:
        print(f"[memory] fact extraction failed: {type(e).__name__}: {e}")
        return []
    facts = _array(content, "fact extraction")
    return [f for f in map(_fact, facts) if f][:5]


def _array(content: str, what: str) -> list:
    start, end = content.find("["), content.rfind("]")
    if start == -1 or end == -1:
        print(f"[memory] {what} got no JSON array back: {content[:120]!r}")
        return []
    try:
        items = json.loads(content[start:end + 1])
    except ValueError as e:
        print(f"[memory] {what} got unreadable JSON ({e}): {content[:120]!r}")
        return []
    return items if isinstance(items, list) else []


def outdated(fact: str, candidates: list[dict], tier: str | None = None) -> list[dict]:
    """Which of the candidates the new fact corrects, decided by the turn's model."""
    if not candidates:
        return []
    old = "\n".join(f"{i}. {c['text']}" for i, c in enumerate(candidates, 1))
    try:
        content = _ask(load_tier_config(tier), REPLACE_PROMPT.format(new=fact, old=old))
    except Exception as e:
        print(f"[memory] couldn't check what the new fact replaces, keeping both: {type(e).__name__}: {e}")
        return []
    picked = {n for n in _array(content, "the replace check") if isinstance(n, int) and not isinstance(n, bool)}
    return [c for i, c in enumerate(candidates, 1) if i in picked]
