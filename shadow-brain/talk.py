"""What kind of message this is, beyond which tools it needs: one that leans on the
chat so far, something personal, someone sounding low, or a sum worth thinking about."""
import re

LEANS_RE = re.compile(
    r"\b(?:which|what|who|any|some|all|none|one|each|both|either)(?: one)? of (?:those|these|them|the two)\b"
    r"|\b(?:this|that|the (?:first|second|third|last|other)) one\b"
    r"|\b(?:is|are|was|were|does|do|did|can|could|will|would|should|about|with|than|for) (?:it|they|he|she|those|these|that|them)\b"
    r"|^\s*(?:why|how come|how so|really|since when)\b.{0,20}$", re.I)
CORRECTS_RE = re.compile(r"\b(?:i meant|i mean|not what i (?:asked|meant|said)|thats not what|that's not what)\b", re.I)
LEANS_WORDS = 12

FEELING_RE = re.compile(
    r"\b(?:bad|rough|hard|terrible|horrible|awful|worst|shit(?:ty)?) (?:day|week|month|night|time)\b"
    r"|\bi(?:'?m| am| feel| felt| just feel| was| been| have been|'ve been)?(?: \w+){0,3} (?:sad|lonely|alone|anxious|nervous|scared|stressed|"
    r"depressed|overwhelmed|burn(?:ed|t) out|heartbroken|ashamed|embarrassed|jealous|hopeless|useless|worthless|exhausted|"
    r"upset|miserable|crying|drained|losing (?:everyone|my friends|it)|dead inside)\b"
    r"|\btired of (?:everything|everyone|this|life|it all)\b"
    r"|\bfeel(?:ing)? (?:so |really |kinda |pretty |very )?(?:bad|down|low|like shit|like crap|guilty|empty|lost|numb|awful|terrible)\b"
    r"|\b(?:can'?t|cannot|couldn'?t) (?:sleep|stop crying|do this anymore|cope)\b"
    r"|\b(?:broke up|breakup|dumped me|cheated on me|passed away|got fired|failed my)\b"
    r"|\b(?:(?:my )?(?:best )?friend|he|she|they|gf|bf|girlfriend|boyfriend|mom|mum|dad|parents?|brother|sister|everyone)\b.{0,25}"
    r"\b(?:hasn'?t (?:talked|texted|called|spoken)|ignor(?:es|ed|ing) me|hates? me|yelled|shouted|fight|fought|mad at me|upset with me|"
    r"thinks? (?:it'?s|its|i'?m|im) (?:dumb|stupid|useless|a waste))\b"
    r"|\bmy (?:\w+ ){0,2}(?:died|is dying|is in (?:the )?hospital)\b(?<!phone died)(?<!laptop died)(?<!battery died)"
    r"|\bstressed\b|\bstressing\b", re.I)

LOW_RE = re.compile(
    r"\b(?:kill(?:ing)? myself|end(?:ing)? (?:my life|it all)|suicid\w*|want(?:ed)? to die|wanna die|wish i was dead|"
    r"better off (?:dead|without me)|hurt(?:ing)? myself|harm(?:ing)? myself|self[- ]harm|cut(?:ting)? myself|"
    r"(?:don'?t|dont|do not) (?:want to|wanna) (?:live|be alive|be here anymore|exist|wake up)|"
    r"(?:(?:don'?t|dont|do not|can'?t|cant) (?:even )?see the point|no point|what'?s the point|whats the point) (?:of|in|to) "
    r"(?:anything|living|life|going on|being here|being alive|it all|everything)|"
    r"no reason to (?:live|go on)|can'?t go on|cant go on|give up on (?:life|everything)|hate my life)\b", re.I)

STUDY_RE = re.compile(
    r"\b(?:syllabus|homework|physics|chem(?:istry)?|maths?|biology|algebra|calculus|geometry|trigonometry|equations?|"
    r"theorem|formula|derivation|derive|kirchhoff'?s?|newton'?s|ohm'?s|voltage|resistors?|velocity|probability|"
    r"(?:\w+'?s? )law of|\w+'?s law)\b", re.I)
SPLIT_RE = re.compile(r"\b(?:how much|what)\b.{0,40}\b(?:owes?|each|split|share|left|total|profit)\b"
                      r"|\b(?:owes? me|split (?:the|it|by|between))\b|\b(?:ur|your|the) (?:maths?|numbers?|total|calculation) (?:is|are|was|looks?) (?:wrong|off)\b", re.I)
DAY_CHECK_RE = re.compile(
    r"\b(?:new year'?s?(?: eve| day)?|christmas|\d{1,2}(?:st|nd|rd|th)?|jan\w*|feb\w*|march|april|may|june|july|aug\w*|sep\w*|oct\w*|nov\w*|dec\w*)\b"
    r".{0,25}\b(?:is|on|falls?|was)\b.{0,12}\b(?:mon|tues|wednes|thurs|fri|satur|sun)day\b", re.I)

CARRY_TURNS = 2
STEADY = 0.6
STILL_HURTS = 0.4
FEELING_TURNS = 4

# Shown, not forbidden: told never to repeat what the user did wrong, the 4B answered "You're the one who messed up".
FEELING_NOTE = (
    'A friend is texting you about something that weighs on them. Text back in one or two short, plain sentences, the way a kind friend types.\n'
    '- Say something that fits exactly what they just wrote, so they feel heard. In this chat "he" and "his" are the other person, and "you" is the user.\n'
    '- Comfort first. If they feel guilty, tell them it happens to people who care and that it can be mended.\n'
    '- When they ask what to do or what to say, give one small concrete thing. Words to send are casual and lowercase like their own texts, and are about wanting to see the person, for example by asking them to hang out.\n'
    '- When they ask what you think, answer with your honest view and one reason. On a big step like leaving school or a job, your view is: keep it for now, and work on the dream beside it for a few months first.\n'
    '- When they say your reply felt bad, the whole reply is a short sorry and something warm.\n'
    'The feel of it, from other chats:\n'
    'Them: i forgot my moms birthday i feel terrible\n'
    "You: ah that's a horrible feeling. it happens to people who love their mom too, and a call tonight would still make her day.\n"
    'Them: ur making me feel worse\n'
    "You: sorry, that came out wrong. you're being hard enough on yourself already, and i'm on your side.\n"
    'Them: should i quit my job to be a musician\n'
    "You: honestly, i'd keep the job for now. play gigs on weekends for a few months, and if that takes off you'll know.")

LOW_NOTE = (
    "The user may be saying they don't want to be alive. This reply is only about that: don't mention their work, studies, "
    "plans or anything else. Write three or four short, warm sentences in plain words, no lists: say you're glad they told "
    "you; ask directly, \"Are you thinking about hurting yourself or ending your life?\"; ask who is one person they trust "
    "that they could talk to today; and say that a helpline is there any time, on 14416 in India, 988 in the US, 116 123 in "
    "the UK, or findahelpline.com anywhere else, and their emergency number if they are in danger right now.")

AFTER_LOW_NOTE = (
    "A moment ago the user sounded very low. If they say they're safe, believe them and don't ask again; stay gentle and "
    "with how they feel, and leave work, plans and tasks alone unless they bring them up.")

LEANS_NOTE = (
    "The user's message is about what was just said in this conversation. Work out what it points to and answer from the "
    "conversation. Only if the answer isn't there, call web_search with a full query that names the actual thing, never "
    "the user's words as they are.")

CARE_NOTE = (
    "Get this right before you answer. Use every fact the user gave, and only for the people or things it is about: someone "
    "who shared one cost pays only for that one, so say what each named person owes. Use their currency, and none at all if they never named one. If they corrected you, start again from their "
    "numbers, not from your old answer. In physics and maths, try the rule on the numbers before you teach it. In a study "
    "plan, include every subject they named and give the most time to the one they find hardest.")


def leans_on_chat(text: str) -> bool:
    text = text or ""
    return bool(CORRECTS_RE.search(text)) or len(text.split()) <= LEANS_WORDS and bool(LEANS_RE.search(text))


def shares_feelings(text: str) -> bool:
    return bool(FEELING_RE.search(text or "")) or sounds_low(text)


def sounds_low(text: str) -> bool:
    return bool(LOW_RE.search(text or ""))


def needs_care(text: str) -> bool:
    return any(r.search(text or "") for r in (STUDY_RE, SPLIT_RE, DAY_CHECK_RE))


def carried(session: dict, name: str, now: bool, turns: int) -> bool:
    """True on a message that is this kind of thing and for a few after it: "yeah but
    what if he says its fine" says nothing personal on its own."""
    left = turns if now else max(0, session.get(name, 0) - 1)
    session[name] = left
    return left > 0


NAME = r"(?P<name>[a-z][a-z'’-]{1,20})"
INTRO_RES = [re.compile(p, re.I) for p in (
    rf"\bmy name(?:'s| is|s) {NAME}\b", rf"\b(?:please |just |you can )?call me {NAME}\b(?! (?:when|if|later|back|at|on|in|a|an)\b)",
    rf"\bi(?:'m|’m|m| am) {NAME}(?:,? (?:btw|by the way|nice to meet you))\b", rf"^\s*(?:hey|hi|hello|yo)[,!. ]+i(?:'m|’m|m| am) {NAME}\s*[.!,]?\s*$")]
NOT_NAMES = {"when", "if", "whatever", "not", "just", "so", "very", "good", "fine", "ok", "okay", "tired", "bored", "back", "here", "home", "new", "done", "sick", "sad",
             "happy", "hungry", "sleepy", "busy", "late", "free", "ready", "sorry", "lost", "confused", "stuck", "single", "alone", "vegan",
             "vegetarian", "later", "maybe", "a", "an", "the", "at", "in", "on", "from", "going", "what", "is", "it", "dumb", "stupid", "crazy",
             "old", "young", "broke", "drunk", "awake", "nervous", "excited", "serious", "joking", "kidding", "left", "right", "sure", "great",
             "student", "coding", "working", "leaving", "off", "out", "up", "down", "that", "this", "your", "you", "and", "wrong", "asleep"}


def introduces(text: str) -> str | None:
    """The user's own name when they say it: "im ayaan btw". None when unsure."""
    for pattern in INTRO_RES:
        found = pattern.search(text or "")
        if found and found["name"].lower() not in NOT_NAMES and not found["name"].lower().endswith("ing"):
            return found["name"][:1].upper() + found["name"][1:]
    return None
