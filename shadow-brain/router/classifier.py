"""Decides which adapter(s) handle a message.
Laya or keywords, chosen in settings. Explicit phrases always add their route."""

import re
from router.keywords import classify_keywords
from settings import router_in_use

# Thresholds, tuned so the router leans toward plain chat when unsure
# rather than firing a tool-using adapter on a weak guess.
MIN_CONFIDENCE = 0.30      # below this, Laya basically has no idea → plain chat
BLEND_MARGIN = 0.10        # only add a 2nd adapter if it's within this of the top
RESEARCH_MIN = 0.45        # research is slow/privacy-sensitive, so it needs real confidence
IMAGE_MIN = 0.40           # with an image, text-only routing needs higher confidence

# Phrases that always force a route regardless of Laya.
EXPLICIT = {
    "research": ["look up", "look it up", "search the web", "search online", "google it",
                 "browse", "find online", "on the web", "search for",
                 "latest version", "latest release", "latest news", "current version",
                 "what version",
                 "exchange rate", "conversion rate", "stock price", "share price", "price of",
                 "prices of", "cost of living", "tuition", "colleges in", "colleges for", "college in", "universities in", "universities for",
                 "university in", "best colleges", "best universities", "flights to", "flights from",
                 "hotels in", "population of"],
    "system": ["disk space", "free space", "storage left", "space left", "my disk", "my drive",
               "my ram", "how much ram", "how much memory", "cpu usage", "my cpu", "my battery",
               "on this computer", "on my computer", "on this mac", "on my mac", "on this laptop",
               "on my laptop", "running processes", "what processes", "which processes",
               "what's running", "whats running", "uptime", "ip address", "my ip", "mac address",
               "this computer been on", "my wifi", "which port", "what port", "on port", "using port", "listening on",
               "spotify", "apple music", "play the song", "play a song", "play some music", "play music",
               "pause the music", "pause music", "next song", "skip this song", "skip the song", "previous song",
               "turn up the volume", "turn down the volume", "volume to", "mute the"],
    "mail": ["my email", "my emails", "my mail", "my inbox", "the inbox", "unread email", "unread mail",
             "new emails", "any emails", "an email", "email from", "emails from", "mail from", "email to",
             "reply to the email", "draft an email", "draft a reply", "send an email", "send a mail",
             "write an email", "did they reply", "did he reply", "did she reply", "check my mail", "check mail"],
    "calendar": ["my calendar", "my schedule", "my agenda", "on my calendar", "what's on today", "whats on today",
                 "what's on tomorrow", "whats on tomorrow", "what's on this week", "my meetings", "any meetings",
                 "my next meeting", "next meeting", "am i free", "am i busy", "do i have anything",
                 "what do i have today", "what do i have tomorrow", "what do i have on", "my events",
                 "meetings today", "meetings tomorrow", "busy tomorrow", "free tomorrow", "free on",
                 "to my calendar", "in my calendar", "add an event", "create an event", "new event",
                 "schedule a meeting", "set up a meeting", "book a meeting", "move my meeting",
                 "cancel my meeting", "delete the event", "reschedule"],
    "files": ["what kind of file", "what type of file", "type of file is", "file type of"],
    "notes": ["my notes", "my note", "in my note", "to my note", "a note", "the note", "take a note",
              "make a note", "note down", "note this", "jot down", "jot this", "shopping list", "grocery list",
              "my vault", "obsidian"],
    "reminders": ["remind me to", "remind me about", "remind me at", "remind me in", "remind me on", "remind me tomorrow",
                  "remind me every", "remind me when", "yaad dila", "every morning at", "every day at", "every evening at", "every night at",
                  "my routines", "a routine"],
    "people": ["her email is", "his email is", "their email is", "'s email is", "email address is", "email id is",
               "mail id is", "save contact", "add contact",
               "add a contact", "my contacts", "people i know", "who do i know", "add to people", "save her",
               "save him", "save them as", "who are my", "my friends", "my friend ", "my family",
               "my colleagues", "my coworkers", "my contact"],
}
FILE_WORDS = ["file", "folder", "directory"]
# "email vihaan to ..." is a command: no phrase list holds every name.
MAIL_COMMAND_RE = re.compile(
    r"^\s*(?:(?:hey|ok|okay|so|please|pls|can you|could you|will you)[\s,]+)*(?:e-?mail|mail)\s+"
    r"(?!(?:is|was|are|server|servers|address|addresses|id)\b)\w", re.I)
# Naming a file action is as explicit as "search the web". Laya splits its
# confidence six ways, so "read notes.md" scored under MIN_CONFIDENCE and
# arrived as plain chat with no file tools.
FILE_ACTION_RE = re.compile(
    r"\b(?:read|open|list|show|delete|remove|rename|move|copy|edit|create|write|save|find|search)\b"
    r".{0,40}?(?:\b(?:files?|folders?|director(?:y|ies)|workspace)\b|\b[\w\-]+\.(?:md|txt|py|js|ts|tsx|jsx|"
    r"json|csv|html|css|pdf|log|yaml|yml|toml|sh|ipynb|docx?|xlsx?)\b)"
    r"|\bwhat(?:'?s| is| are)? (?:in|inside) (?:the|my|this|that) (?:\w+ ){0,3}(?:folder|directory|workspace)\b"
    r"|\b(?:folder|directory|file)s? in (?:the|my) workspace\b", re.I)
# A message that names a file by name ("add up the temp column in data.csv")
# is about that file whatever the verb. Library names that look like files
# ("node.js") are not, and neither is anything inside a link.
NAMED_FILE_RE = re.compile(
    r"(?<![/\w.:-])[\w\-]+\.(?:md|txt|py|js|ts|tsx|jsx|json|csv|html|css|pdf|log|yaml|yml|toml|sh|"
    r"ipynb|docx?|xlsx?|zip)\b(?![/.\w])", re.I)
NOT_A_FILE_RE = re.compile(
    r"\b(?:node|next|nuxt|vue|three|express|d3|chart|deno|bun|p5|ember|backbone|angular|react|"
    r"solid|alpine|htmx|moment|socket\.io)\.js\b", re.I)


LINK_RE = re.compile(r"\b(?:https?://|www\.)\S+", re.I)


# A site named without https:// or www. ("what is inside ai.shdw.co.in?"). Laya
# read that as a file and sent it to the files adapter at 0.92. Endings that
# are also file types (.md, .py, .sh) are left out.
DOMAIN_RE = re.compile(
    r"(?<![\w@./-])(?:[a-z0-9-]+\.)+(?:com|org|net|io|ai|co|in|dev|app|me|xyz|gg|tv|edu|gov|uk|us|ca|au|de|"
    r"fr|jp|site|tech|info|page)\b(?![\w-]|\.\w)", re.I)


def named_sites(text: str) -> list[str]:
    """The pages a message names, as URLs, unless it names a file too."""
    text = text or ""
    if names_a_file(text):
        return []
    links = [m.rstrip(".,;:!?)'\"") for m in LINK_RE.findall(text)]
    domains = [m.group(0) for m in DOMAIN_RE.finditer(LINK_RE.sub("", text))]
    found = [u if u.lower().startswith("http") else "https://" + u for u in links + domains]
    return list(dict.fromkeys(found))


# Pointing at a site without naming it: "fetch the website", "open the link",
# or a bare "lookup" after a reply that gave one. The site comes from the chat.
REFERS_TO_SITE_RE = re.compile(
    r"\b(?:fetch|open|check|visit|read|look\s*(?:it\s*)?up|lookup|go to|browse|see)\b.{0,25}?"
    r"\b(?:website|site|link|page|url)\b"
    r"|^\s*(?:pls |please )?(?:look\s*(?:it\s*)?up|lookup|fetch it|open it|check it|read it)\s*(?:pls|please)?[.!?]*\s*$",
    re.I)


def refers_to_site(text: str) -> bool:
    return bool(REFERS_TO_SITE_RE.search(text or "")) and not names_a_file(text or "")


def names_a_file(text: str) -> bool:
    text = NOT_A_FILE_RE.sub("", LINK_RE.sub("", text))
    return bool(FILE_ACTION_RE.search(text) or NAMED_FILE_RE.search(text))

# Asking about the world, not about the user: "news on my job application"
# is private and must not reach a search engine (#5).
ABOUT_THE_WORLD_RE = re.compile(
    r"\b(?:news (?:about|on)|latest on|search (?:on|in)|try searching)\s+(?!my\b|our\b|me\b|us\b)", re.I)
# Anchored to the start: "I don't remember the filename" is not a memory save.
REMEMBER_RE = re.compile(
    r"^\s*(?:(?:hey|ok|okay|so|and|also|please|pls)[\s,]+)*"
    r"(?:remember|keep in mind|don'?t forget|do not forget|note this|note that)\b",
    re.I,
)


# What to buy changes every month; Laya sent "best phone under 30k rn" to the system tools.
SHOPPING_RE = re.compile(
    r"\bbest (?:\w+ ){1,4}(?:under|below|within|around|for) (?:rs\.? ?|[₹$€£])?\d[\d,]*\s?(?:k|lakh|rupees|rs|dollars|usd|inr)?\b"
    r"|\b(?:still )?worth (?:buying|it to buy)\b", re.I)


def is_remember(text: str) -> bool:
    return bool(REMEMBER_RE.match(text or ""))


# Asking to *see* something. Matched on the words, like the research phrases,
# because these tools are granted only when asked for: a small model given a
# list tool on every turn starts answering everything as a list.
CHART_RE = re.compile(r"\b(chart|graph|plot|visuali[sz]e)\b", re.I)
LIST_RE = re.compile(r"\b(list|top \d+|ranking|rank)\b", re.I)
# "list the files" is a job for list_dir; a list tool there invites a model to
# write a file listing from memory instead of reading the folder.
FILES_RE = re.compile(r"\b(files?|folders?|director(y|ies)|workspace)\b", re.I)
IMAGES_RE = re.compile(
    r"\b(pictures?|photos?|images?|pics?)\s+of\b"
    r"|\bshow me (?:a |an |some )?(?:pictures?|photos?|images?|pics?)\b"
    r"|\bwhat does .+ look like\b",
    re.I,
)

# The user set the form of the reply itself, which a card on screen can't follow.
EXACT_FORM_RE = re.compile(
    r"\bnumbered list\b|\bbullet(?:ed)?[- ](?:points?|list)\b|\bbullets\b|\b(?:in|with|give me|write|use) exactly \d+\b"
    r"|\b(?:just|only) the list\b|\bnothing (?:else|before|after)\b|\bno (?:other|extra) (?:text|words?)\b"
    r"|\b\d+ words? or (?:fewer|less)\b|\b(?:at most|under|max(?:imum)?|no more than|exactly) \d+ (?:words?|sentences?|lines?|characters?)\b"
    r"|\b(?:reply|answer|respond|output|return|give (?:me|it|them))\b.{0,40}\b(?:in|as) (?:valid |raw |a )?(?:json|yaml|csv|markdown)\b"
    r"|\bone per line\b|\bcomma[- ]separated\b|\b(?:don'?t|do not|never|without) (?:use|using|say|saying) the (?:word|letter)s?\b"
    r"|\beach (?:tip|item|line|point|one|bullet|sentence|answer|step) (?:must|should|has to|needs to)\b", re.I)


def exact_form(text: str) -> bool:
    return bool(EXACT_FORM_RE.search(text or ""))


QUIZ_RE = re.compile(
    r"\b(quiz(?:zes)?|mcqs?|multiple[- ]choice|practice questions|test me|test my knowledge)\b", re.I)


# Playing a particular song needs its link from the web: Spotify plays a
# track by its id and can't search by name from a script.
PLAY_SONG_RE = re.compile(
    r"\bplay\b(?!\s+(?:some\s+)?music\b|\s+it\b|\s+again\b|\s+(?:the\s+)?next\b).{1,80}?"
    r"\b(?:on|in|from|using)\s+(?:my\s+)?(?:spotify|apple music|youtube music)\b"
    r"|\bplay (?:the )?(?:song|track)\b", re.I)

# Maths the model would otherwise do in its head. "solve", "work out" and
# "evaluate" alone stay out (problems with a boss, the gym, an essay), as do
# - and / between digits (dates, ranges).
MATH_RE = re.compile(
    r"\b(calculate|compute|how much is|solve (?:for|the equation)|square root|"
    r"derivative|integral|integrate|differentiate|% of)\b|\d\s*(?:[+*^×÷]|\*\*)\s*\(?\d",
    re.I)

# "130 mugs at ₹84 each, 70% sold at ₹150": sums in a story, with nothing in it that says calculate.
AMOUNT_RE = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?")
MONEY_RE = re.compile(r"[₹$€£%]|\b(?:rs|rupees|dollars|euros|percent|profit|loss|discount|total|interest|average|each|per|bill|owes?|paid|spent|split|cost)\b", re.I)


def is_word_problem(text: str) -> bool:
    text = LINK_RE.sub("", text)
    return len(AMOUNT_RE.findall(text)) >= 3 and len(MONEY_RE.findall(text)) >= 2


# "write a msg to the group asking for the money", not a commit message or a message queue.
MESSAGE_RE = re.compile(
    r"\b(?:write|draft|type|make|give me|what (?:do|should|would) (?:i|you)(?: even)?)\b.{0,20}?\b(?<!commit )(?<!error )(?<!log )"
    r"(?:msg|message|text|texts|whatsapp|dm|caption|bio)\b(?! (?:file|box|field|editor|queue|broker|handler|parser|input|area))"
    r"(?: \w+){0,2}?\s+(?:to|for|him|her|them|asking|saying|telling)\b", re.I)

# Dates a small model would otherwise count out in its head.
_SPAN = r"(?:days?|weeks?|months?|years?|fortnights?)"
DATE_RE = re.compile(
    rf"\b(?:\d+|an?|one|two|three|four|five|six|seven|eight|nine|ten)\s+{_SPAN}\s+(?:after|from|before|ago|later|since|until|till)\b"
    rf"|\bhow (?:many {_SPAN}|long)\b.{{0,40}}\b(?:until|till|between|since|before|left|to go)\b"
    r"|\bwhat(?:'s| is)? (?:the )?(?:day|date|weekday)\b.{0,60}\b(?:is|was|were|will|does|did|falls?|be)\b"
    r"|\b(?:eve|day|christmas|diwali|\d{1,2}(?:st|nd|rd|th)?|january|february|march|april|may|june|july|august|september|october|november|december)"
    r" (?:is|falls|was|will be) (?:on )?(?:a )?(?:mon|tues|wednes|thurs|fri|satur|sun)day\b", re.I)

# A video on this computer. A link is left out: watch_video reads files only.
VIDEO_RE = re.compile(r"\.(?:mp4|mov|m4v|mkv|webm|avi|3gp)\b|\b(?:videos?|footage|screen recordings?)\b", re.I)

SKILL_RE = re.compile(r"\b(add|install|get|download|find|search\s+(?:up|for)|look\s+up)\b.{0,60}\bskills?\b",
                      re.IGNORECASE)


def display_tools(text: str, has_images: bool = False) -> list[str]:
    """The on-screen tools this message asks for, if any."""
    text = text or ""
    wanted = []
    if LIST_RE.search(text) and not FILES_RE.search(text) and not exact_form(text):
        wanted.append("show_list")
    if CHART_RE.search(text):
        # A chart is numbers, and the numbers usually live on the web. Asked
        # for in plain chat, the model had nothing to draw it from and
        # (rightly) refused rather than inventing them.
        wanted += ["show_chart", "web_search"]
    if QUIZ_RE.search(text):
        wanted.append("show_quiz")
        if LINK_RE.search(text):
            wanted.append("fetch_url")
    # With a picture attached, "image" is about that picture.
    if not has_images and IMAGES_RE.search(text):
        wanted.append("show_images")
    if MATH_RE.search(text) or is_word_problem(text):
        wanted.append("calculate")
    if DATE_RE.search(text):
        wanted.append("date_math")
    if SKILL_RE.search(text):
        wanted += ["web_search", "add_skill"]
    if VIDEO_RE.search(LINK_RE.sub("", text)):
        wanted += ["watch_video", "find_files"]
    if PLAY_SONG_RE.search(text) and "web_search" not in wanted:
        wanted.append("web_search")
    return wanted


def _decide(probs: dict) -> list[str]:
    """Turn Laya's probabilities into a list of adapters (may be empty = chat)."""
    ranked = sorted(probs.items(), key=lambda kv: kv[1], reverse=True)
    (top, p1), (second, p2) = ranked[0], ranked[1]

    # Too unsure overall → plain chat, no tools.
    if p1 < MIN_CONFIDENCE:
        return []

    # 'chat' winning means no adapter is needed.
    if top == "chat":
        return []

    picked = [top]

    # Blend in a second adapter only if it's genuinely close AND not chat.
    if second != "chat" and (p1 - p2) < BLEND_MARGIN:
        picked.append(second)

    # Research is expensive, so drop it unless it cleared its own higher bar.
    picked = [r for r in picked if r != "research" or probs.get("research", 0) >= RESEARCH_MIN]
    return picked


COMPOSE_RE = re.compile(r"\b(?:send|write|draft|shoot|drop)\b.{0,25}\b(?:e-?mail|mail)\b", re.I)
READING_MAIL_RE = re.compile(r"\b(?:repl(?:y|ied|ies)|inbox|unread|received|got|sent me|from)\b", re.I)


def writes_mail(text: str) -> bool:
    """Asks for a new email to be written, as against reading or answering one."""
    return bool(MAIL_COMMAND_RE.search(text) or COMPOSE_RE.search(text)) and not READING_MAIL_RE.search(text)


# The user's own reminders, not a reminder app to build or a reminder email to write.
REMINDER_RE = re.compile(
    r"\breminders?\b(?!\s+(?:app|script|bot|website|page|program|code|function|feature|component|system|e-?mail|mail|"
    r"letter|message)\b)", re.I)


def _explicit_routes(text: str) -> list[str]:
    lowered = text.lower()
    routes = []
    for route, phrases in EXPLICIT.items():
        if any(p in lowered for p in phrases) or (
                route == "research" and (ABOUT_THE_WORLD_RE.search(text) or SHOPPING_RE.search(text))) or (
                route == "reminders" and REMINDER_RE.search(text)):
            if route == "research" and any(w in lowered for w in FILE_WORDS) and "web" not in lowered:
                continue
            routes.append(route)
    if MAIL_COMMAND_RE.search(text) and "mail" not in routes:
        routes.append("mail")
    return routes


def with_files(decision: dict, text: str) -> dict:
    """A message with files attached is about them, so it gets the file tools.
    "Summarise this" can score as research; the web is used only if the words
    ask for it."""
    asked = _explicit_routes(text)
    kept = [a for a in decision["adapters"] if a == "coding" or a in asked]
    return {**decision, "adapters": ["files", *(a for a in kept if a != "files")], "method": decision["method"] + "+attached"}


COMFORT_MIN = 0.5
KIND_MIN = 0.60
# A plan for a trip reads as a big build at 0.83, so away from a coding route it takes more.
BIG_BUILD_ALONE = 0.90
NUMBER_RE = re.compile(r"\d[\d,.]*")
BIG_BUILD_RE = re.compile(
    r"\b(?:build|make|create|code|develop|write)\b.{0,40}\b(?:clone|(?:full|entire|whole|complete)\b.{0,30}\b(?:app|website|site|game|system|platform|store))\b"
    r"|\b(?:build|make|create|code|develop)\b.{0,40}\b(?:app|website|site|game|system|platform)\b.{0,20}\bwith\b.*(?:,| and )", re.I)


def _kind(text: str, probs: dict, routes: dict) -> str:
    """What the message is, trusted only where the route agrees: "tell me who won"
    scores as personal, and routes to research."""
    top, route = max(probs, key=probs.get), max(routes, key=routes.get)
    sure = probs[top]
    if top == "bigbuild":
        return top if sure >= (KIND_MIN if route == "coding" else BIG_BUILD_ALONE) else "ordinary"
    numbers = len(NUMBER_RE.findall(text))
    if top == "careful" or numbers >= 3 and route != "coding":
        return "careful"
    if top == "personal":
        return top if sure >= KIND_MIN and route == "chat" else "ordinary"
    return top


def classify_detailed(text: str, previous: str | None = None, has_images: bool = False) -> dict:
    # A "remember ..." message is a memory save — never route it to a tool adapter.
    if is_remember(text):
        return {"adapters": [], "method": "remember", "probabilities": None, "ms": 0}

    result = None
    if router_in_use() == "laya":
        try:
            from router.laya_router import predict_comfort, predict_kind, predict_routes
            probs, ms = predict_routes(text, previous)
            result = {"adapters": _decide(probs), "method": "laya",
                      "probabilities": probs, "ms": round(ms)}
            if not has_images:
                result["kind"] = _kind(text, predict_kind(text, previous), probs)
                result["comfort"] = round(predict_comfort(text, previous), 2)
                if result["kind"] == "personal" and result["comfort"] < COMFORT_MIN:
                    result["kind"] = "ordinary"
        except Exception as e:
            print(f"[router] Laya failed, falling back to keywords: {e}")

    if result is None:
        route = classify_keywords(text)
        result = {"adapters": [route] if route else [], "method": "keywords",
                  "probabilities": None, "ms": 0}
        if BIG_BUILD_RE.search(text):
            result["kind"] = "bigbuild"

    # With an image, the question is usually about the picture → be stricter,
    # and never auto-route to research (the model should look first).
    if has_images and result["probabilities"]:
        if max(result["probabilities"].values()) < IMAGE_MIN:
            result["adapters"] = []
        result["adapters"] = [a for a in result["adapters"] if a != "research"]
        result["method"] += "+image"

    # Splitting a bill or wording a text to friends is for Shadow itself, not the web or a file.
    if is_word_problem(text):
        result["adapters"] = [a for a in result["adapters"] if a != "research"]
    if MESSAGE_RE.search(text):
        result["adapters"] = [a for a in result["adapters"] if a not in ("coding", "files", "research")]

    if names_a_file(text) and "files" not in result["adapters"]:
        result["adapters"].append("files")
        result["method"] += "+explicit"

    # A named site is read from the web, unless the message is building something with it.
    if (named_sites(text) or refers_to_site(text)) and not {"coding", "system"} & set(result["adapters"]):
        result["adapters"] = [a for a in result["adapters"] if a != "files"]
        if "research" not in result["adapters"]:
            result["adapters"].append("research")
            result["method"] += "+site"

    # Explicit "search/look up" always wins.
    for route in _explicit_routes(text):
        if route not in result["adapters"]:
            result["adapters"].append(route)
            result["method"] += "+explicit"

    return result
