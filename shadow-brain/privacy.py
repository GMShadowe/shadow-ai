"""What can leave this computer, and what is kept on it.

Shadow's promise is that everything is local, so the exceptions have to be
visible. This builds that list from the real tool states and the real files
on disk — nothing here is hardcoded optimism.
"""

import os

import custom
import feedback
import feedback_send
import preview
import routines
import usage
from memory import recent
from assistants import ASSISTANTS_DIR, STATE_PATH, active_id, chats_db_path, get_profile, images_dir, memory_db_path, videos_dir
from settings import SETTINGS_PATH, get_settings
from tools import undo_copy
from tools.state import offline, tool_state


def _size(path: str) -> int:
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _dir_size(path: str) -> tuple[int, int]:
    """Returns (total bytes, file count). Missing folder counts as empty."""
    total = count = 0
    for root, _dirs, files in os.walk(path):
        for name in files:
            total += _size(os.path.join(root, name))
            count += 1
    return total, count


def _lines(path: str) -> int:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())
    except OSError:
        return 0


def _mail_row(off: bool) -> dict:
    from connectors import mail
    try:
        acct = mail.public()
    except mail.MailError as e:
        acct, broken = None, str(e)
    else:
        broken = None
    if broken:
        active, reason, host = False, broken, "your mail server"
    elif not acct:
        active, reason, host = False, "No mail account added", "your mail server"
    elif off:
        active, reason, host = False, "Offline mode is on", f"{acct['imap_host']}, {acct['smtp_host']}"
    else:
        active, reason, host = (True, f"When you ask about {acct['address']}; sending asks you first",
                                f"{acct['imap_host']}, {acct['smtp_host']}")
    return {"id": "mail", "label": "mail", "host": host,
            "what": "Reads, drafts and sends mail on your own account, straight to your mail server. "
                    "Never with a model that sends the conversation out.",
            "active": active, "reason": reason, "state": None}


def _calendar_row(off: bool) -> dict:
    from connectors import calendars
    try:
        held = calendars.public()
    except calendars.CalendarError as e:
        held, broken = [], str(e)
    else:
        broken = None
    host = ", ".join(calendars.hosts()) or "your calendar's server"
    if broken:
        active, reason = False, broken
    elif not held:
        active, reason = False, "No calendar added"
    elif off:
        active, reason = False, "Offline mode is on"
    else:
        names = ", ".join(c["name"] for c in held)
        active, reason = True, f"When you ask about your plans ({names}); read-only"
    return {"id": "calendar", "label": "calendar", "host": host,
            "what": "Reads your calendars through their private iCal addresses, straight from their servers. "
                    "Never with a model that sends the conversation out.",
            "active": active, "reason": reason, "state": None}


def outbound(log_path: str) -> list[dict]:
    """Every call that can reach the internet, and whether it can happen now."""
    profile = get_profile()
    off = offline()
    location = (profile.get("location") or "").strip()

    def tool_row(name: str, host: str, what: str) -> dict:
        state = tool_state(name, profile)
        if off:
            active, reason = False, "Offline mode is on"
        elif state == "off":
            active, reason = False, "Turned off in Tools"
        elif state == "ask":
            active, reason = True, "Asks you first, every time"
        else:
            active, reason = True, "On"
        return {"id": name, "label": name, "host": host, "what": what,
                "active": active, "reason": reason, "state": state}

    rows = [
        tool_row("web_search", "duckduckgo.com", "Sends your search words to DuckDuckGo."),
        tool_row("fetch_url", "the page you ask for", "Requests one page and reads its text."),
        tool_row("http_request", "the address it is given", "Can send data, so it asks before running."),
        tool_row("show_images", "duckduckgo.com, then the image hosts",
                 "Sends your picture search to DuckDuckGo; the brain fetches the thumbnails, not your browser."),
    ]

    if off:
        weather_active, weather_reason = False, "Offline mode is on"
    elif not location:
        weather_active, weather_reason = True, "Only when you ask the weather in a place you name"
    else:
        weather_active, weather_reason = True, (f"Sends '{location}' once an hour, and any place "
                                                "you ask the weather in")
    import stt
    if not stt.available():
        stt_active, stt_reason = False, "Speech to text isn't installed"
    elif stt.model_cached():
        stt_active, stt_reason = False, "Already downloaded — never fetched again"
    elif off:
        stt_active, stt_reason = False, "Offline mode is on"
    else:
        stt_active, stt_reason = True, f"One download of the {stt.status()['model']} model, then never again"
    rows.append({
        "id": "speech_model", "label": "speech model", "host": "huggingface.co",
        "what": "Downloads the whisper weights the first time you use voice mode.",
        "active": stt_active, "reason": stt_reason, "state": None,
    })

    import tts
    if not tts.available():
        tts_active, tts_reason = False, "Text to speech isn't installed"
    elif tts.model_cached():
        tts_active, tts_reason = False, "Already downloaded — never fetched again"
    elif off:
        tts_active, tts_reason = False, "Offline mode is on"
    else:
        tts_active, tts_reason = True, f"One download of the {tts.VOICE_NAME} voice, then never again"
    rows.append({
        "id": "voice_model", "label": "voice", "host": "huggingface.co",
        "what": "Downloads the piper voice the first time Shadow speaks in voice mode.",
        "active": tts_active, "reason": tts_reason, "state": None,
    })

    rows.append(_mail_row(off))
    rows.append(_calendar_row(off))
    from newspaper import feeds
    rows.append({
        "id": "newspaper", "label": "newspaper", "host": ", ".join(feeds.hosts()),
        "what": "Reads public news feeds and the photos of the stories it picks, only when you ask for the paper. "
                "Your location, if set, goes to Google News as the search for local stories.",
        "active": not off, "reason": "Offline mode is on" if off else "Only when you ask for the paper",
        "state": None,
    })

    from router import laya_router
    from settings import router_in_use
    if laya_router.model_cached():
        laya_active, laya_reason = False, "Already downloaded — never fetched again"
    elif off:
        laya_active, laya_reason = False, "Offline mode is on"
    elif router_in_use() != "laya":
        laya_active, laya_reason = False, "Not used: routing is by keywords"
    else:
        laya_active, laya_reason = True, "One download of the router, pinned and checked, then never again"
    rows.append({
        "id": "router_model", "label": "router", "host": "huggingface.co",
        "what": "Downloads the Laya router the first time Shadow routes a message.",
        "active": laya_active, "reason": laya_reason, "state": None,
    })

    # Downloading a model. Ollama itself is local, but a pull fetches the
    # weights from Ollama's registry, so it belongs on this list. Nothing is
    # downloaded unless the user asks for it in setup or Settings.
    rows.append({
        "id": "model_pull", "label": "model download", "host": "registry.ollama.ai",
        "what": "Downloads a model's weights when you ask for one. Sends no conversation.",
        "active": not off,
        "reason": "Offline mode is on" if off else "Only when you start a download",
        "state": None,
    })

    rows.append({
        "id": "skill_download", "label": "skill downloads", "host": "the link you paste",
        "what": ("Downloads a skill and the files beside it when you add one from a link, or when you ask "
                 "Shadow to add one (it asks first). For a GitHub repo it asks api.github.com for the "
                 "file list. Sends no conversation."),
        "active": not off,
        "reason": "Offline mode is on" if off else "Only when a skill is added from a link",
        "state": None,
    })

    rows.append({
        "id": "feedback", "label": "feedback", "host": feedback_send.HOST,
        "what": ("Sends what you write in Send feedback to the people who make Shadow, and this computer's details "
                 "or Shadow's log only if you tick them. The form shows all of it first."),
        "active": not off,
        "reason": "Offline mode is on" if off else "Only when you press Send",
        "state": None,
    })

    rows.append({
        "id": "open_url", "label": "links Shadow opens", "host": "the site in the link",
        "what": ("Opens a link in your browser when Shadow uses open_url, so your browser contacts that "
                 "site. On a turn that read web content it asks first."),
        "active": not off,
        "reason": "Offline mode is on: only links on this computer open" if off else "Only when Shadow opens a link",
        "state": None,
    })

    rows.append({
        "id": "weather", "label": "weather", "host": "wttr.in",
        "what": "Looks up the weather for the location in your profile, or a place you ask about.",
        "active": weather_active, "reason": weather_reason, "state": None,
    })

    # Link previews: a reply with links in it asks those sites for their
    # title, description and image. It happens here rather than in the
    # browser so the sites never see the user's own address.
    counts = preview.summary()
    if off:
        preview_active, preview_reason = False, "Offline mode is on"
    else:
        preview_active = True
        preview_reason = (f"When a reply has links in it ({counts['fetched']} fetched so far, "
                          f"{counts['cached']} cached)")
    rows.append({
        "id": "link_preview", "label": "link previews", "host": "the sites you link to",
        "what": ("Asks each linked page for its title, description and image, and fetches that image "
                 "through Shadow so the site never sees your address."),
        "active": preview_active, "reason": preview_reason, "state": None,
    })

    # A BYOK model is the biggest exception there is: not a search term or a
    # location, but the conversation itself - files that were read, tool
    # results, images. Every configured endpoint is listed whether or not it
    # is the one in use, because any of them can be picked per message.
    import custom
    selected = profile.get("model")
    for endpoint in custom.byok_endpoints():
        in_use = endpoint["id"] == selected
        if off:
            active, reason = False, "Offline mode is on"
        elif in_use:
            active, reason = True, "Selected as this assistant's model"
        else:
            active, reason = True, "Configured; whenever you pick it for a message"
        rows.append({
            "id": endpoint["id"],
            "label": f"{endpoint['label']} (your own endpoint)",
            "host": endpoint["host"],
            "what": (f"Sends your whole conversation to this endpoint as {endpoint['model']} - "
                     "messages, files Shadow read, tool results and any images. "
                     "Shadow counts the tokens it reports back and keeps that count here."),
            "active": active, "reason": reason, "state": None,
        })
    return rows


def _custom_detail() -> str:
    """Says an API key is stored without ever showing it."""
    try:
        models = custom.public()
    except custom.CustomError:
        return "The file is there but can't be read."
    if not models:
        return "No models of your own yet."
    local = sum(1 for m in models if m["kind"] == "byom")
    remote = [m for m in models if m["kind"] == "byok"]
    bits = []
    if local:
        bits.append(f"{local} of your own Ollama models")
    if remote:
        bits.append(f"{len(remote)} endpoint(s) with an API key stored here, readable only by you")
    return ". ".join(bits) + "."


def _usage_detail() -> str:
    """What the token counts amount to. Tokens only - Shadow never guesses at
    a price, because rates differ per provider and a wrong number is worse
    than none."""
    counts = usage.all_summaries()
    if not counts:
        return "Nothing counted yet; this appears once you use an endpoint of your own."
    live = {mid: c for mid, c in counts.items() if c["total"] or c["calls"]}
    if not live:
        return "Nothing counted yet."
    total = sum(c["total"] for c in live.values())
    partial = any(c["partial"] for c in live.values())
    note = " Some calls reported no usage, so the real figure is higher." if partial else ""
    return (f"{total:,} tokens across {len(live)} endpoint(s). Counts only, never prices, "
            f"and nothing leaves this computer.{note}")


def _feedback_detail() -> str:
    counts = feedback.stats()
    if counts.get("unreadable"):
        return "The file is there but can't be read."
    if not counts["total"]:
        return "No replies rated yet."
    return (f"{counts['up']} liked, {counts['down']} disliked, "
            f"{counts['with_reason']} with a reason. Kept for tuning.")


def _notes_row() -> dict:
    from tools import notes

    path = notes.folder()
    count = sum(1 for _ in notes._notes(path)) if os.path.isdir(path) else 0
    picked = bool(get_profile().get("notes_folder"))
    detail = (f"{count} note(s) in a folder you picked. Shadow reads and writes them there; they aren't Shadow's "
              "to delete." if picked else f"{count} note(s), as markdown files. Deleted with the assistant.")
    return {"id": "notes", "label": "Notes", "path": path, "bytes": _dir_size(path)[0], "detail": detail}


def _people_row(aid: str) -> dict:
    from tools import people

    path = people._path(aid)
    try:
        detail = f"{len(people.load(aid))} person(s): a name, a short brief and an email used only to mail them."
    except people.PeopleError as e:
        detail = str(e)
    return {"id": "people", "label": "People", "path": path, "bytes": _size(path), "detail": detail}


def storage(log_path: str) -> list[dict]:
    """The files Shadow keeps, with their real sizes."""
    from memory import long_term

    import review
    from tools import files

    images_bytes, images_count = _dir_size(images_dir())
    videos_bytes, videos_count = _dir_size(videos_dir())
    backups_bytes, backups_count = _dir_size(files.BACKUP_DIR)
    undo_bytes, undo_count = _dir_size(undo_copy._dir())
    import skills
    skills_bytes, _ = _dir_size(skills.ADDED_DIR)
    aid = active_id()
    rows = [
        {"id": "chats", "label": "Chats", "path": chats_db_path(),
         "bytes": _size(chats_db_path()), "detail": "Every conversation you've kept."},
        {"id": "memory", "label": "Long-term memory", "path": memory_db_path(),
         "bytes": _size(memory_db_path()),
         "detail": f"{long_term.count()} remembered fact(s), stored as embeddings."},
        {"id": "recent", "label": "Your last chats", "path": recent._path(aid),
         "bytes": _size(recent._path(aid)),
         "detail": f"{len(recent.load(aid))} short summary(ies). A new chat is told about the last two."},
        {"id": "review", "label": "Quiz questions to go over", "path": review.path(aid),
         "bytes": _size(review.path(aid)),
         "detail": "The ones you got wrong. Deleted with the chat they came from."},
        _notes_row(),
        _people_row(aid),
        {"id": "routines", "label": "Routines", "path": routines.PATH, "bytes": _size(routines.PATH),
         "detail": "What each one asks and when. Every run is saved as a chat."},
        {"id": "images", "label": "Images you sent", "path": images_dir(),
         "bytes": images_bytes, "detail": f"{images_count} file(s)."},
        {"id": "videos", "label": "Videos you sent", "path": videos_dir(),
         "bytes": videos_bytes, "detail": f"{videos_count} file(s). Deleted with their chat."},
        {"id": "log", "label": "Training log", "path": log_path,
         "bytes": _size(log_path), "detail": f"{_lines(log_path)} turn(s), kept for tuning the router."},
        {"id": "custom_models", "label": "Your own models", "path": custom.PATH,
         "bytes": _size(custom.PATH), "detail": _custom_detail()},
        {"id": "byok_usage", "label": "Token counts for your endpoints", "path": usage.PATH,
         "bytes": usage.file_size(), "detail": _usage_detail()},
        {"id": "feedback", "label": "Ratings you gave", "path": feedback.PATH,
         "bytes": _size(feedback.PATH), "detail": _feedback_detail()},
        {"id": "profile", "label": "This assistant's profile", "path": os.path.join(ASSISTANTS_DIR, aid, "profile.json"),
         "bytes": _size(os.path.join(ASSISTANTS_DIR, aid, "profile.json")),
         "detail": "Name, model, tone, tools, location."},
        {"id": "backups", "label": "Backups of changed files", "path": files.BACKUP_DIR,
         "bytes": backups_bytes,
         "detail": f"{backups_count} earlier version(s) of workspace files Shadow overwrote, edited or deleted. "
                   f"The newest {files.MAX_BACKUPS} are kept."},
        {"id": "undo", "label": "Undo copies for commands", "path": undo_copy._dir(), "bytes": undo_bytes,
         "detail": f"{undo_count} file(s): what the last {undo_copy.MAX_KEPT} commands that changed or deleted something replaced."},
        {"id": "skills", "label": "Skills you added", "path": skills.ADDED_DIR,
         "bytes": skills_bytes,
         "detail": f"{sum(1 for s in skills.list_skills() if s['added'])} skill(s), each a markdown file. "
                   "Read only when you invoke one with a slash command."},
        {"id": "settings", "label": "Global settings", "path": SETTINGS_PATH,
         "bytes": _size(SETTINGS_PATH), "detail": "Workspace folder, router, privacy switches."},
    ]
    return rows


def report(log_path: str) -> dict:
    settings = get_settings()
    data_dir = os.path.dirname(STATE_PATH)
    total, files = _dir_size(data_dir)
    return {
        "offline": bool(settings.get("offline")),
        "log_turns": bool(settings.get("log_turns", False)),
        "location": (get_profile().get("location") or "").strip(),
        "outbound": outbound(log_path),
        "storage": storage(log_path),
        "data_dir": data_dir,
        "data_dir_bytes": total,
        "data_dir_files": files,
    }
