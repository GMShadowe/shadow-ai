"""Every tool Shadow has, in one place. Each entry has the function
to run and the schema the model sees. Adapters pick a subset."""

import inspect

from tools import bulk, dates, files, shell, web, desktop, meta, display, skill_tools, calc, mail, plan, media, agenda, mac_calendar, notes, people, video, attachments, reminders, tables, page


def _schema(name: str, description: str, props: dict, required: list[str]) -> dict:
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": {"type": "object", "properties": props, "required": required},
        },
    }


S = {"type": "string"}
LIST_ITEMS = {"type": "array", "items": {"type": "object", "properties": {
    "title": S, "detail": S}, "required": ["title"]}}
STRINGS = {"type": "array", "items": S}
NUMBERS = {"type": "array", "items": {"type": "number"}}
QUIZ_QUESTIONS = {"type": "array", "items": {"type": "object", "properties": {
    "question": S, "options": STRINGS, "answer": S, "explain": S},
    "required": ["question", "options", "answer"]}}


def _tool(fn, schema, danger="safe", preview=None, session=False):
    """session: the tool keeps state for the chat it runs in (call_tool
    passes it the chat's dict; the model never sees or sends it)."""
    return {"fn": fn, "schema": schema, "danger": danger, "preview": preview, "session": session}


TOOLS = {
    "read_file": _tool(files.read_file,
        _schema("read_file", "Read a file inside the workspace as text: text files, PDF, Word, Excel, PowerPoint, and "
                "the words in a picture. For a big file, read part of it with start_line and end_line.",
                {"path": S, "start_line": {"type": "integer"}, "end_line": {"type": "integer"}}, ["path"])),
    "write_file": _tool(files.write_file,
        _schema("write_file", "Create a new file or fully overwrite one. For small changes use edit_file instead. A path ending "
                "in .docx or .pdf becomes a real document: write its content as markdown. For .xlsx, write CSV.",
                {"path": S, "content": S}, ["path", "content"]), "caution"),
    "edit_file": _tool(files.edit_file,
        _schema("edit_file", "Replace one exact piece of text in a file. 'find' must match exactly and only once.",
                {"path": S, "find": S, "replace": S}, ["path", "find", "replace"]), "caution"),
    "move_file": _tool(files.move_file,
        _schema("move_file", "Rename or move a file inside the workspace.",
                {"source": S, "dest": S}, ["source", "dest"]), "caution"),
    "move_files": _tool(bulk.move_files,
        _schema("move_files", "Move several files or folders into one folder in one call. The folder is made if it isn't "
                "there. sources can be names or wildcards, like [\"photos/*.jpg\", \"photos/*.png\"].",
                {"sources": STRINGS, "dest_folder": S}, ["sources", "dest_folder"]), "caution", preview=bulk.describe_moves),
    "replace_everywhere": _tool(bulk.replace_everywhere,
        _schema("replace_everywhere", "Replace a name or phrase in every text file at once, like renaming a function or a "
                "person throughout. Whole words only, same capitals. path narrows it to one folder or file.",
                {"find": S, "replace": S, "path": S}, ["find", "replace"]), "caution", preview=bulk.describe_replace),
    "delete_file": _tool(files.delete_file,
        _schema("delete_file", "Permanently delete one file inside the workspace.", {"path": S}, ["path"]), "dangerous"),
    "delete_dir": _tool(files.delete_dir,
        _schema("delete_dir", "Delete a folder and everything inside it, inside the workspace. It goes to the Trash.",
                {"path": S}, ["path"]), "dangerous", preview=files.describe_delete_dir),
    "list_dir": _tool(files.list_dir,
        _schema("list_dir", "List files and folders in a workspace folder. Use '.' for the root.", {"path": S}, [])),
    "find_files": _tool(files.find_files,
        _schema("find_files", "Find files and folders by name anywhere in the workspace. Supports wildcards like '*.py'.",
                {"pattern": S}, ["pattern"])),
    "search_text": _tool(files.search_text,
        _schema("search_text", "Find which files contain some text. Returns file, line number and the line, "
                "with the lines around it when there are only a few matches.",
                {"query": S, "path": S}, ["query"])),
    "table_query": _tool(tables.table_query,
        _schema("table_query", "Work out totals, counts, averages and filters over a .csv, .tsv or .xlsx exactly. It reads "
                "every row, so never add rows up yourself.",
                {"path": S, "do": {"type": "string", "description": "sum, count, average, min, max, or list (the matching rows)"},
                 "column": {"type": "string", "description": "the column with the numbers, not needed for count"},
                 "where": {"type": "array", "items": S, "description": "conditions that must all be true, like "
                           "[\"person = Riya\", \"date = March\", \"amount > 500\"]"},
                 "group_by": {"type": "string", "description": "a column to get one result for each of its values, or month"},
                 "sheet": S}, ["path", "do"]), session=True),
    "give_file": _tool(attachments.give_file,
        _schema("give_file", "Hand the user a file or a whole folder that already exists: puts a card on their "
                "screen to open or download it. Use it when they ask you to give, send or show them a file. "
                "Files you just wrote get a card on their own.", {"path": S}, ["path"])),
    "run_command": _tool(shell.run_command,
        _schema("run_command", "Run a shell command in the workspace. Returns output and exit code. "
                "Set background to true for something meant to keep running, like a server: it starts, "
                "you get its process id and what it printed in its first seconds, and it keeps running.",
                {"command": S, "background": {"type": "boolean"}}, ["command"]), "caution",
                preview=shell.describe, session=True),
    "try_page": _tool(page.try_page,
        _schema("try_page", "Open a web page you made and use it like a person would: press its buttons, type in it, and "
                "check what it shows. It needs no server.",
                {"path": {"type": "string", "description": "the .html file, or http://localhost:port for a server you started"},
                 "steps": {"type": "array", "items": S, "description": "in order, like [\"press Add\", \"type milk in Item\", "
                           "\"key Enter\", \"see 1 item\"]. see checks that the page shows that text, so use it for every "
                           "result. For a sum write the sum itself, like \"see 12 + 30\", and it is worked out for you"}}, ["path", "steps"])),
    "kill_process": _tool(desktop.kill_process,
        _schema("kill_process", "Stop a running process by its exact name or its process id.",
                {"target": S}, ["target"]), "dangerous", preview=desktop.describe_kill),
    "open_app": _tool(desktop.open_app,
        _schema("open_app", "Open an installed application on the user's computer by its name, e.g. 'Safari'. "
                "Not for files or paths.", {"name": S}, ["name"]), "caution"),
    "open_url": _tool(desktop.open_url,
        _schema("open_url", "Open a link in the user's web browser, e.g. a local server you started "
                "(http://localhost:3000). http and https only.", {"url": S}, ["url"]), "caution"),
    "add_skill": _tool(skill_tools.add_skill,
        _schema("add_skill", "Add a skill the user asked for, from GitHub: a link to it, or owner/repo. "
                "name is the skill's name when the repo holds several. The user reviews it before it can be used.",
                {"source": S, "name": S}, ["source"]), "caution"),
    "system_info": _tool(desktop.system_info,
        _schema("system_info", "A snapshot of this computer right now: OS, CPU and memory in use, disk, "
                "battery, how long it has been on, the apps using the most CPU and memory, and what Shadow's "
                "own models are using.", {}, []), session=True),
    "web_search": _tool(web.web_search,
        _schema("web_search", "Search the web. Put every search you need in one call: they run at the same "
                "time. Returns the top 5 results for each, with titles, links and snippets.",
                {"queries": {"type": "array", "items": S, "description": "1 to 4 short searches"}}, ["queries"])),
    "fetch_url": _tool(web.fetch_url,
        _schema("fetch_url", "Read web pages and return their readable text (read-only GET). Up to 3 at once, "
                "read at the same time.",
                {"urls": {"type": "array", "items": S, "description": "1 to 3 page addresses"}}, ["urls"])),
    "http_request": _tool(web.http_request,
        _schema("http_request", "Make an HTTP request to a URL. Can POST/PUT/DELETE, so it can change things on the server.",
                {"url": S, "method": S, "body": S}, ["url"]), "dangerous"),
    "show_list": _tool(display.show_list,
        _schema("show_list", "Put a list on the user's screen. Use it when they ask for a list. Each item has a "
                "short title and a one-line detail. Only real items you know or got from a tool.",
                {"title": S, "items": LIST_ITEMS}, ["title", "items"])),
    "show_quiz": _tool(display.show_quiz,
        _schema("show_quiz", "Put a multiple-choice quiz on the user's screen. Each question has 2 to 4 "
                "options, answer is the exact text of the right option, explain is one line on why. "
                "source names where the questions came from (a file, a page), empty if from your own knowledge.",
                {"title": S, "questions": QUIZ_QUESTIONS, "source": S}, ["title", "questions"])),
    "show_chart": _tool(display.show_chart,
        _schema("show_chart", "Put a chart on the user's screen. labels and values must be the same length. "
                "kind is 'bar' to compare things or 'line' for change over time. Only real numbers.",
                {"title": S, "labels": STRINGS, "values": NUMBERS, "unit": S, "kind": S},
                ["title", "labels", "values"])),
    "show_images": _tool(display.show_images,
        _schema("show_images", "Search the web for pictures and put them on the user's screen.",
                {"query": S, "count": {"type": "integer"}}, ["query"])),
    "calculate": _tool(calc.calculate,
        _schema("calculate", "Work out maths exactly: conversions, totals, percentages, formulas. "
                "Numbers, + - * / % ** ( ), pi, e and sqrt, sin, cos, tan, asin, acos, atan, ln, log10, "
                "log2, exp, abs, factorial, hypot (trig in radians; radians() converts). "
                "Write 1.6e-19 for 1.6 x 10^-19. For a sum with several parts, put one per line and name them: "
                "cost = 240 * 38, then profit = income - cost. Large results also come in lakh and crore.",
                {"expression": S}, ["expression"])),
    "date_math": _tool(dates.date_math,
        _schema("date_math", "Work out a date exactly, with its weekday: a number of days, weeks, months or years "
                "after start (negative for before), or, with to, how many days there are between two dates.",
                {"start": {"type": "string", "description": "YYYY-MM-DD, today, tomorrow, or a weekday"},
                 "days": {"type": "integer"}, "weeks": {"type": "integer"}, "months": {"type": "integer"},
                 "years": {"type": "integer"},
                 "to": {"type": "string", "description": "the second date, to count the days between them"}}, ["start"])),
    "mail_search": _tool(mail.mail_search,
        _schema("mail_search", "Search the user's inbox, newest first, without marking anything read. Returns up to "
                "10 messages with an id, sender, date, subject and the start of the text.",
                {"query": {"type": "string", "description": "words to find; on Gmail, Gmail search syntax works"},
                 "sender": {"type": "string", "description": "a name or address the mail is from"},
                 "since": {"type": "string", "description": "YYYY-MM-DD, 'today', 'yesterday' or like '7d'"},
                 "unread": {"type": "boolean"}, "limit": {"type": "integer"}}, [])),
    "mail_read": _tool(mail.mail_read,
        _schema("mail_read", "Read one email in full by the id mail_search gave. Attachments are named, not opened.",
                {"id": S}, ["id"])),
    "mail_draft": _tool(mail.mail_draft,
        _schema("mail_draft", "Save an email in the user's Drafts folder without sending it. reply_to is the id of "
                "the message being answered, if any.",
                {"to": {"type": "string", "description": "an email address, or the name of a person the user saved, whose address is filled in for you"}, "subject": S, "body": S, "reply_to": S}, ["to", "body"]),
        "caution", preview=mail.describe_draft, session=True),
    "mail_send": _tool(mail.mail_send,
        _schema("mail_send", "Send an email from the user's account. The user approves every send. reply_to is the "
                "id of the message being answered, if any.",
                {"to": {"type": "string", "description": "an email address, or the name of a person the user saved, whose address is filled in for you"}, "subject": S, "body": S, "reply_to": S}, ["to", "body"]),
        "dangerous", preview=mail.describe_send, session=True),
    "calendar_events": _tool(agenda.calendar_events,
        _schema("calendar_events", "Read the user's calendars: every event from a day, for a number of days, "
                "with times, places and notes. Read-only.",
                {"start": {"type": "string", "description": "today, tomorrow, a weekday like friday, or YYYY-MM-DD"},
                 "days": {"type": "integer", "description": "how many days from start, 1 to 31 (7 for a week)"},
                 "query": {"type": "string", "description": "only events with these words, e.g. dentist"}}, [])),
    "calendar_add": _tool(mac_calendar.calendar_add,
        _schema("calendar_add", "Add an event to the user's calendar through the Mac's Calendar app. start is "
                "'YYYY-MM-DD HH:MM' or like 'tomorrow 15:00'; a day alone is an all-day event. end is a time or "
                "date and time; left out, the event is an hour long. calendar is the name of one of the user's "
                "calendars, left out for the first one.",
                {"title": S, "start": S, "end": S, "calendar": S, "location": S, "notes": S}, ["title", "start"]),
        "caution", preview=mac_calendar.describe_add),
    "calendar_move": _tool(mac_calendar.calendar_move,
        _schema("calendar_move", "Move an event to a new time. title and day are as calendar_events gave them; at "
                "is its current start time when several share the title. new_end left out keeps its length.",
                {"title": S, "day": S, "new_start": S, "new_end": S, "at": S, "calendar": S},
                ["title", "day", "new_start"]), "caution", preview=mac_calendar.describe_move),
    "calendar_delete": _tool(mac_calendar.calendar_delete,
        _schema("calendar_delete", "Delete one event. title and day are as calendar_events gave them; at is its "
                "start time when several share the title.",
                {"title": S, "day": S, "at": S, "calendar": S}, ["title", "day"]),
        "dangerous", preview=mac_calendar.describe_delete),
    "notes_find": _tool(notes.notes_find,
        _schema("notes_find", "Search the user's notes by words in their title or text. Left empty, lists the "
                "most recently changed. Gives each note's exact title, for notes_read and notes_write.",
                {"query": S}, []), session=True),
    "notes_read": _tool(notes.notes_read,
        _schema("notes_read", "Read one of the user's notes in full, by the title notes_find gave.",
                {"title": S}, ["title"]), session=True),
    "notes_write": _tool(notes.notes_write,
        _schema("notes_write", "Write a note in markdown. mode append adds the text to the end of the note, "
                "starting it if there's none by that title; replace rewrites the whole note, so read it first "
                "and send all of it.",
                {"title": S, "text": S, "mode": {"type": "string", "description": "append or replace"}},
                ["title", "text"]), "caution", session=True),
    "people_find": _tool(people.people_find,
        _schema("people_find", "Look up the people the user has told you about: their name and a short brief. "
                "Left empty, lists everyone. To email one, put their name in the mail tool's 'to'.",
                {"query": S}, []), session=True),
    "people_save": _tool(people.people_save,
        _schema("people_save", "Save a person the user knows, or change one: name, a short brief of who they "
                "are to the user, and their email if the user gave it. A brief replaces the old one, so send "
                "all of it.", {"name": S, "brief": S, "email": S}, ["name"]), "caution", session=True),
    "remind": _tool(reminders.remind,
        _schema("remind", "Remind the user of something at a time. Give either in_minutes, or time with a day. "
                "A repeating one also takes repeat.",
                {"text": {"type": "string", "description": "what to remind them of, short, like 'call mum'"},
                 "time": {"type": "string", "description": "like 19:00 or 7pm"},
                 "day": {"type": "string", "description": "today, tomorrow, a weekday, or a date as YYYY-MM-DD"},
                 "in_minutes": {"type": "integer"},
                 "repeat": {"type": "string", "description": "every day, weekdays, or weekdays by name like 'mon, thu'"}},
                ["text"]), "caution", session=True),
    "repeat_task": _tool(reminders.repeat_task,
        _schema("repeat_task", "Have Shadow do something by itself at a set time on repeat, like a morning summary of "
                "the user's calendar. Each run is saved as a new chat. For a plain reminder use remind.",
                {"name": {"type": "string", "description": "a short name"},
                 "task": {"type": "string", "description": "the full request, as the user would type it"},
                 "time": {"type": "string", "description": "like 07:00 or 7am"},
                 "repeat": {"type": "string", "description": "every day, weekdays, or weekdays by name like 'mon, thu'"}},
                ["name", "task", "time", "repeat"]), "caution", session=True),
    "reminders_list": _tool(reminders.reminders_list,
        _schema("reminders_list", "List the user's reminders and repeating tasks, with when each one happens.", {}, []),
        session=True),
    "reminders_remove": _tool(reminders.reminders_remove,
        _schema("reminders_remove", "Remove one reminder or repeating task, by its name from reminders_list.",
                {"name": S}, ["name"]), "caution", session=True),
    "task_output": _tool(shell.task_output,
        _schema("task_output", "See what a background task has printed since it started, and whether it has "
                "finished. wait (up to 25 seconds) holds on for it to finish first.",
                {"task": {"type": "string", "description": "the task id (like t3) or its process id"},
                 "wait": {"type": "integer"}}, ["task"]), session=True),
    "media": _tool(media.media,
        _schema("media", "Control music on this Mac: Spotify or Music. Actions: play, pause, toggle, next, previous, "
                "now_playing, volume (with level 0-100), play_track (track is a Spotify track link or id, or a song "
                "name for Music).",
                {"action": S, "app": {"type": "string", "description": "spotify or music"}, "track": S,
                 "level": {"type": "integer"}}, ["action"]), "caution"),
    "watch_video": _tool(video.watch_video,
        _schema("watch_video", "Watch a video file inside the workspace: what its metadata says (length, camera, "
                "when and where it was filmed, chapters), what its sound is like, and what is seen every few "
                "seconds. It can't hear words. Takes a while on a long video. For a video attached to a message, "
                "path is the file named in the message.", {"path": S}, ["path"]), session=True),
    "plan": _tool(plan.plan,
        _schema("plan", "Write down the steps of a task with several parts, then call again with done raised "
                "as you finish each one. Send the whole list every time, and keep the same list unless the "
                "work really changed. Calling plan doesn't use up a step.",
                {"steps": {"type": "array", "items": S, "description": "2 to 10 short steps, in order"},
                 "done": {"type": "integer", "description": "how many steps from the top are finished"}},
                ["steps"]), session=True),
    "search_memory": _tool(meta.search_memory,
        _schema("search_memory", "Search what you remember about the user and everything they said in earlier chats, by meaning. "
                "Use it when they mention someone or something you don't know, and before you say you don't remember.",
                {"query": {"type": "string", "description": "what to look for, in full words, like \"the user's friend and his birthday\""}},
                ["query"]), session=True),
    "about_me": _tool(meta.about_me,
        _schema("about_me", "Get full details about yourself: your model, settings, every tool and its state, memory count and limits. Use this when the user asks what you can do.", {}, [])),
}


def get_schemas(names: list[str]) -> list[dict]:
    # Ollama renders the schemas first: the same tools in another order would re-read the whole chat.
    wanted = set(names)
    return [tool["schema"] for name, tool in TOOLS.items() if name in wanted]


def preview(name: str, arguments: dict, session: dict | None = None) -> str | None:
    fn = TOOLS.get(name, {}).get("preview")
    if not fn:
        return None
    kwargs = {k: v for k, v in (arguments or {}).items()
              if k in TOOLS[name]["schema"]["function"]["parameters"]["properties"]}
    if "session" in inspect.signature(fn).parameters:
        kwargs["session"] = session
    try:
        return str(fn(**kwargs))
    except Exception as e:
        print(f"[tools] couldn't preview {name}: {e}")
        return f"Couldn't work out what this would affect: {e}"


SESSION_KEY = "__session__"


def call_tool(name: str, arguments: dict) -> str:
    if name not in TOOLS:
        return f"Error: unknown tool '{name}'."

    arguments = dict(arguments or {})
    session = arguments.pop(SESSION_KEY, None)
    params = TOOLS[name]["schema"]["function"]["parameters"]
    expected = list(params["properties"].keys())

    missing = [r for r in params.get("required", []) if r not in arguments]
    if missing:
        return (f"Error: {name} is missing {', '.join(missing)}. "
                f"Call {name} again with all of these: {', '.join(expected)}.")

    # Ignore any extra arguments the model made up.
    arguments = {k: v for k, v in arguments.items() if k in params["properties"]}

    if TOOLS[name].get("session"):
        arguments["session"] = session if isinstance(session, dict) else None
    try:
        result = TOOLS[name]["fn"](**arguments)
        if result is None:
            print(f"[tools] {name} returned nothing")
            return (f"Internal error in Shadow's {name} tool: it returned nothing, so whether it worked "
                    "is unknown. This is a bug in Shadow itself. Tell the user plainly that Shadow's tool "
                    "failed and that they should check by hand.")
        return str(result)
    except files.PathRefused as e:
        return f"Error: {e}"
    except Exception as e:
        return (f"Internal error in Shadow's {name} tool: {e}. "
                "This is a bug in Shadow itself, not in the user's code or computer. "
                "Tell the user plainly that Shadow's tool failed.")
