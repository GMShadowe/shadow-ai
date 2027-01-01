"""Whether an answer keeps to the form the user set, counted here.

Told "5 words or fewer" the 4B writes seven and can't tell, however the prompt
puts it. So the parts that can be counted are, and it is shown the lines that
broke a rule. Only rules stated plainly enough to be sure of are checked."""
import re

ITEM = re.compile(r"\s*(?:\d+[.)]|[-*•])\s+(.*\S)")
NUMBER_WORDS = {w: i for i, w in enumerate("one two three four five six seven eight nine ten".split(), 1)}
N = r"(\d+|" + "|".join(NUMBER_WORDS) + ")"
MOST_WORDS = re.compile(rf"\b{N} words? or (?:fewer|less)\b|\b(?:at most|no more than|max(?:imum)?(?: of)?|up to) {N} words?\b", re.I)
UNDER_WORDS = re.compile(rf"\b(?:under|less than|fewer than) {N} words?\b", re.I)
EXACT_WORDS = re.compile(rf"\bexactly {N} words?\b", re.I)
PER_ITEM = re.compile(r"\beach\b|\bevery (?:one|item|line|point|tip|bullet)\b|\bper (?:item|line|point|bullet)\b", re.I)
COUNT = re.compile(rf"\bexactly {N}\s+(?!words?\b|sentences?\b|lines?\b|characters?\b|letters?\b)[a-z]", re.I)
LIST = re.compile(r"\b(?:list|numbered|bullet(?:s|ed)?)\b", re.I)
BANNED = re.compile(
    r"\b(?:without (?:using|saying)|(?:don'?t|do not|never|not) (?:use|say|contain|include|mention)) (?:the )?"
    r"(?:words? (?:\"([^\"]+)\"|“([^”]+)”|'([^']+)')|word (?!for\b|that\b|of\b|in\b|count\b|limit\b)([\w-]+))", re.I)
ALONE = re.compile(r"\bnothing (?:else|before|after)\b|\b(?:just|only) the list\b|\bno (?:other|extra) (?:text|words?)\b", re.I)
CODE = re.compile(r"```")

NUDGE = ("Your answer breaks the rules the user set for it: {problems}. Write the whole answer again with that fixed and every "
         "other rule kept. Write only the answer: don't mention the mistake, the rules or this message.")
SEEN = "The answer didn't keep to the form asked for: {problems}. Asked the model to write it again."
TRIES = 3


def _count(found: re.Match | None) -> int | None:
    word = next((g for g in found.groups() if g), None) if found else None
    return None if word is None else NUMBER_WORDS.get(word.lower()) or int(word)


def _words(text: str) -> int:
    return len([w for w in text.split() if re.search(r"\w", w)])


def problems(question: str, answer: str) -> list[str]:
    question, answer = question or "", (answer or "").strip()
    if not answer or CODE.search(answer):
        return []
    lines = [line for line in answer.splitlines() if line.strip()]
    marked = [(len(line) - len(line.lstrip()), m[1].replace("*", "")) for line in lines if (m := ITEM.match(line))]
    # Points under a point aren't items of their own.
    items = [text for indent, text in marked if indent == min(i for i, _ in marked)]
    wants_list = bool(LIST.search(question))
    out = []

    count = _count(COUNT.search(question))
    if wants_list and items and count and len(items) != count:
        out.append(f"it has {len(items)} items and they asked for exactly {count}")

    exact, under = _count(EXACT_WORDS.search(question)), _count(UNDER_WORDS.search(question))
    most = exact or _count(MOST_WORDS.search(question)) or (under - 1 if under else None)
    if most:
        each = items if PER_ITEM.search(question) else [] if wants_list else [answer]
        for text in each:
            size = _words(text)
            if size > most or (exact and size != exact):
                name = "the answer" if text == answer else f"\"{text[:80]}\""
                out.append(f"{name} is {size} words, and the limit is {'exactly ' if exact else ''}{most}")

    for found in BANNED.finditer(question):
        word = next(g for g in found.groups() if g)
        if re.search(rf"(?<!\w){re.escape(word)}(?:e?s|e?d|ing|ers?)?(?!\w)", answer, re.I):
            out.append(f"it uses the word \"{word}\"")

    extra = [line for line in lines if not ITEM.match(line)]
    if wants_list and items and extra and ALONE.search(question):
        out.append(f"it has text outside the list (\"{extra[0].strip()[:60]}\")")
    return out[:6]
