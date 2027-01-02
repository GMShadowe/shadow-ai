"""Feedback someone writes to the people who make Shadow. Unlike ratings (feedback.py), which stay here, this leaves the
computer: only when they press Send, and only what the form showed them."""

import json
import os
import platform
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field

import netguard
from paths import DATA
from tools.state import offline

HOST = "forms.shdw.co.in"
URL = f"https://{HOST}/feedback-ai"
# Set by the app, which keeps the log. The run before is there too, since that is the one that crashed.
LOG = os.environ.get("SHADOW_LOG")
LOG_KEEP = 6000
HEADERS = {"Content-Type": "application/json", "User-Agent": "Shadow"}


class NotSent(Exception):
    """Already worded for the user."""


class Computer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    shadow: str = Field(max_length=40)
    system: str = Field(max_length=120)
    chip: str = Field(max_length=120)
    memory_gb: float | None = None
    model: str = Field(default="", max_length=120)


class Feedback(BaseModel):
    # Forbidding anything else is what keeps the form's preview the whole truth.
    model_config = ConfigDict(extra="forbid")
    kind: Literal["problem", "idea", "other"]
    message: str = Field(min_length=1, max_length=5000)
    computer: Computer | None = None
    log: str | None = Field(default=None, max_length=2 * LOG_KEEP + 200)


def details(version: str) -> dict:
    from assistants import active_id, get_profile
    from config import get_workspace
    from hardware import get_hardware, memory_on_the_box
    hw = get_hardware(get_workspace())
    gpu = (hw.get("gpu") or {}).get("name")
    computer = {
        "shadow": version,
        "system": hw.get("os") or platform.platform(),
        "chip": " + ".join(p for p in (hw.get("chip"), gpu) if p),
        "memory_gb": memory_on_the_box(hw["ram_total_gb"]) if hw.get("ram_total_gb") else None,
        "model": _model(get_profile(active_id()).get("model")),
    }
    return {"host": HOST, "offline": offline(), "computer": computer, "log": _log(),
            "request": {"method": "POST", "url": URL, "headers": _headers()}}


def _headers() -> dict:
    """Ours and the ones httpx adds by itself, so the form can show the whole request. The length is known only once it's written."""
    with httpx.Client(trust_env=False) as client:
        sent = client.build_request("POST", URL, headers=HEADERS).headers
    return {name.title(): value for name, value in sent.items() if name != "content-length"}


def _model(chosen: str | None) -> str:
    """The user's own model or endpoint can have a private name, so only its kind is said."""
    if chosen and chosen.startswith(("byom:", "byok:")):
        return "one of their own"
    return chosen or "default"


def _log() -> str | None:
    if not LOG:
        return None
    parts = []
    for title, path in (("Before this start", f"{LOG}.old"), ("Since this start", LOG)):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                text = f.read()[-LOG_KEEP:].strip()
        except FileNotFoundError:
            continue
        if text:
            parts.append(f"{title}:\n{text}")
    return "\n\n".join(parts).replace(os.path.expanduser("~"), "~") or None


def send(feedback: Feedback) -> None:
    if offline():
        raise NotSent("Offline mode is on, so this wasn't sent. Turn it off in Settings - Privacy, then send it again.")
    body = json.dumps(feedback.model_dump(exclude_none=True), ensure_ascii=False, indent=2).encode()
    try:
        answer = netguard.request("POST", URL, body=body, max_bytes=2000, timeout=15, follow=False, headers=HEADERS)
    except (netguard.Blocked, httpx.HTTPError) as e:
        print(f"[feedback] not sent: {type(e).__name__}: {e}")
        raise NotSent(f"This wasn't sent: Shadow couldn't reach {HOST}. Check your internet connection and try again.") from e
    if not 200 <= answer.status < 300:
        print(f"[feedback] not sent: {HOST} answered {answer.status}: {answer.text()[:200]}")
        raise NotSent(f"This wasn't sent: {HOST} isn't taking feedback right now (it answered {answer.status}). Try again later.")
    print(f"[feedback] sent to {HOST}")
