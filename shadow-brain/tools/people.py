"""People the user knows: a name, a short brief and an email, kept per
assistant on this computer. The email is only for mailing them: the mail tools
take a saved person's name and put the address in themselves, so the model
never reads or repeats it, and the approval card is the one place it shows."""
import json
import os
import re
import uuid

import assistants
from connectors.mail import ADDRESS_RE

MAX_PEOPLE = 300
MAX_NAME = 80
MAX_BRIEF = 300
MENTIONED = 5


class PeopleError(ValueError):
    """Something the user or the model should be told in plain words."""


def _path(aid: str | None = None) -> str:
    return os.path.join(assistants.ASSISTANTS_DIR, aid or assistants.active_id(), "people.json")


def load(aid: str | None = None) -> list[dict]:
    try:
        with open(_path(aid), "r", encoding="utf-8") as f:
            people = json.load(f)
    except FileNotFoundError:
        return []
    if not isinstance(people, list):
        raise PeopleError(f"{_path(aid)} is damaged: it should hold a list of people. Fix or remove it.")
    return people


def _save(people: list[dict], aid: str | None) -> None:
    path = _path(aid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    assistants._write_json(path, people)
    os.chmod(path, 0o600)


def _clean(person: dict) -> dict:
    name = " ".join(str(person.get("name") or "").split())[:MAX_NAME]
    if not name:
        raise PeopleError("Give the person a name.")
    email = str(person.get("email") or "").strip()
    if email and (not ADDRESS_RE.match(email) or re.search(r"[\s,;<>]", email)):
        raise PeopleError(f"{email!r} isn't a valid email address.")
    brief = " ".join(str(person.get("brief") or "").split())[:MAX_BRIEF]
    return {"id": person.get("id") or uuid.uuid4().hex[:8], "name": name, "brief": brief, "email": email}


def _same(a: str, b: str) -> bool:
    return a.casefold() == b.casefold()


def match(name: str, aid: str | None = None) -> list[dict]:
    """The saved people a name means: the full name first, else everyone whose
    first name it is."""
    wanted = " ".join(str(name or "").split())
    people = load(aid)
    exact = [p for p in people if _same(p["name"], wanted)]
    return exact or [p for p in people if _same(p["name"].split()[0], wanted)]


def upsert(person: dict, aid: str | None = None) -> dict:
    """Adds a person, or changes the one with that id (or that name)."""
    people = load(aid)
    new = _clean(person)
    at = next((i for i, p in enumerate(people) if p["id"] == person.get("id") or _same(p["name"], new["name"])), None)
    if at is None:
        if len(people) >= MAX_PEOPLE:
            raise PeopleError(f"At most {MAX_PEOPLE} people can be saved. Remove someone first.")
        people.append(new)
    else:
        new["id"] = people[at]["id"]
        people[at] = new
    _save(people, aid)
    return new


def remove(pid: str, aid: str | None = None) -> bool:
    people = load(aid)
    kept = [p for p in people if p["id"] != pid]
    _save(kept, aid)
    return len(kept) < len(people)


def address(name: str, aid: str | None = None) -> tuple[str, str] | str:
    """(name, email) for mailing a saved person, or an Error to show the model."""
    found = match(name, aid)
    if len(found) > 1:
        return f"Error: several saved people are called {name}: {', '.join(p['name'] for p in found)}. Use the full name."
    if not found:
        return (f"Error: '{name}' isn't an email address or a saved person. Ask the user for the address, "
                "or save the person with people_save.")
    if not found[0]["email"]:
        return f"Error: {found[0]['name']} is saved without an email. Ask the user for it."
    return found[0]["name"], found[0]["email"]


def line(person: dict) -> str:
    brief = f": {person['brief']}" if person["brief"] else ""
    reach = "email saved" if person["email"] else "no email saved"
    return f"- {person['name']}{brief} ({reach})"


def saved(aid: str | None = None) -> bool:
    try:
        return bool(load(aid))
    except PeopleError as e:
        print(f"[people] {e}")
        return False


def mentioned(text: str, aid: str | None = None) -> list[dict]:
    """The saved people a message names. Shown to the model through line(), never with the email."""
    found = []
    for person in load(aid):
        names = {person["name"], person["name"].split()[0]}
        if any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", text, re.I) for n in names):
            found.append(person)
    return found[:MENTIONED]


def _aid(session) -> str | None:
    return session.get("aid") if isinstance(session, dict) else None


def people_find(query: str = "", session=None) -> str:
    people = load(_aid(session))
    if not people:
        return ("No people are saved yet. Tell the user they can tell you about someone, like \"Riya is my "
                "sister\", or add them in Settings - People.")
    words = [w for w in re.findall(r"\w+", (query or "").lower())]
    hits = [p for p in people if not words or any(w in f"{p['name']} {p['brief']}".lower() for w in words)]
    if not hits:
        return f"No saved person matches '{query}'."
    return "\n".join(line(p) for p in hits[:20]) + (
        "\nTo email someone here, put their name in the mail tool's 'to'; it fills in the address.")


def people_save(name: str, brief: str = "", email: str = "", session=None) -> str:
    aid = _aid(session)
    found = match(name, aid) if name else []
    if len(found) > 1:
        return f"Error: several saved people are called {name}: {', '.join(p['name'] for p in found)}. Use the full name."
    old = found[0] if found else None
    person = {"id": old["id"] if old else None, "name": old["name"] if old else name,
              "brief": brief or (old["brief"] if old else ""), "email": email or (old["email"] if old else "")}
    try:
        saved = upsert(person, aid)
    except PeopleError as e:
        return f"Error: {e}"
    return f"{'Updated' if old else 'Saved'} {saved['name']}" + (" with their email." if saved["email"] else ".")
