import os

from providers import Call, Chunk, Msg


def redirect_data(data: str, setattr=setattr) -> None:
    """Point every module-level data path at `data`. Shared by the test
    fixture and the eval runner, so neither can write into the real folder."""
    import assistants
    import auth
    import custom
    import feedback
    import orchestrator
    import routines
    import selection
    import settings
    import skills
    import usage
    from connectors import calendars, mail
    from tools import files, shell

    setattr(assistants, "ASSISTANTS_DIR", os.path.join(data, "assistants"))
    setattr(assistants, "STATE_PATH", os.path.join(data, "active_assistant.txt"))
    setattr(auth, "TOKEN_PATH", os.path.join(data, "auth_token"))
    setattr(custom, "PATH", os.path.join(data, "custom_models.json"))
    setattr(feedback, "PATH", os.path.join(data, "feedback.json"))
    setattr(orchestrator, "LOG_PATH", os.path.join(data, "turns.jsonl"))
    setattr(routines, "PATH", os.path.join(data, "routines.json"))
    setattr(selection, "SERVICE_DIR", os.path.join(data, "Ask Shadow.workflow"))
    setattr(settings, "SETTINGS_PATH", os.path.join(data, "settings.json"))
    setattr(usage, "PATH", os.path.join(data, "byok_usage.json"))
    setattr(files, "BACKUP_DIR", os.path.join(data, "backups"))
    setattr(files, "DATA_DIR", data)
    setattr(shell, "DATA_DIR", data)
    setattr(skills, "ADDED_DIR", os.path.join(data, "skills"))
    setattr(mail, "PATH", os.path.join(data, "mail.json"))
    setattr(calendars, "PATH", os.path.join(data, "calendar.json"))
    calendars._cache.clear()
    from newspaper import paper
    setattr(paper, "DATA_DIR", os.path.join(data, "newspaper"))
    from router import laya_router
    setattr(laya_router, "TUNED_DIR", os.path.join(data, "laya"))


def call(name: str, arguments) -> Call:
    return Call(function=Call.Function(name=name, arguments=arguments))


def scripted(*steps):
    queue = list(steps)
    seen = []
    tools = []

    def fake(model, messages, schemas, temperature, provider=None, think=False):
        seen.append([dict(m) for m in messages])
        tools.append([s["function"]["name"] for s in schemas or []])
        step = queue.pop(0) if queue else "done"
        if isinstance(step, str):
            return iter([Chunk(Msg(content=step))])
        return iter([Chunk(Msg(tool_calls=step))])

    fake.seen = seen
    fake.tools = tools
    return fake


def quiet_turn(monkeypatch, *steps, facts=None):
    import model
    from memory import extract, long_term

    fake = scripted(*steps)
    saved = []
    monkeypatch.setattr(model, "_chat_stream", fake)
    import providers
    monkeypatch.setattr(providers, "is_loaded", lambda name: True)
    monkeypatch.setattr(long_term, "search", lambda q, k=5, aid=None, least=0: [])
    monkeypatch.setattr(long_term, "add", lambda text, source="user", aid=None, core=False: saved.append((text, source)) or True)
    monkeypatch.setattr(extract, "extract_facts", lambda text, tier=None: list(facts or []))
    monkeypatch.setattr(extract, "asked_facts", lambda text, tier=None: list(facts or []))
    from memory import past_chats
    monkeypatch.setattr(past_chats, "_embed", lambda texts, kind: [[1.0, 0.0] if kind == "search_document" else [0.0, 1.0] for _ in texts])
    return fake, saved


def system_text(messages: list[dict]) -> str:
    """Every system message in a request: the prompt that stays the same for
    a chat, and the one written for this turn."""
    return "\n\n".join(m["content"] for m in messages if m.get("role") == "system")


def checked(fake):
    """A stand-in for call_tool that still refuses what the real one would:
    the automatic search and page read sent {"query"} and {"url"} for two
    weeks after the tools came to take lists, and every test faked the call."""
    def call(name, args):
        from tools.registry import TOOLS
        params = TOOLS[name]["schema"]["function"]["parameters"]
        missing = [r for r in params.get("required", []) if r not in args]
        unknown = [k for k in args if k not in params["properties"]]
        assert not missing and not unknown, f"{name} called with {args}"
        return fake(name, args)
    return call
