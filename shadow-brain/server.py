"""Local API so the UI can talk to the brain.
Only listens on 127.0.0.1. Never expose this to a network:
it can run commands on this computer."""

import base64
import binascii
import json
import os
import uuid
import platform
import threading
import time
import traceback
import weakref
from contextlib import asynccontextmanager

import ollama
from fastapi import Body, FastAPI, HTTPException, Request
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

import assistants
import auth
import changes
import errors
import permissions
import storage
from orchestrator import chat_start, handle_turn, stream_turn, LOG_PATH
import cool
import custom
import tasks as background_tasks
from connectors import calendar_app, calendars
from connectors import mail as mail_account
import providers
import export
import preview
import feedback
import feedback_send
import privacy
import review
import routines
import safety
import selection
import settings
import skills
import stt
import tts
import usage as usage_store
from memory.short_term import ShortTermMemory
from config import (TIER_ORDER, EFFORT_STEPS, all_tiers, get_workspace, is_placeholder,
                    load_tier_config, normalize_tier)
from settings import SettingsError, get_settings, router_in_use, update_settings
from tools.state import default_state, offline, tool_state
from hardware import DISK_SPARE_GB, expect, get_hardware, no_disk_room, recommend_tier
from adapters.registry import list_adapters
from tools import attachments, display, screen, shell, video
from tools.registry import TOOLS

from memory import chat_notes, long_term, past_chats, recent, saver

VERSION = "0.1.0"
UI_DIR = os.environ.get("SHADOW_UI")
# The app's cookie goes to every port on 127.0.0.1, so the page may load nothing from another one.
UI_POLICY = ("default-src 'self'; script-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
             "img-src 'self' data: blob:; media-src 'self' data: blob:; font-src 'self' data:; "
             "object-src 'none'; base-uri 'none'; form-action 'none'; frame-src 'none'; frame-ancestors 'none'")
MAX_IMAGES = 4
MAX_IMAGE_BYTES = 8 * 1024 * 1024
# Four images at the cap, base64-encoded, plus the message around them.
MAX_BODY_BYTES = 48 * 1024 * 1024
DEFAULT_IMAGE_PROMPT = "What's in this image?"
DEFAULT_VIDEO_PROMPT = "What happens in this video?"
DEFAULT_FILE_PROMPT = "What is this? Give me the main points."
MAX_ATTACHED = 5
MAX_VIDEO_BYTES = 2 * 1024 ** 3
MAX_VIDEOS = 2

TOOL_GROUPS = {
    "Files": ["read_file", "write_file", "edit_file", "move_file", "move_files", "replace_everywhere", "delete_file", "delete_dir",
              "give_file", "list_dir", "find_files", "search_text", "table_query"],
    "Computer": ["run_command", "try_page", "kill_process", "open_app", "system_info", "media"],
    "Web": ["web_search", "fetch_url", "http_request", "show_images"],
    "Screen": ["show_list", "show_chart", "show_quiz"],
    "Mail": ["mail_search", "mail_read", "mail_draft", "mail_send"],
    "Calendar": ["calendar_events", "calendar_add", "calendar_move", "calendar_delete"],
    "Notes": ["notes_find", "notes_read", "notes_write"],
    "People": ["people_find", "people_save"],
    "Self": ["about_me", "search_memory", "calculate", "date_math"],
}

@asynccontextmanager
async def lifespan(app):
    startup()
    stop = threading.Event()
    threading.Thread(target=past_chats.index_quietly, args=(assistants.active_id(),), name="past-chats", daemon=True).start()
    watcher = threading.Thread(target=routines.watch, args=(_routine_turn, stop), name="routines", daemon=True)
    watcher.start()
    yield
    stop.set()
    shell.stop_all()
    if saver.waiting():
        print(f"[memory] saving {saver.waiting()} message(s) for auto-memory before stopping")
        saver.flush()


def startup() -> None:
    settings.secure_data_dir()
    auth.token()
    storage.init()
    long_term.init()
    assistants.migrate_tiers()
    _migrate_onboarded()
    _maybe_load_laya()


app = FastAPI(title="Shadow Brain", lifespan=lifespan)


# Every request needs Shadow's token, and no request may come from another
# page. One middleware rather than a dependency on each route: this API can
# run commands and delete files, so the check has to be the kind that cannot
# be forgotten when someone adds the next endpoint.
@app.middleware("http")
async def require_token(request: Request, call_next):
    if UI_DIR and request.scope["path"].startswith("/api/"):
        path = request.scope["path"][len("/api"):]
        request.scope.update(path=path, raw_path=path.encode())
    refusal = auth.check(request.method, request.url.path, request.headers)
    if refusal:
        status, reason = refusal
        return JSONResponse({"detail": reason}, status_code=status)
    if request.url.path not in ("/videos", "/files") and _declared_length(request) > MAX_BODY_BYTES:
        return JSONResponse({"detail": "That request is too large. Send fewer or smaller images."},
                            status_code=413)
    return await call_next(request)


def _declared_length(request: Request) -> int:
    try:
        return int(request.headers.get("content-length", "0"))
    except ValueError:
        return 0


@app.exception_handler(assistants.ProfileError)
@app.exception_handler(SettingsError)
async def damaged_file(request: Request, exc: Exception):
    print(f"[settings] {exc}")
    return JSONResponse({"detail": str(exc)}, status_code=500)


# The error itself is printed by the server, with where it happened.
@app.exception_handler(Exception)
async def broken(request: Request, exc: Exception):
    said = f"{type(exc).__name__}: {exc}".strip(": ")
    return JSONResponse({"detail": f"Something in Shadow itself broke ({said}). Try again."}, status_code=500)


# There is deliberately no CORS middleware. The UI reaches the brain through
# its own dev server's /api path, so every legitimate request is same-origin
# and needs no CORS at all. What was here before was
# allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?", which trusted
# every app on this machine that serves a page. If cross-origin access is ever
# genuinely needed, add one exact origin - never a regex over localhost, and
# never with allow_credentials.


@app.get("/health")
def health():
    """The one endpoint that answers without a token, so the UI can tell "the
    brain isn't running" from "the brain refused us". Exposes no state."""
    return {"ok": True, "version": VERSION}

# Guarded by _sessions_lock; sync endpoints run on a threadpool.
sessions: dict[str, ShortTermMemory] = {}
# Re-entrant: a dropped turn's finalizer (_forget_turn) runs whenever Python
# collects it, which can be while this thread already holds the lock.
_sessions_lock = threading.RLock()
# Claim tokens, so a late release from a finished stream can't free a newer turn.
_busy: dict[str, object] = {}


def _clear_sessions() -> None:
    with _sessions_lock:
        sessions.clear()


def _drop_session(cid: str) -> None:
    with _sessions_lock:
        sessions.pop(cid, None)


def _claim(cid: str) -> object:
    with _sessions_lock:
        if cid in _busy:
            raise HTTPException(
                status_code=409,
                detail="Shadow is still answering in this chat. Wait for that reply, or stop it, then send again.")
        claim = object()
        _busy[cid] = claim
        return claim


def _release(cid: str, claim: object) -> None:
    with _sessions_lock:
        if _busy.get(cid) is claim:
            del _busy[cid]


def _migrate_onboarded() -> None:
    """Don't send an existing install through first-run setup.

    The `onboarded` flag was added after people were already using Shadow,
    and it defaults to false, so an install with real chats in it would be
    greeted by a welcome screen. Anyone with a chat already has been through
    setup in every sense that matters.
    """
    if get_settings()["onboarded"]:
        return
    if not any(assistants.counts(aid)["chats"] for aid in assistants.list_ids()):
        return
    try:
        update_settings({"onboarded": True})
        print("[setup] existing chats found, so first-run setup is marked done")
    except (ValueError, OSError) as e:
        print(f"[setup] couldn't mark setup done: {e}")



def _maybe_load_laya() -> None:
    if router_in_use() != "laya":
        return
    try:
        from router.laya_router import load, warmup
        load()
        print(f"[router] Laya loaded, first prediction {warmup():.0f}ms")
    except Exception as e:
        print(f"[router] Laya unavailable, using keywords: {e}")


def _laya_loaded() -> bool:
    try:
        from router import laya_router
        return laya_router._agent is not None
    except Exception:
        return False



class VideoAttachment(BaseModel):
    file: str
    name: str = "video"


class ChatRequest(BaseModel):
    conversation_id: str
    message: str
    model: str | None = None
    effort: str | None = None
    images: list[str] = []
    # Uploaded first through POST /videos; the file is the name it returned.
    videos: list[VideoAttachment] = []
    # Set when the user picked a skill in the composer; otherwise skills.named_in
    # may find one the message names ("run the build-taste skill").
    skill: str | None = None
    # Files and folders uploaded through POST /files, as the paths it returned.
    files: list[str] = []
    # Sent from the voice screen: short spoken replies, the fewest steps.
    voice: bool = False
    # Nothing from it is saved, and memory is neither read nor written.
    anonymous: bool = False
    # Plan mode: look around and write a plan, change nothing yet.
    plan_first: bool = False
    # Study first: a researcher looks the topic up and hands Shadow a brief.
    study: bool = False


class RenameRequest(BaseModel):
    title: str


class RerunRequest(BaseModel):
    """A regenerate, or an edit when `message` is set."""
    conversation_id: str
    message: str | None = None
    model: str | None = None
    effort: str | None = None


class CustomModelRequest(BaseModel):
    """One of the user's own models. BYOM needs only `model`; BYOK needs a
    base URL, a model name and a key."""
    kind: str
    label: str = ""
    model: str = ""
    base_url: str = ""
    key: str = ""
    vision: bool | None = None
    tools: bool | None = None


class CustomModelPatch(BaseModel):
    label: str | None = None
    model: str | None = None
    base_url: str | None = None
    key: str | None = None   # empty means "keep the stored one"
    vision: bool | None = None
    tools: bool | None = None
    # Token caps on a BYOK endpoint. 0 means no cap.
    cap_turn: int | None = None
    cap_day: int | None = None


class PreviewRequest(BaseModel):
    urls: list[str] = []


class OpenFileRequest(BaseModel):
    path: str
    # Show it in the file manager rather than open it.
    reveal: bool = False


class FeedbackRequest(BaseModel):
    conversation_id: str
    message_id: str
    rating: str | None = None       # "up", "down", or null to clear it
    reason_code: str | None = None  # only meaningful on a dislike
    reason: str = ""


class MemoryEdit(BaseModel):
    text: str | None = None
    core: bool | None = None


class NoteText(BaseModel):
    text: str


class QuizAnswers(BaseModel):
    index: int
    answers: list[int | None]


class PermissionAnswer(BaseModel):
    decision: str


class StopRequest(BaseModel):
    conversation_id: str


def _installed_models() -> dict[str, int] | None:
    """Each pulled model and its size in bytes."""
    try:
        return {m.model: int(m.size or 0) for m in ollama.list().models}
    except Exception:
        return None


def _sse(event: dict) -> str:
    return f"data: {json.dumps(event)}\n\n"


def _have_model(name: str, installed: dict[str, int]) -> bool:
    """Whether a model is pulled, allowing for the implied :latest tag.

    Ollama reports "nomic-embed-text:latest" but it is pulled and referred
    to as "nomic-embed-text", so a plain name has to match its :latest form
    or setup would download it again every time.
    """
    if name in installed:
        return True
    if ":" not in name:
        return f"{name}:latest" in installed
    return False


def _models(hw: dict) -> list[dict]:
    installed = _installed_models()
    models = []
    for cfg in all_tiers():
        reason = None
        size = (installed or {}).get(cfg["base_model"]) or (installed or {}).get(f"{cfg['base_model']}:latest")
        too_big = None if cfg.get("kind") == "byok" else safety.too_big(cfg["base_model"], size, hw)
        missing = installed is not None and not _have_model(cfg["base_model"], installed)
        no_room = no_disk_room(hw, cfg) if missing and not cfg.get("custom") else None
        if cfg.get("kind") == "byok" and offline():
            reason = "Offline mode is on, so nothing may leave this computer."
        elif cfg.get("kind") == "byok":
            reason = None
        elif (cfg.get("custom") and installed is not None
              and not _have_model(cfg["base_model"], installed)):
            reason = f"Not in your Ollama any more. Run: ollama pull {cfg['base_model']}"
        elif cfg.get("placeholder") or not cfg["base_model"]:
            reason = cfg.get("placeholder_reason") or "No model chosen for this tier yet."
        elif too_big:
            reason = too_big
        elif no_room:
            reason = no_room
        elif installed is not None and not _have_model(cfg["base_model"], installed):
            reason = f"Not downloaded. Run: ollama pull {cfg['base_model']}"
        # Deliberately field by field: a BYOK config carries an API key and
        # it must never reach a response.
        models.append({
            "id": cfg["tier"],
            "label": cfg["label"],
            "description": cfg["description"],
            "model": cfg["base_model"],
            "vision": cfg.get("vision", False),
            "tools": cfg.get("tools", True),
            "kind": cfg.get("kind", "builtin"),
            "custom": bool(cfg.get("custom")),
            # The one thing worth shouting about: this model sends the
            # conversation off this computer.
            "sends_data": cfg.get("kind") == "byok",
            "host": cfg.get("host", ""),
            "available": reason is None,
            "reason": reason,
            # Whether this computer can run it at all, apart from whether it
            # is downloaded yet: setup offers a tier that fits and isn't pulled.
            # Default stays on offer with a full disk: nothing fitting means "use
            # an API model", and there the download itself says what to free up.
            "fits": too_big is None and (no_room is None or cfg["tier"] == "default"),
            "needs": f"{cfg['download_gb'] + DISK_SPARE_GB:.0f} GB of free disk space" if no_room and not too_big else cfg.get("needs"),
            "expect": None if cfg.get("custom") or too_big else expect(hw, cfg),
            "strong": bool(cfg.get("strong")),
            "download_gb": cfg.get("download_gb"),
            "download_approx": bool(cfg.get("download_approx")),
        })
    return models


def _tool_list() -> list[dict]:
    profile = assistants.get_profile()
    out = []
    for group, names in TOOL_GROUPS.items():
        for name in names:
            if name in TOOLS:
                out.append({
                    "name": name,
                    "group": group,
                    "danger": TOOLS[name].get("danger", "safe"),
                    "description": TOOLS[name]["schema"]["function"]["description"],
                    "state": tool_state(name, profile),
                    "default": default_state(name),
                })
    return out


def _available_tools() -> list[str]:
    profile = assistants.get_profile()
    return [n for n in sorted(TOOLS.keys()) if tool_state(n, profile) != "off"]


def _log_turns() -> int:
    try:
        with open(LOG_PATH, "r", encoding="utf-8") as f:
            return sum(1 for line in f if line.strip())
    except FileNotFoundError:
        return 0


def _settings_payload() -> dict:
    hardware = get_hardware(get_workspace())
    installed = _installed_models()
    return {
        "version": VERSION,
        "settings": {**get_settings(), "router": router_in_use()},
        "profile": assistants.get_profile(),
        "models": _models(hardware),
        # Never includes an API key: custom.public() strips it to a hint.
        "custom_models": custom.public(),
        # Tokens each BYOK endpoint has used. Counts only - never a price,
        # because rates differ per provider and a wrong number is worse.
        "usage": usage_store.all_summaries(),
        "hardware": hardware,
        "recommended_model": recommend_tier(hardware, set(installed or ())),
        "cool": cool.report(hardware),
        "tools": _tool_list(),
        "laya_loaded": _laya_loaded(),
        "log": {"turns": _log_turns()},
        "memory": {"count": long_term.count()},
    }


def _route_adapters(route: str | None) -> list[str]:
    """"coding+research" -> ["coding", "research"]; chat and no route -> []."""
    return [r for r in (route or "").split("+") if r and r != "chat"]


def _remember(memory: ShortTermMemory, m: dict) -> None:
    """Put a saved message back into short-term memory, with the adapters
    its reply ran with, so sticky tools survive a restart."""
    try:
        meta = json.loads(m.get("meta") or "{}")
    except json.JSONDecodeError as e:
        print(f"[memory] a saved message has unreadable meta, rebuilding it without adapters: {e}")
        meta = {}
    memory.add(m["role"], m["content"], adapters=_route_adapters(meta.get("route")))


def _memory_for(cid: str) -> ShortTermMemory:
    with _sessions_lock:
        if cid not in sessions:
            memory = ShortTermMemory()
            for m in storage.recent_history(cid, memory.max_turns * 2):
                _remember(memory, m)
            memory.session["chat"] = cid
            sessions[cid] = memory
        return sessions[cid]


def _decode_images(raw: list[str]) -> list[str]:
    if len(raw) > MAX_IMAGES:
        raise HTTPException(status_code=400, detail=f"You can attach up to {MAX_IMAGES} images.")
    clean = []
    for item in raw:
        b64 = item.split(",", 1)[1] if item.startswith("data:") else item
        try:
            data = base64.b64decode(b64, validate=True)
        except (binascii.Error, ValueError):
            raise HTTPException(status_code=400, detail="One of the images couldn't be read.")
        if len(data) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=400, detail="One of the images is too large (max 8MB).")
        if storage.image_ext(data) is None:
            raise HTTPException(status_code=400, detail="Only JPEG, PNG, WebP and GIF images are supported.")
        clean.append(b64)
    return clean


def _tier_or_400(name: str | None) -> str | None:
    """A requested tier, or a plain explanation of why it can't be used."""
    if name is None:
        return None
    tier = normalize_tier(name)
    if tier is None:
        raise HTTPException(status_code=400,
                            detail=f"Unknown model '{name}'. The models are: {', '.join(TIER_ORDER)}.")
    cfg = load_tier_config(tier)
    if is_placeholder(tier):
        raise HTTPException(status_code=400, detail=cfg.get("placeholder_note")
                            or f"{cfg['label']} has no model behind it yet. Pick another model.")
    if cfg.get("kind") == "byok" and offline():
        raise HTTPException(
            status_code=400,
            detail=(f"{cfg['label']} sends the conversation to {cfg.get('host')}, and offline mode is on. "
                    "Turn offline mode off in Settings - Privacy, or pick a local model."))
    return tier


def _validate(req: ChatRequest) -> tuple[str, list[str], ShortTermMemory]:
    if not req.conversation_id or len(req.conversation_id) > 64:
        raise HTTPException(status_code=400, detail="Invalid conversation id.")
    req.model = _tier_or_400(req.model)
    if req.effort and req.effort not in EFFORT_STEPS:
        raise HTTPException(status_code=400, detail=f"Unknown effort '{req.effort}'.")

    text = req.message.strip()
    images = _decode_images(req.images)
    videos = _check_videos(req)
    if req.files and req.anonymous:
        raise HTTPException(status_code=400, detail="Files can't be sent in an anonymous chat yet, because the "
                                                    "copy would stay on this computer after the chat is gone.")
    if len(req.files) > MAX_ATTACHED:
        raise HTTPException(status_code=400, detail=f"You can attach up to {MAX_ATTACHED} files or folders at once.")
    if not text and not images and not videos and not req.files:
        raise HTTPException(status_code=400, detail="Message is empty.")
    if videos:
        text = (text or DEFAULT_VIDEO_PROMPT) + "".join(
            f"\n\n[Video attached: {v['name']}, file {v['file']}]" for v in videos)
    words = text
    if req.files:
        try:
            text = (text or DEFAULT_FILE_PROMPT) + attachments.lines_for(req.files)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from e
    memory = _memory_for(req.conversation_id)
    about_selection = selection.is_about_selection(text)
    if not images and not about_selection and screen.asks_about_screen(words):
        shot = _look_at_screen(req.model)
        images, memory.session["screen"] = [shot["image"]], shot
    if images and not load_tier_config(req.model).get("vision", False):
        raise HTTPException(status_code=400, detail="This model can't see images. Pick a different one.")
    if not req.skill and text and not about_selection:
        req.skill = skills.named_in(words, storage.last_skill(req.conversation_id))
    if req.skill:
        try:
            skills.load_for_turn(req.skill)
        except skills.SkillUnreviewed as e:
            raise HTTPException(status_code=403, detail=str(e)) from e
        except skills.SkillError as e:
            raise HTTPException(status_code=404, detail=str(e)) from e
    return text or DEFAULT_IMAGE_PROMPT, images, memory


def _look_at_screen(model: str | None) -> dict:
    cfg = load_tier_config(model)
    if cfg.get("kind") == "byok":
        raise HTTPException(status_code=400, detail=(
            f"{cfg['label']} sends the conversation to {cfg.get('host') or 'its provider'}, so Shadow won't show "
            "it your screen. Pick a local model to ask about your screen."))
    if not cfg.get("vision", False):
        raise HTTPException(status_code=400, detail="This model can't see your screen. Pick a different one.")
    try:
        return screen.capture()
    except screen.ScreenError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


# Kept apart from sessions: an anonymous chat closed while its reply is still
# running drops its session, and the reply must still not be saved.
_anonymous_chats: set[str] = set()


def _anonymous(cid: str) -> bool:
    return cid in _anonymous_chats


def _check_videos(req: ChatRequest) -> list[dict]:
    if not req.videos:
        return []
    if req.anonymous:
        raise HTTPException(status_code=400, detail="Videos can't be sent in an anonymous chat yet, because the "
                                                    "file would stay on this computer after the chat is gone.")
    if len(req.videos) > MAX_VIDEOS:
        raise HTTPException(status_code=400, detail=f"You can attach up to {MAX_VIDEOS} videos.")
    for v in req.videos:
        if not storage.video_path(v.file):
            raise HTTPException(status_code=400, detail="That video isn't on this computer any more. Attach it again.")
    # The name is shown to the model inside brackets, so nothing in it may close them or start a line.
    return [{"file": v.file, "name": " ".join(v.name.replace("[", "(").replace("]", ")").split())[:80] or "video"}
            for v in req.videos]


def _save_user_message(cid: str, text: str, images: list[str], aid: str, videos: list[dict] | None = None) -> None:
    if _anonymous(cid):
        return
    storage.ensure_conversation(cid, text, aid=aid)
    meta = {}
    if names := [storage.save_image(b, aid) for b in images]:
        meta["images"] = names
    if videos:
        meta["videos"] = videos
    storage.add_message(cid, "user", text, meta or None, aid=aid)


def _save_reply(cid: str, event: dict, aid: str) -> None:
    if _anonymous(cid):
        return
    # "skill" is the only thing a skill leaves behind: the name, so a later
    # "do that again with the same skill" resolves to something real.
    meta = {k: event.get(k) for k in ("route", "router", "model", "effort", "tools", "skill",
                                      "timing", "steps", "cool")}
    if event.get("plan_mode"):
        meta["plan_mode"] = True
    if event.get("remembered") is not None:
        meta["remembered"] = event["remembered"]
    if event.get("handoff"):
        meta["handoff"] = event["handoff"]
    if event.get("voice"):
        meta["voice"] = True
    storage.add_message(cid, "assistant", event["reply"], changes.stamp(meta), aid=aid)


@app.get("/status")
def status():
    settings = get_settings()
    profile = assistants.get_profile()
    hardware = get_hardware(get_workspace())
    return {
        "models": _models(hardware),
        "default_model": profile["model"],
        "efforts": list(EFFORT_STEPS.keys()),
        "default_effort": profile["effort"],
        "router": router_in_use(),
        "workspace": get_workspace(),
        "assistant": {"id": profile["id"], "name": profile["name"]},
        # The UI polls /status, so first-run setup is gated on a boolean here
        # rather than on a second request.
        "onboarded": settings["onboarded"],
        # Spend on the selected model, if it is one that bills. The status bar
        # shows it during a conversation, where a runaway turn is noticeable.
        "usage": usage_store.summary(profile["model"]) if custom.is_custom(profile["model"]) else None,
        "adapters": list_adapters(),
        "tools": _available_tools(),
        # So the dislike popover and feedback.json can't drift apart.
        "feedback_reasons": [{"code": c, "label": l} for c, l in feedback.REASONS.items()],
    }


@app.get("/settings")
def read_settings():
    return _settings_payload()


@app.put("/settings")
def write_settings(patch: dict = Body(...)):
    # Profile fields and global settings arrive together; split them.
    profile_fields = set(assistants.PROFILE_DEFAULTS)
    settings_patch = {k: v for k, v in patch.items() if k not in profile_fields}
    profile_patch = {k: v for k, v in patch.items() if k in profile_fields}

    if isinstance(profile_patch.get("tools"), dict):
        tools = {k: v for k, v in profile_patch["tools"].items() if k in TOOLS}
        merged = dict(assistants.get_profile().get("tools", {}))
        merged.update(tools)
        profile_patch["tools"] = merged
    if "custom_instructions" in profile_patch:
        profile_patch["custom_instructions"] = str(profile_patch["custom_instructions"]).strip()[:1000]

    try:
        if settings_patch:
            update_settings(settings_patch)
        if profile_patch:
            assistants.update_profile(profile_patch)
            if profile_patch.get("recent_chats") is False:
                recent.forget(assistants.active_id())
    except (ValueError, assistants.AssistantError) as e:
        raise HTTPException(status_code=400, detail=str(e))
    if patch.get("router") == "laya":
        _maybe_load_laya()
    return _settings_payload()


MAX_AUDIO_BYTES = 10 * 1024 * 1024  # a minute of 16kHz mono is about 2MB


@app.post("/stt")
async def speech_to_text(request: Request):
    """Audio in, text out. Local only: nothing here reaches the network."""
    too_large = HTTPException(status_code=413, detail="That recording is too large to transcribe. Keep it under a minute.")
    if _declared_length(request) > MAX_AUDIO_BYTES:
        raise too_large
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > MAX_AUDIO_BYTES:
            raise too_large
    data = bytes(data)
    try:
        return stt.transcribe(data)
    except stt.NoSpeech as e:
        # Not an error in Shadow: the microphone simply heard nothing useful.
        raise HTTPException(status_code=422, detail=str(e))
    except stt.SttError as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/stt/status")
def speech_status():
    return stt.status()


class SpeakRequest(BaseModel):
    text: str


@app.post("/tts")
def text_to_speech(req: SpeakRequest):
    """Text in, WAV out. Local only: after the one-time voice download,
    nothing here reaches the network."""
    try:
        return Response(content=tts.speak(req.text), media_type="audio/wav")
    except tts.TtsError as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/tts/status")
def voice_status():
    return tts.status()


@app.post("/preview")
async def link_previews(body: PreviewRequest):
    """Metadata for the links in a reply, so the UI can draw cards.

    Fetched here rather than in the browser: otherwise every link in a
    reply would hand the user's IP to that site. Failures come back as
    ok:false with a reason and the UI falls back to a plain link.
    """
    return await preview.previews(body.urls)


@app.get("/preview/image")
async def preview_image(u: str):
    """A card's image, passed through the brain for the same reason."""
    try:
        data, content_type = await preview.image(u)
    except preview.PreviewError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"That image couldn't be fetched: {e}") from e
    # Cached by the browser too: these never change for a given URL.
    return Response(content=data, media_type=content_type,
                    headers={"Cache-Control": "private, max-age=86400"})


# Anything not listed is revealed instead: `open` would run a script the model wrote.
OPENABLE = {
    ".txt", ".md", ".markdown", ".rtf", ".log", ".csv", ".tsv", ".json", ".yaml", ".yml",
    ".toml", ".xml", ".ini", ".pdf", ".html", ".htm", ".css",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp", ".ico",
    ".mp3", ".wav", ".m4a", ".ogg", ".flac", ".mp4", ".mov", ".webm",
    ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".odt", ".ods", ".odp",
}


def _open_command(full: str) -> tuple[list[str] | None, bool]:
    system = platform.system()
    ext = os.path.splitext(full)[1].lower()
    # A bundle such as Notes.app is a folder that `open` would launch.
    plain_dir = os.path.isdir(full) and not ext
    openable = plain_dir or (os.path.isfile(full) and ext in OPENABLE)
    if system == "Darwin":
        return (["open", full] if openable else ["open", "-R", full]), not openable
    if system == "Windows":
        return (None if openable else ["explorer", f"/select,{full}"]), not openable
    return (["xdg-open", full if openable else os.path.dirname(full)]), not openable


@app.post("/open-file")
def open_file(body: OpenFileRequest):
    import subprocess

    from tools.files import _safe_path

    try:
        full = _safe_path(body.path)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if not os.path.exists(full):
        raise HTTPException(status_code=404, detail=f"'{body.path}' isn't in the workspace any more.")

    command, revealed = _open_command(full)
    if body.reveal and platform.system() == "Darwin":
        command, revealed = ["open", "-R", full], True
    elif body.reveal and platform.system() == "Windows":
        command, revealed = ["explorer", f"/select,{full}"], True
    elif body.reveal:
        command, revealed = ["xdg-open", os.path.dirname(full)], True
    try:
        if command is None:
            os.startfile(full)
        else:
            result = subprocess.run(command, capture_output=True, text=True, timeout=10)
            # explorer /select exits 1 even when it worked.
            if result.returncode != 0 and command[0] != "explorer":
                raise HTTPException(status_code=500,
                                    detail=f"Couldn't open it: {result.stderr.strip() or 'no reason given'}")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Couldn't open it: {e}") from e
    return {"ok": True, "path": full, "revealed": revealed}


@app.get("/models/installed")
def installed_models():
    """What the user has pulled in Ollama, so BYOM is a choice from a list
    rather than a string they have to remember."""
    try:
        return {"models": custom.installed_ollama()}
    except custom.CustomError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e


# The embedder long-term memory runs on. Setup pulls it alongside the chat
# model, because without it memory fails on first use with nothing on screen
# to explain why.
EMBED_MODEL = "nomic-embed-text"


class PullRequest(BaseModel):
    model: str


@app.post("/models/pull")
def pull_model(req: PullRequest):
    """Download an Ollama model, reporting progress as it goes.

    Ollama fetches this from registry.ollama.ai, so it is an outbound call
    and offline mode has to block it - the same three-layer refusal the web
    tools use, checked here as well as in the UI.
    """
    name = (req.model or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Say which model to download.")
    if offline():
        raise HTTPException(
            status_code=403,
            detail="Blocked: offline mode is on, so nothing may be downloaded. "
                   "Turn it off in Settings - Privacy to pull a model.",
        )
    reason = safety.too_big(name, None)
    if reason:
        raise HTTPException(status_code=400, detail=f"{name} is too big for this computer, so it wasn't downloaded. {reason}.")
    tier = next((t for t in all_tiers(include_custom=False) if t["base_model"] == name), None)
    no_room = no_disk_room(get_hardware(get_workspace()), tier) if tier else None
    if no_room:
        raise HTTPException(status_code=400, detail=f"{name} wasn't downloaded. {no_room}. Free up some space, then try again.")

    def events():
        try:
            for chunk in ollama.pull(name, stream=True):
                status = getattr(chunk, "status", "") or ""
                completed = getattr(chunk, "completed", None)
                total = getattr(chunk, "total", None)
                yield _sse({
                    "type": "progress",
                    "model": name,
                    "status": status,
                    "completed": completed,
                    "total": total,
                })
            yield _sse({"type": "done", "model": name})
        except Exception as e:
            # Report it rather than ending the stream silently: a pull that
            # stops with no reason looks like a hung progress bar.
            print(f"[models] pull of {name} failed: {e}")
            yield _sse({"type": "error", "model": name,
                        "message": f"Couldn't download {name}: {e}"})

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@app.get("/models/needed")
def models_needed(tier: str = TIER_ORDER[0]):
    """What first-run setup still has to download for a tier.

    The UI asks before showing the download step, so a machine that already
    has both models skips the wait instead of watching two instant bars.
    """
    name = normalize_tier(tier) or TIER_ORDER[0]
    try:
        cfg = load_tier_config(name)
    except (ValueError, OSError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    wanted = []
    if cfg.get("base_model") and not cfg.get("custom"):
        wanted.append(cfg["base_model"])
    # The embedder is not optional: long-term memory has nothing to store
    # without it, and fails with no explanation on screen.
    wanted.append(EMBED_MODEL)
    wanted.append(video.VISION_MODEL)

    installed = _installed_models()
    if installed is None:
        # Ollama isn't answering. Don't claim everything is missing - say so,
        # and let the UI show the real reason.
        return {"wanted": wanted, "missing": [], "ollama_up": False}
    return {"wanted": wanted,
            "missing": [m for m in wanted if not _have_model(m, installed)
                        and not (m == video.VISION_MODEL and video.installed_name(installed))],
            "ollama_up": True}


class MailAccountRequest(BaseModel):
    provider: str
    address: str
    password: str | None = None
    imap_host: str | None = None
    imap_port: int | None = None
    smtp_host: str | None = None
    smtp_port: int | None = None


def _mail_presets() -> list[dict]:
    return [{"id": k, **v} for k, v in mail_account.PRESETS.items()]


@app.get("/conversations/{cid}/tasks")
def chat_tasks(cid: str):
    """What this chat started in the background, running or finished."""
    shell.reap()
    return {"tasks": background_tasks.for_chat(cid)}


@app.get("/tasks/{tid}")
def task_detail(tid: str):
    shell.reap()
    task = background_tasks.get(tid)
    if not task:
        raise HTTPException(status_code=404, detail="That task has ended and been cleared.")
    return {"task": task}


@app.post("/tasks/{tid}/stop")
def stop_task(tid: str):
    said = background_tasks.stop(tid)
    shell.reap()
    return {"result": said, "task": background_tasks.get(tid)}


@app.delete("/tasks/{tid}")
def dismiss_task(tid: str):
    if not background_tasks.dismiss(tid):
        raise HTTPException(status_code=409, detail="Only a task that has ended can be cleared. Stop it first.")
    return {"ok": True}


@app.get("/newspaper")
def newspaper_front():
    """Today's paper if there is one, the archive's dates, and whether one is
    being made right now."""
    from newspaper import paper
    running = paper._running["tid"]
    task = background_tasks.get(running) if running else None
    return {"paper": paper.latest(), "archive": paper.archive(),
            "making": task if task and task["status"] == "running" else None}


@app.get("/newspaper/{date}")
def newspaper_issue(date: str):
    from newspaper import paper
    found = paper.issue(date)
    if not found:
        raise HTTPException(status_code=404, detail=f"There's no paper for {date}.")
    return {"paper": found}


class NewspaperRequest(BaseModel):
    chat: str | None = None


@app.post("/newspaper")
def make_newspaper(body: NewspaperRequest):
    from newspaper import paper
    tid, said = paper.start(body.chat, assistants.get_profile())
    if not tid:
        raise HTTPException(status_code=403, detail=said)
    return {"task": tid, "message": said}


@app.get("/connectors")
def connectors():
    try:
        account = mail_account.public()
        problem = None
    except mail_account.MailError as e:
        account, problem = None, str(e)
    try:
        held, calendar_problem = calendars.public(), None
    except calendars.CalendarError as e:
        held, calendar_problem = [], str(e)
    return {"mail": account, "mail_problem": problem, "mail_presets": _mail_presets(),
            "calendars": held, "calendar_problem": calendar_problem, "calendar_help": calendars.HELP,
            "max_calendars": calendars.MAX_CALENDARS, "calendar_app": _calendar_app()}


def _calendar_app() -> dict:
    try:
        return {**calendars.app_config(), "available": calendar_app.available()}
    except calendars.CalendarError as e:
        return {"on": False, "names": None, "default": "", "available": calendar_app.available(), "problem": str(e)}


@app.get("/connectors/calendar-app")
def calendar_app_calendars():
    """The Mac's calendars, for picking which Shadow reads. Asking makes macOS
    show its Automation prompt the first time."""
    if not calendar_app.available():
        raise HTTPException(status_code=400, detail="The Calendar app is only on a Mac.")
    try:
        return {"calendars": calendar_app.list_calendars()}
    except calendar_app.AppError as e:
        raise HTTPException(status_code=400, detail=str(e)[:1].upper() + str(e)[1:]) from e


class CalendarAppRequest(BaseModel):
    on: bool
    names: list[str] | None = None
    default: str = ""


@app.put("/connectors/calendar-app")
def set_calendar_app(body: CalendarAppRequest):
    try:
        calendars.set_app(body.on, body.names, body.default)
    except calendars.CalendarError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"calendar_app": _calendar_app()}


@app.put("/connectors/mail")
def save_mail(body: MailAccountRequest):
    """Signs in first and stores nothing that can't. It reaches the mail
    server, so offline mode refuses it."""
    if offline():
        raise HTTPException(status_code=403, detail="Blocked: offline mode is on, so Shadow can't reach your mail "
                                                    "server. Turn it off in Settings - Privacy to add an account.")
    try:
        account, status = mail_account.save(body.model_dump())
    except mail_account.MailError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"mail": account, "status": status}


@app.post("/connectors/mail/test")
def test_mail():
    if offline():
        raise HTTPException(status_code=403, detail="Blocked: offline mode is on.")
    try:
        return {"status": mail_account.check()}
    except mail_account.MailError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.delete("/connectors/mail")
def remove_mail():
    mail_account.remove()
    return {"mail": None}


class CalendarRequest(BaseModel):
    name: str | None = None
    url: str


@app.post("/connectors/calendars")
def add_calendar(body: CalendarRequest):
    """Reads the calendar first and stores nothing that can't be read."""
    if offline():
        raise HTTPException(status_code=403, detail="Blocked: offline mode is on, so Shadow can't read the "
                                                    "calendar. Turn it off in Settings - Privacy to add one.")
    try:
        held, status = calendars.add(body.name or "", body.url)
    except calendars.CalendarError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"calendars": held, "status": status}


@app.post("/connectors/calendars/{cid}/test")
def test_calendar(cid: str):
    if offline():
        raise HTTPException(status_code=403, detail="Blocked: offline mode is on.")
    try:
        return {"status": calendars.check(cid)}
    except calendars.CalendarError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.delete("/connectors/calendars/{cid}")
def remove_calendar(cid: str):
    try:
        return {"calendars": calendars.remove(cid)}
    except calendars.CalendarError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/models/custom")
def custom_models():
    return {"models": custom.public()}


@app.post("/models/custom")
def add_custom_model(body: CustomModelRequest):
    try:
        if body.kind == "byom":
            entry = custom.add_byom(body.model, body.label, body.vision, body.tools)
        elif body.kind == "byok":
            entry = custom.add_byok(body.base_url, body.model, body.key, body.label,
                                    bool(body.vision), True if body.tools is None else bool(body.tools))
        else:
            raise HTTPException(status_code=400, detail="A model is either 'byom' or 'byok'.")
    except custom.CustomError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"model": entry, "models": custom.public()}


@app.patch("/models/custom/{mid}")
def patch_custom_model(mid: str, body: CustomModelPatch):
    patch = body.model_dump(exclude_none=True)
    try:
        entry = custom.update(mid, patch)
    except custom.CustomError as e:
        # A rejected cap is the user getting a number wrong, not a model that
        # has gone missing, so it mustn't come back as a 404.
        status = 400 if "cap" in str(e).lower() else 404
        raise HTTPException(status_code=status, detail=str(e)) from e
    return {"model": entry, "models": custom.public()}


@app.delete("/models/custom/{mid}")
def delete_custom_model(mid: str):
    if not custom.remove(mid):
        raise HTTPException(status_code=404, detail="That model isn't in your list.")
    # An assistant pointing at it would otherwise be stuck on a model that
    # no longer exists, so it falls back to the floor.
    moved = []
    for aid in assistants.list_ids():
        # The stored value, not the normalized one: reading a profile already
        # falls back to the floor, which would hide the stale id.
        if assistants.raw_model(aid) == mid:
            assistants.update_profile({"model": TIER_ORDER[0]}, aid)
            moved.append(aid)
    return {"ok": True, "models": custom.public(), "moved_to_default": moved}


@app.post("/models/custom/{mid}/test")
def test_custom_model(mid: str):
    """One small request, so a broken endpoint is found here rather than
    halfway through a conversation."""
    entry = custom.get(mid)
    if entry is None:
        raise HTTPException(status_code=404, detail="That model isn't in your list.")
    if entry["kind"] == "byom":
        caps = custom.detect_ollama(entry["model"])
        if not caps["detected"]:
            return {"ok": False, "detail": f"Ollama didn't report on {entry['model']}. Is it still pulled?"}
        return {"ok": True, "vision": caps["vision"], "tools": caps["tools"],
                "detail": (f"{entry['model']} is in your Ollama. Tool calling: "
                           f"{'yes' if caps['tools'] else 'no'}; vision: {'yes' if caps['vision'] else 'no'}.")}
    if offline():
        return {"ok": False, "detail": "Offline mode is on, so Shadow can't reach that endpoint."}
    import providers
    result = providers.probe(load_tier_config(mid))
    if result.get("ok") and not result.get("tools", True):
        custom.update(mid, {"tools": False})
    return result


class AssistantRequest(BaseModel):
    name: str
    profile: dict | None = None


@app.get("/assistants")
def list_assistants():
    """Every assistant, for the dashboard. Includes how much each one owns,
    so a card can say what deleting it would cost."""
    return {
        "assistants": assistants.summaries(),
        "max": assistants.MAX_ASSISTANTS,
        "active": assistants.active_id(),
    }


@app.post("/assistants")
def create_assistant(req: AssistantRequest):
    try:
        profile = assistants.create(req.name, req.profile)
    except assistants.AssistantError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    print(f"[assistants] created {profile['id']} ({profile['name']})")
    return {"assistant": profile}


@app.post("/assistants/{aid}/activate")
def activate_assistant(aid: str):
    if aid not in assistants.list_ids():
        raise HTTPException(status_code=404, detail="That assistant doesn't exist any more.")
    assistants.set_active(aid)
    # Short-term memory is keyed by conversation id alone, so anything left
    # in it belongs to the assistant we just switched away from.
    _clear_sessions()
    # Create this assistant's tables if it has never been chatted to. Both
    # resolve their path through assistants.* on every call, so they pick up
    # the new active assistant with no further plumbing.
    storage.init()
    long_term.init()
    threading.Thread(target=past_chats.index_quietly, args=(aid,), name="past-chats", daemon=True).start()
    profile = assistants.get_profile(aid)
    print(f"[assistants] active assistant is now {aid} ({profile['name']})")
    return {"assistant": profile}


@app.patch("/assistants/{aid}")
def patch_assistant(aid: str, patch: dict = Body(...)):
    """Edit any assistant, active or not.

    PUT /settings only ever writes to the active assistant, so without this
    the dashboard would have to switch to an assistant just to rename it -
    a side effect nobody asked for. Tool states merge the same way, against
    this assistant's own profile rather than the active one's.
    """
    if aid not in assistants.list_ids():
        raise HTTPException(status_code=404, detail="That assistant doesn't exist any more.")

    fields = {k: v for k, v in patch.items() if k in assistants.PROFILE_DEFAULTS}
    if not fields:
        raise HTTPException(status_code=400, detail="Nothing to change.")

    if isinstance(fields.get("tools"), dict):
        tools = {k: v for k, v in fields["tools"].items() if k in TOOLS}
        merged = dict(assistants.get_profile(aid).get("tools", {}))
        merged.update(tools)
        fields["tools"] = merged
    if "name" in fields:
        name = str(fields["name"]).strip()
        if not name:
            raise HTTPException(status_code=400, detail="Give the assistant a name.")
        fields["name"] = name[:40]
    if "custom_instructions" in fields:
        fields["custom_instructions"] = str(fields["custom_instructions"]).strip()[:1000]

    try:
        profile = assistants.update_profile(fields, aid)
    except (ValueError, OSError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"assistant": profile}


@app.delete("/assistants/{aid}")
def delete_assistant(aid: str):
    """Destroys the assistant's chats, memory and images. The UI confirms
    with the real counts before calling this."""
    try:
        removed = assistants.delete(aid)
    except assistants.AssistantError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except OSError as e:
        raise HTTPException(status_code=500,
                            detail=f"Couldn't delete that assistant's folder: {e}") from e
    try:
        routines.forget_assistant(aid)
    except routines.RoutineError as e:
        print(f"[routines] {e}")
    _clear_sessions()
    storage.init()
    long_term.init()
    print(f"[assistants] deleted {aid} ({removed['name']}): "
          f"{removed['chats']} chats, {removed['memories']} memories")
    return {"removed": removed, "active": assistants.active_id()}


@app.get("/skills")
def list_skills():
    """For the composer's slash menu and the Settings list. Deliberately not
    part of /status and never put in a prompt: Shadow only knows about a skill
    when the user invokes one by name."""
    return {"skills": skills.list_skills()}


@app.get("/skills/{name}")
def get_skill(name: str):
    try:
        return skills.load(name)
    except skills.SkillError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e


class SkillApproval(BaseModel):
    sha256: str


@app.post("/skills/{name}/approve")
def approve_skill(name: str, req: SkillApproval):
    """The user read this exact version of an added skill in the review
    dialog and chose to use it."""
    try:
        return {"skill": skills.approve(name, req.sha256)}
    except skills.SkillError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


class SkillAdd(BaseModel):
    content: str | None = None
    url: str | None = None
    filename: str | None = None
    name: str | None = None
    replace: bool = False


@app.post("/skills")
def add_skill(req: SkillAdd):
    if bool(req.content) == bool(req.url):
        raise HTTPException(status_code=400, detail="Send either the skill file or a link to one.")
    try:
        if req.url:
            skill = skills.add_from_link(req.url, req.name, req.replace)
        else:
            if len(req.content) > skills.MAX_CHARS * 4:
                raise skills.SkillError(f"That file is bigger than a skill can be ({skills.MAX_CHARS} characters at most).")
            source = f"file: {os.path.basename(req.filename or 'pasted text')}"
            skill = skills.install(req.content, name=req.name, filename=req.filename, source=source,
                                   replace=req.replace)
    except skills.SkillExists as e:
        raise HTTPException(status_code=409, detail=str(e)) from e
    except skills.SkillError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"skill": skill}


@app.delete("/skills/{name}")
def delete_skill(name: str):
    try:
        skills.remove(name)
    except skills.SkillError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"removed": name}


@app.get("/privacy")
def privacy_report():
    """What can leave this computer, and what is stored on it."""
    return privacy.report(LOG_PATH)


@app.delete("/data/chats")
def clear_chats():
    removed = storage.delete_all_conversations()
    recent.forget(assistants.active_id())
    review.forget(assistants.active_id())
    _clear_sessions()
    return {"ok": True, "removed": removed}


@app.get("/data/log/export")
def export_log():
    if not os.path.exists(LOG_PATH):
        raise HTTPException(status_code=404, detail="There's no log yet.")
    return FileResponse(LOG_PATH, media_type="application/x-ndjson", filename="shadow-turns.jsonl")


@app.delete("/data/log")
def clear_log():
    try:
        os.remove(LOG_PATH)
    except FileNotFoundError:
        pass
    return {"ok": True}


@app.post("/files")
async def upload_file(request: Request, path: str, top: str | None = None):
    """One attached file's bytes, copied into the workspace's Attachments
    folder. A dropped folder comes file by file: `top` is what its first
    file was given."""
    try:
        top, full = attachments.place(path, top)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    part, size = full + ".part", 0
    try:
        with open(part, "wb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > attachments.MAX_FILE_BYTES:
                    raise HTTPException(status_code=413, detail=f"{os.path.basename(path)} is over 200 MB, so it can't be attached.")
                out.write(chunk)
        os.replace(part, full)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return {"path": top, "bytes": size}


@app.delete("/files")
def take_back_file(path: str):
    """Removed from the composer before it was sent."""
    return {"ok": attachments.take_back(path)}


def _file_info(path: str) -> dict:
    try:
        return attachments.info(path)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=f"'{path}' isn't in the workspace any more.") from e
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.get("/files/info")
def file_info(path: str):
    return _file_info(path)


@app.get("/files/download")
def download_file(path: str):
    found = _file_info(path)
    full = os.path.join(get_workspace(), found["path"])
    if not found["folder"]:
        return FileResponse(full, filename=found["name"], content_disposition_type="attachment")
    try:
        target = attachments.zipped(path)
    except attachments.AttachError as e:
        raise HTTPException(status_code=413, detail=str(e)) from e
    return FileResponse(target, filename=f"{found['name']}.zip", media_type="application/zip",
                        content_disposition_type="attachment", background=BackgroundTask(os.remove, target))


@app.post("/videos")
async def upload_video(request: Request, name: str):
    """The video's bytes as the body, saved for a message to attach. Streamed to
    disk, never held in memory: a phone video is easily a gigabyte."""
    ext = os.path.splitext(name)[1].lower()
    if ext not in video.VIDEO_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only MP4, MOV, M4V, MKV, WebM, AVI and 3GP videos can be attached.")
    folder = assistants.videos_dir()
    os.makedirs(folder, exist_ok=True)
    file = f"v{uuid.uuid4().hex}{ext}"
    part = os.path.join(folder, file + ".part")
    size = 0
    try:
        with open(part, "wb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_VIDEO_BYTES:
                    raise HTTPException(status_code=413, detail="That video is over 2 GB. Trim it and attach it again.")
                out.write(chunk)
        try:
            info = await run_in_threadpool(video.probe, part)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=f"{name} {e}") from e
        os.replace(part, os.path.join(folder, file))
    finally:
        if os.path.exists(part):
            os.remove(part)
    return {"file": file, "name": name, "bytes": size, "seconds": info["duration"]}


@app.get("/images/{name}")
def image(name: str):
    path = storage.image_path(name)
    if path is None:
        raise HTTPException(status_code=404, detail="Image not found.")
    return FileResponse(path)


@app.get("/conversations")
def conversations():
    return storage.list_conversations()


@app.get("/conversations/{cid}")
def conversation(cid: str):
    conv = storage.get_conversation(cid)
    if conv is None:
        raise HTTPException(status_code=404, detail="That chat doesn't exist.")
    # A reply can still be running after the page that started it reloaded;
    # the UI needs to know, or it shows the question unanswered and lets
    # the user send into a chat that will answer 409.
    with _sessions_lock:
        running = cid in _busy
    return {**conv, "running": running}


@app.patch("/conversations/{cid}")
def rename_conversation(cid: str, body: RenameRequest):
    title = " ".join(body.title.split())[:80]
    if not title:
        raise HTTPException(status_code=400, detail="The title can't be empty.")
    if not storage.rename_conversation(cid, title):
        raise HTTPException(status_code=404, detail="That chat doesn't exist.")
    return {"ok": True}


@app.delete("/conversations/{cid}")
def delete_conversation(cid: str):
    storage.delete_conversation(cid)
    recent.forget_chat(assistants.active_id(), cid)
    review.forget_chat(assistants.active_id(), cid)
    _drop_session(cid)
    return {"ok": True}


@app.post("/permission/{pid}")
def answer_permission(pid: str, body: PermissionAnswer):
    if body.decision not in ("allow", "deny", "always", "always_command"):
        raise HTTPException(status_code=400, detail="Decision must be allow, deny, always or always_command.")
    if not permissions.resolve(pid, body.decision):
        raise HTTPException(status_code=404, detail="This request has expired.")
    return {"ok": True}


def _rerun_setup(req: RerunRequest, new_text: str | None) -> tuple[str, list[str], str | None, ShortTermMemory]:
    """Prepare a conversation for running its last turn again.

    Everything after the user's message goes - the old reply is replaced,
    not appended, so chats.db never holds an orphaned answer. Short-term
    memory is rebuilt from the turns *before* this one, or the message would
    appear twice: once as history and once as the question.
    """
    cid = req.conversation_id
    if not cid or len(cid) > 64:
        raise HTTPException(status_code=400, detail="Invalid conversation id.")
    req.model = _tier_or_400(req.model)
    if req.effort and req.effort not in EFFORT_STEPS:
        raise HTTPException(status_code=400, detail=f"Unknown effort '{req.effort}'.")

    user = storage.last_user_message(cid)
    if user is None:
        raise HTTPException(status_code=404, detail="There's nothing to run again in this chat yet.")

    text = (new_text if new_text is not None else user["content"]).strip()
    names = user["meta"].get("images") or []
    if not text and not names:
        raise HTTPException(status_code=400, detail="A message can't be empty.")

    images = []
    for name in names:
        b64 = storage.image_b64(name)
        if b64:
            images.append(b64)
        else:
            print(f"[chat] image {name} is missing from disk; running without it")
    if images and not load_tier_config(req.model).get("vision", False):
        raise HTTPException(status_code=400,
                            detail="This message has images and the chosen model can't see them. Pick a different one.")

    # The reply being replaced says which skill the user invoked, so a
    # regenerate runs the same way the first attempt did.
    old_reply = storage.message_after(cid, user["seq"])
    skill = (old_reply or {}).get("meta", {}).get("skill")

    storage.delete_after(cid, user["seq"])

    if new_text is not None and text != user["content"]:
        # Only re-title when the title was generated from this message in the
        # first place: a title the user typed themselves stays theirs.
        auto_title = storage.title_from(user["content"])
        if storage.first_message_id(cid) == user["id"] and storage.conversation_title(cid) == auto_title:
            storage.rename_conversation(cid, storage.title_from(text))
        storage.update_message(user["id"], content=text)

    memory = ShortTermMemory()
    for m in storage.history_before(cid, user["seq"], memory.max_turns * 2):
        _remember(memory, m)
    with _sessions_lock:
        # The shell's folder, the task list and the chat's id outlive a re-run.
        old = sessions.get(cid)
        memory.session = old.session if old else {}
        memory.session["chat"] = cid
        sessions[cid] = memory

    return text, images, skill, memory


def _turn_error(cid: str, exc: Exception, model: str | None, aid: str) -> dict:
    """Translate a failed turn into something the user can act on, and save
    the plain words rather than the library's.

    The saved copy is the message text, which carries the command or the next
    step inside it - so a reopened chat loses the button the stream offered,
    not the information.
    """
    try:
        tier = normalize_tier(model) or assistants.get_profile(aid)["model"]
        base = load_tier_config(tier).get("base_model")
    except (ValueError, OSError, assistants.AssistantError, SettingsError):
        tier, base = None, None
    event = errors.event(exc, model=base, tier=tier)
    print(f"[chat] {event['kind']}: {event.get('detail') or event['message']}")
    if event["kind"] in ("unknown", "broken"):
        traceback.print_exception(exc)
    if not _anonymous(cid):
        storage.add_message(cid, "error", event["message"], aid=aid)
    return event


class _Partial:
    """What a turn has put on screen so far, kept the way the UI shows it, so
    a stopped reply is saved as it was seen: text written before a tool call
    is dropped, because it is usually "let me check" and the UI clears it."""

    def __init__(self):
        self.text = ""
        self.meta: dict = {}
        self.tools: list[dict] = []
        self._running: dict | None = None

    def see(self, event: dict) -> None:
        kind = event["type"]
        if kind == "route":
            self.meta = {k: event.get(k) for k in ("route", "router", "model", "effort", "skill", "steps", "cool")}
        elif kind == "token":
            self.text += event["text"]
        elif kind == "tool_start":
            self.text = ""
            self._running = {"name": event["name"], "args": event["args"]}
        elif kind == "tool_end" and self._running:
            self.tools.append({**self._running, "result": event["result"]})
            self._running = None
        elif kind == "permission":
            self.text = ""
            self.tools.append({"kind": "permission", "id": event["id"], "name": event["name"],
                               "args": event["args"], "preview": event.get("preview"),
                               "rule": event.get("rule"), "once": event.get("once", False),
                               "decision": None})
        elif kind == "permission_result":
            for t in self.tools:
                if t.get("kind") == "permission" and t["id"] == event["id"]:
                    t["decision"] = event["decision"]

    def waiting_permissions(self) -> list[str]:
        return [t["id"] for t in self.tools if t.get("kind") == "permission" and t["decision"] is None]

    def finished_tools(self) -> list[dict]:
        # An approval still open when the turn stopped was denied by the stop;
        # saved undecided, a reopened chat would offer Allow for a dead turn.
        tools = [{**t, "decision": "deny"} if t.get("kind") == "permission" and t["decision"] is None else t
                 for t in self.tools]
        # A tool the stream announced but never ran: the turn stops at an
        # event, so it was stopped before the call, not halfway through it.
        if self._running:
            return tools + [{**self._running, "result": "Not run: the reply was stopped first."}]
        return tools


# Turns that can be stopped, by conversation, guarded by _sessions_lock.
_stops: dict[str, tuple[threading.Event, _Partial]] = {}


def _save_stopped(cid: str, text: str, images: list[str], partial: _Partial,
                  memory: ShortTermMemory | None, aid: str) -> None:
    """Keep a reply that was cut short as far as it got, marked stopped, so
    the chat on disk matches what was on screen and the next turn knows the
    question was asked. A reply stopped before it wrote anything is saved
    too, empty: without it the question sits in the chat with no answer and
    no sign that it was stopped."""
    try:
        reply = partial.text.strip()
        if memory is not None:
            memory.add("user", text, images)
        tools = partial.finished_tools()
        if not _anonymous(cid):
            storage.add_message(cid, "assistant", reply,
                                changes.stamp({**partial.meta, "tools": tools, "stopped": True}), aid=aid)
        if memory is not None:
            memory.add("assistant", reply, adapters=_route_adapters(partial.meta.get("route")))
        print(f"[chat] stopped, saved {len(reply)} characters and {len(tools)} tool calls")
    except Exception as e:
        print(f"[chat] couldn't save the stopped reply: {e}")


def stop_turns() -> None:
    """For quitting: every running turn ends now and saves what it wrote."""
    with _sessions_lock:
        running = list(_stops.values())
    for stop, partial in running:
        stop.set()
        for pid in partial.waiting_permissions():
            permissions.resolve(pid, "deny")
    if running:
        safety.cut()


def turns_ended(within: float) -> bool:
    deadline = time.monotonic() + within
    while time.monotonic() < deadline:
        with _sessions_lock:
            if not _stops:
                return True
        time.sleep(0.05)
    return False


def _forget_turn(cid: str, claim: object, stop: threading.Event) -> None:
    with _sessions_lock:
        if _stops.get(cid, (None,))[0] is stop:
            del _stops[cid]
    _release(cid, claim)


def _abandon(cid: str, stop: threading.Event, partial: _Partial, stream) -> None:
    """Stop a turn whose browser went away. Once the server drops a stream
    nothing asks it for another event, so the turn would sit half-done,
    holding the chat, until garbage collection happened to close it. It is
    run to its end here instead, which with `stop` set is one event away."""
    with _sessions_lock:
        running = _stops.get(cid, (None,))[0] is stop
    if not running:
        return
    print(f"[chat] the browser left {cid} mid-reply, stopping the turn")
    stop.set()
    for pid in partial.waiting_permissions():
        permissions.resolve(pid, "deny")
    threading.Thread(target=_drain, args=(cid, stream), daemon=True).start()


def _drain(cid: str, stream) -> None:
    deadline = time.monotonic() + 15 * 60
    while time.monotonic() < deadline:
        try:
            next(stream)
        except StopIteration:
            return
        except ValueError as e:
            # The thread the server gave up on is still inside next().
            if "already executing" not in str(e):
                print(f"[chat] couldn't finish the abandoned turn in {cid}: {e}")
                return
            time.sleep(0.2)
    print(f"[chat] the abandoned turn in {cid} was still running after 15 minutes, leaving it")


class _TurnResponse(StreamingResponse):
    def __init__(self, content, on_gone):
        super().__init__(content, media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
        self._on_gone = on_gone

    async def __call__(self, scope, receive, send):
        try:
            await super().__call__(scope, receive, send)
        finally:
            self._on_gone()


def _stream_turn_response(cid: str, text: str, memory: ShortTermMemory, model, effort,
                          images: list[str], skill: str | None, aid: str, claim: object,
                          voice: bool = False, plan_first: bool = False, study_first: bool = False):
    stop = threading.Event()
    partial = _Partial()
    with _sessions_lock:
        _stops[cid] = (stop, partial)

    def events():
        finished = False
        turn = stream_turn(text, memory, model, effort, images, skill, aid, voice=voice, plan_first=plan_first,
                           study_first=study_first)
        try:
            for event in turn:
                if stop.is_set():
                    break
                if event["type"] == "done":
                    _save_reply(cid, event, aid)
                    finished = True
                else:
                    partial.see(event)
                yield _sse(event)
                if stop.is_set() and not finished:
                    break
        except Exception as e:
            # Stopping cuts the model off, which is no failure to report.
            if not stop.is_set():
                finished = True
                yield _sse(_turn_error(cid, e, model, aid))
        finally:
            # Reached by Stop, and also when the browser simply went away:
            # the generator is closed then, and lands here the same way.
            turn.close()
            if not finished:
                _save_stopped(cid, text, images, partial, memory, aid)
            _forget_turn(cid, claim, stop)

    stream = events()
    weakref.finalize(stream, _forget_turn, cid, claim, stop)
    return _TurnResponse(stream, on_gone=lambda: _abandon(cid, stop, partial, stream))


def _claimed(cid: str, setup):
    claim = _claim(cid)
    try:
        return setup(claim)
    except BaseException:
        _release(cid, claim)
        raise


@app.post("/chat/regenerate")
def chat_regenerate(req: RerunRequest):
    """Answer the same question again, fresh. Uses whatever model and effort
    the pickers are on now, not the ones the first reply used."""
    aid = assistants.active_id()
    cid = req.conversation_id

    def setup(claim):
        text, images, skill, memory = _rerun_setup(req, None)
        return _stream_turn_response(cid, text, memory, req.model, req.effort, images, skill,
                                     aid, claim)

    return _claimed(cid, setup)


@app.post("/chat/edit")
def chat_edit(req: RerunRequest):
    """Change the last question and answer it again."""
    if req.message is None:
        raise HTTPException(status_code=400, detail="Send the new text of the message.")
    aid = assistants.active_id()
    cid = req.conversation_id

    def setup(claim):
        text, images, skill, memory = _rerun_setup(req, req.message)
        return _stream_turn_response(cid, text, memory, req.model, req.effort, images, skill,
                                     aid, claim)

    return _claimed(cid, setup)


@app.get("/feedback/details")
def feedback_details():
    """What someone may choose to add to their feedback, for them to read before anything is sent."""
    return feedback_send.details(VERSION)


@app.post("/feedback/send")
def feedback_send_now(body: feedback_send.Feedback):
    try:
        feedback_send.send(body)
    except feedback_send.NotSent as e:
        raise HTTPException(status_code=502, detail=str(e))
    return {"ok": True}


class WindowError(BaseModel):
    message: str = Field(max_length=2000)
    where: str = Field(default="", max_length=6000)


@app.post("/window-error")
def window_error(body: WindowError):
    """The window's own errors, kept in the same log as the brain's."""
    print(f"[window] {body.message}\n{body.where}".rstrip())
    return {"ok": True}


@app.post("/feedback")
def rate_reply(body: FeedbackRequest):
    """A thumb up or down on one reply. Stored twice on purpose: in the
    message's meta so the UI still shows it after a refresh, and in
    data/feedback.json with the whole turn, which is the training signal."""
    message = storage.get_message(body.message_id)
    if message is None:
        raise HTTPException(status_code=404,
                            detail="That reply isn't saved yet, so it can't be rated. Try again in a moment.")
    if message["role"] != "assistant":
        raise HTTPException(status_code=400, detail="Only Shadow's replies can be rated.")

    question = storage.user_before(message["conversation_id"], message["seq"])
    try:
        record = feedback.record(
            body.message_id,
            body.rating,
            conversation_id=message["conversation_id"],
            user_input=(question or {}).get("content", ""),
            reply=message["content"],
            meta=message["meta"],
            reason_code=body.reason_code,
            reason=body.reason,
        )
    except feedback.FeedbackError as e:
        raise HTTPException(status_code=500, detail=str(e)) from e

    storage.update_message(body.message_id, meta_patch={
        "rating": body.rating,
        "rating_reason": (body.reason or "").strip()[:feedback.MAX_REASON] or None,
        "rating_reason_code": body.reason_code or None,
        "rating_reason_label": feedback.REASONS.get(body.reason_code or "") or None,
    })
    return {"ok": True, "rating": body.rating, "stored": record is not None, "stats": feedback.stats()}


@app.post("/messages/{mid}/quiz")
def save_quiz_answers(mid: str, body: QuizAnswers):
    """The options picked on a quiz card, kept in the reply's meta so a
    reopened chat shows what was answered instead of a fresh quiz."""
    message = storage.get_message(mid)
    if message is None:
        raise HTTPException(status_code=404, detail="That reply isn't saved yet. Try again in a moment.")
    tools = message["meta"].get("tools") or []
    call = tools[body.index] if 0 <= body.index < len(tools) else None
    if not call or call.get("name") != "show_quiz":
        raise HTTPException(status_code=400, detail="There's no quiz at that place in this reply.")
    try:
        questions = display.quiz_questions((call.get("args") or {}).get("questions"))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"That quiz couldn't be read: {e}.") from e
    if len(body.answers) > len(questions) or any(
            a is not None and not 0 <= a < len(q["options"]) for a, q in zip(body.answers, questions)):
        raise HTTPException(status_code=400, detail="Those answers don't fit this quiz.")
    quiz = message["meta"].get("quiz") or {}
    before = quiz.get(str(body.index)) or []
    saved = {**quiz, str(body.index): body.answers}
    storage.update_message(mid, meta_patch={"quiz": saved})
    # The card sends every pick so far each time; only the new ones count.
    wrong = [q for i, (a, q) in enumerate(zip(body.answers, questions))
             if a is not None and a != q["answer"] and (i >= len(before) or before[i] is None)]
    try:
        review.missed(assistants.active_id(), message["conversation_id"], wrong,
                      str((call.get("args") or {}).get("source") or "")[:120])
    except (review.ReviewError, OSError) as e:
        print(f"[review] couldn't keep the missed questions: {e}")
    return {"ok": True, "quiz": saved}


class ReviewAnswer(BaseModel):
    picked: int


@app.get("/review")
def get_review():
    try:
        return review.due(assistants.active_id())
    except review.ReviewError as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/review/{qid}")
def answer_review(qid: str, body: ReviewAnswer):
    try:
        return review.answer(assistants.active_id(), qid, body.picked)
    except review.ReviewError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.delete("/review/{qid}")
def remove_review(qid: str):
    try:
        return {"ok": review.remove(assistants.active_id(), qid)}
    except review.ReviewError as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


def _changed_reply(mid: str) -> dict:
    message = storage.get_message(mid)
    if message is None:
        raise HTTPException(status_code=404, detail="That reply isn't saved yet. Try again in a moment.")
    return message


@app.get("/messages/{mid}/changes")
def reply_changes(mid: str):
    """What a reply did to the workspace's files, compared with them now."""
    try:
        return changes.of(_changed_reply(mid))
    except changes.ChangeError as e:
        raise HTTPException(status_code=409, detail=str(e)) from e


@app.post("/messages/{mid}/undo")
def undo_changes(mid: str):
    cid = _changed_reply(mid)["conversation_id"]
    claim = _claim(cid)
    try:
        # Read again under the claim, so two clicks can't both undo it.
        paths = changes.undo(_changed_reply(mid))
        storage.update_message(mid, meta_patch={"undone": paths})
    except (changes.ChangeError, OSError) as e:
        raise HTTPException(status_code=409, detail=f"Couldn't undo that: {e}") from e
    finally:
        _release(cid, claim)
    return {"undone": paths}


@app.get("/feedback")
def feedback_summary():
    return {"reasons": [{"code": c, "label": l} for c, l in feedback.REASONS.items()],
            "stats": feedback.stats()}


@app.get("/search")
def search_chats(q: str = "", limit: int = 30):
    """Titles and message text. Two characters minimum, or every chat matches."""
    query = (q or "").strip()
    if len(query) < 2:
        return {"query": query, "results": [], "short": True}
    return {"query": query, "results": storage.search(query, max(1, min(limit, 100))), "short": False}


@app.get("/conversations/{cid}/export")
def export_conversation(cid: str, format: str = "md"):
    if format not in ("md", "json"):
        raise HTTPException(status_code=400, detail="Export format is 'md' or 'json'.")
    conv = storage.get_conversation(cid)
    if conv is None:
        raise HTTPException(status_code=404, detail="That chat doesn't exist.")
    return export.build(conv, format, assistants.get_profile()["name"])


@app.post("/chat")
def chat(req: ChatRequest):
    aid = assistants.active_id()
    cid = req.conversation_id
    claim = _claim(cid)
    try:
        text, images, memory = _validate(req)
        _save_user_message(cid, text, images, aid, _check_videos(req))
        try:
            result = handle_turn(text, memory, req.model, req.effort, images, req.skill, aid)
        except Exception as e:
            event = _turn_error(cid, e, req.model, aid)
            raise HTTPException(status_code=500, detail=event["message"])
        _save_reply(cid, result, aid)
        return result
    finally:
        _release(cid, claim)


@app.post("/chat/stream")
def chat_stream(req: ChatRequest):
    aid = assistants.active_id()
    cid = req.conversation_id

    def setup(claim):
        text, images, memory = _validate(req)
        if req.anonymous:
            if storage.get_conversation(cid) is not None:
                raise HTTPException(status_code=400, detail="A saved chat can't become anonymous. Start an anonymous one.")
            memory.session["anonymous"] = True
            _anonymous_chats.add(cid)
        _save_user_message(cid, text, images, aid, _check_videos(req))
        return _stream_turn_response(cid, text, memory, req.model, req.effort,
                                     images, req.skill, aid, claim, req.voice, req.plan_first, req.study)

    return _claimed(cid, setup)


class WarmRequest(BaseModel):
    model: str | None = None
    conversation_id: str | None = None


@app.post("/router/warm")
def warm_router(body: WarmRequest | None = None):
    """Called by the composer when someone starts typing. Laya slows to its
    cold speed after under a minute idle, so a discarded prediction now means
    the message they're writing is routed at warm speed. Returns at once; the
    prediction runs on a thread."""
    from router import laya_router
    router = laya_router.warm_in_background() if router_in_use() == "laya" else "not used"
    return {"state": router, "model": _warm_model(body.model if body else None,
                                                   body.conversation_id if body else None)}


def _warm_model(picked: str | None, cid: str | None = None) -> str:
    """Loads the model the next message will use: the one picked in the
    composer, which is sent with the message, else the assistant's own. It
    used to load the assistant's always, so picking Default still loaded the
    9B and the message then waited for the 4B."""
    try:
        cfg = load_tier_config(picked or assistants.get_profile()["model"])
    except ValueError as e:
        print(f"[model] nothing to load ahead: {e}")
        return "unknown"
    if cfg.get("kind") == "byok" or not cfg.get("base_model"):
        return "not used"
    with _sessions_lock:
        memory = sessions.get(cid) if cid else None
    start = chat_start(memory, cfg["base_model"]) if memory else None
    return providers.preload(cfg["base_model"], start)


@app.post("/chat/stop")
def chat_stop(req: StopRequest):
    """End the running turn at its next event and keep what it wrote.

    The UI calls this before it drops the connection, so the reply is saved
    before it re-reads the chat. An approval still waiting is denied, or a
    turn paused on one could not stop until it timed out. Returns once the
    turn has let go of the chat, or after a few seconds if it is stuck inside
    a call that can't be interrupted (a model still reading the prompt)."""
    cid = req.conversation_id
    with _sessions_lock:
        entry = _stops.get(cid)
    if entry is None:
        return {"stopped": False}
    stop, partial = entry
    stop.set()
    for pid in partial.waiting_permissions():
        permissions.resolve(pid, "deny")
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        with _sessions_lock:
            if _stops.get(cid, (None,))[0] is not stop:
                return {"stopped": True}
        time.sleep(0.05)
    print(f"[chat] stop asked for {cid}, but the turn is still inside a call")
    return {"stopped": False}


@app.post("/reset/{conversation_id}")
def reset(conversation_id: str):
    _drop_session(conversation_id)
    return {"ok": True}

@app.get("/memory")
def list_memory():
    return {"memories": long_term.all_memories(), "count": long_term.count(), "max_core": long_term.MAX_CORE}


@app.get("/memory/recent")
def recent_chats():
    """What a new chat is told about the last ones. Shown, never edited."""
    aid = assistants.active_id()
    return {"on": recent.enabled(aid), "chats": recent.load(aid)[:recent.KEEP]}


@app.get("/conversations/{cid}/notes")
def chat_notes_list(cid: str):
    return {"notes": chat_notes.notes(cid), "max": chat_notes.MAX_NOTES}


@app.post("/conversations/{cid}/notes")
def chat_notes_add(cid: str, body: NoteText):
    try:
        return {"note": chat_notes.add(cid, body.text)}
    except chat_notes.NoteError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.patch("/notes/{nid}")
def chat_notes_edit(nid: str, body: NoteText):
    try:
        return {"note": chat_notes.update(nid, body.text)}
    except chat_notes.NoteError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.delete("/notes/{nid}")
def chat_notes_delete(nid: str):
    chat_notes.delete(nid)
    return {"ok": True}


@app.post("/notes/{nid}/keep")
def chat_notes_keep(nid: str):
    """Copies a chat's note into long-term memory, where every chat can find it."""
    note = chat_notes.get(nid)
    if note is None:
        raise HTTPException(status_code=404, detail="That note is gone.")
    if not long_term.add(note["text"], source="chat"):
        raise HTTPException(status_code=409, detail="It's already in long-term memory, or the memory model "
                                                    "isn't running. Check Settings - Memory.")
    return {"ok": True}


@app.patch("/memory/{mid}")
def edit_memory(mid: str, body: MemoryEdit):
    try:
        return {"memory": long_term.update(mid, body.text, body.core), "max_core": long_term.MAX_CORE}
    except long_term.MemoryEditError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.delete("/memory/{mid}")
def delete_memory(mid: str):
    long_term.delete(mid)
    return {"ok": True}


@app.delete("/memory")
def clear_memory():
    long_term.clear()
    return {"ok": True}

class PersonIn(BaseModel):
    id: str | None = None
    name: str
    brief: str = ""
    email: str = ""


@app.get("/people")
def list_people():
    from tools import people
    try:
        return {"people": people.load(), "max": people.MAX_PEOPLE}
    except people.PeopleError as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/people")
def save_person(body: PersonIn):
    from tools import people
    try:
        return {"person": people.upsert(body.model_dump())}
    except people.PeopleError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.delete("/people/{pid}")
def delete_person(pid: str):
    from tools import people
    if not people.remove(pid):
        raise HTTPException(status_code=404, detail="No one with that id is saved.")
    return {"ok": True}


class SelectionIn(BaseModel):
    text: str


@app.post("/selection")
def keep_selection(body: SelectionIn):
    try:
        sid = selection.keep(body.text)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    return {"id": sid, "url": f"{selection.UI_URL}/?ask={sid}"}


@app.get("/selection/service")
def selection_service():
    return {"supported": selection.supported(), "installed": selection.installed()}


@app.put("/selection/service")
def set_selection_service(on: bool = Body(..., embed=True)):
    try:
        warning = selection.install() if on else selection.uninstall()
    except (selection.ServiceError, OSError) as e:
        raise HTTPException(status_code=400, detail=f"Couldn't change the Mac's Services menu: {e}") from e
    return {"supported": selection.supported(), "installed": selection.installed(), "warning": warning}


@app.get("/selection/{sid}")
def read_selection(sid: str):
    entry = selection.get(sid)
    if not entry:
        raise HTTPException(status_code=404, detail="That selected text is gone. Select it and ask again.")
    return entry


class RoutineIn(BaseModel):
    id: str | None = None
    name: str
    message: str = ""
    newspaper: bool = False
    time: str
    days: list[int]
    aid: str
    enabled: bool = True
    remind: bool = False
    date: str = ""


def _routine_turn(routine: dict) -> None:
    """One run, in a new chat of the routine's own assistant. Always on a model
    on this computer: nobody is there to see a conversation leave, or its cost."""
    aid, cid = routine["aid"], uuid.uuid4().hex
    if aid not in assistants.list_ids():
        raise routines.RoutineError("its assistant doesn't exist any more")
    profile = assistants.get_profile(aid)
    model = profile["model"]
    if load_tier_config(model).get("kind") == "byok":
        model = TIER_ORDER[0]
    storage.ensure_conversation(cid, routine["name"], aid)
    if routine.get("remind"):
        storage.add_message(cid, "assistant", f"Reminder: {routine['name']}", {"route": "reminders"}, aid=aid)
        return
    claim = _claim(cid)
    try:
        memory = ShortTermMemory()
        memory.session["chat"] = cid
        if routine["message"]:
            _save_user_message(cid, routine["message"], [], aid)
            try:
                _save_reply(cid, handle_turn(routine["message"], memory, model, aid=aid), aid)
            except Exception as e:
                _turn_error(cid, e, model, aid)
        if routine["newspaper"]:
            from newspaper import paper
            _, said = paper.start(cid, profile)
            storage.add_message(cid, "assistant", said, {"route": "newspaper"}, aid=aid)
    finally:
        _release(cid, claim)


@app.get("/routines")
def list_routines():
    try:
        return {"routines": routines.public(), "max": routines.MAX_ROUTINES}
    except routines.RoutineError as e:
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.post("/routines")
def save_routine(body: RoutineIn):
    try:
        return {"routine": routines.upsert(body.model_dump())}
    except routines.RoutineError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@app.post("/routines/{rid}/run")
def run_routine(rid: str):
    found = next((r for r in routines.public() if r["id"] == rid), None)
    if not found:
        raise HTTPException(status_code=404, detail="That routine doesn't exist any more.")
    if found["running"]:
        raise HTTPException(status_code=409, detail="That routine is already running.")
    threading.Thread(target=routines.run, args=(found, _routine_turn), daemon=True).start()
    return {"started": True}


@app.delete("/routines/{rid}")
def delete_routine(rid: str):
    try:
        removed = routines.remove(rid)
    except routines.RoutineError as e:
        raise HTTPException(status_code=500, detail=str(e)) from e
    if not removed:
        raise HTTPException(status_code=404, detail="That routine doesn't exist any more.")
    return {"ok": True}


@app.get("/greetings")
def get_greetings():
    from greetings import greetings
    return {"greetings": greetings()}


class _Interface(StaticFiles):
    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Content-Security-Policy"] = UI_POLICY
        # An update replaces the page; only its hashed files may be kept.
        response.headers["Cache-Control"] = "max-age=31536000, immutable" if path.startswith("assets") else "no-cache"
        return response


if UI_DIR:
    app.mount("/", _Interface(directory=UI_DIR, html=True))
