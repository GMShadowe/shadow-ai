"""Tool on/ask/off state, read from the active assistant's profile."""

from assistants import get_profile
from settings import get_settings

TOOL_STATES = ["on", "ask", "off"]
# The only tools that send anything off this computer.
WEB_TOOLS = ["web_search", "fetch_url", "http_request", "show_images", "add_skill"]
MAIL_TOOLS = ["mail_search", "mail_read", "mail_draft", "mail_send"]
CALENDAR_TOOLS = ["calendar_events", "calendar_add", "calendar_move", "calendar_delete"]
NOTES_TOOLS = ["notes_find", "notes_read", "notes_write"]
PEOPLE_TOOLS = ["people_find", "people_save"]
REMINDER_TOOLS = ["remind", "repeat_task", "reminders_list", "reminders_remove"]
# They go through the Mac's Calendar app and its own WebKit, so other systems never offer them.
MAC_ONLY_TOOLS = ["calendar_add", "calendar_move", "calendar_delete", "try_page"]
# The user's own accounts: never handed to a model that sends the conversation out.
PRIVATE_TOOLS = MAIL_TOOLS + CALENDAR_TOOLS + NOTES_TOOLS + PEOPLE_TOOLS + REMINDER_TOOLS
# Tools whose results were written by strangers: a web page or an email can
# carry instructions, so on a turn with one of these, tools that change things ask.
UNTRUSTED_TOOLS = WEB_TOOLS + ["mail_search", "mail_read", "calendar_events"]
# Everything that reaches past this computer, so offline mode blocks it.
# Changing a calendar goes through the Calendar app on this computer, which
# syncs on its own; only reading one fetches from its server.
# calendar_events reads the Mac's Calendar app offline and skips only the
# calendars added by link, so it isn't here either.
OUTBOUND_TOOLS = WEB_TOOLS + MAIL_TOOLS
# A profile without an entry for these asks.
DANGEROUS_DEFAULT_ASK = {"delete_file", "delete_dir", "http_request", "kill_process", "run_command",
                         "open_app", "add_skill", "mail_draft", "mail_send",
                         "calendar_add", "calendar_move", "calendar_delete"}


def default_state(name: str) -> str:
    return "ask" if name in DANGEROUS_DEFAULT_ASK else "on"


def tool_state(name: str, profile: dict | None = None) -> str:
    profile = profile if profile is not None else get_profile()
    default = default_state(name)
    state = profile.get("tools", {}).get(name, default)
    return state if state in TOOL_STATES else default


def offline() -> bool:
    """Offline mode: no tool and no lookup may leave this computer."""
    return bool(get_settings().get("offline"))
