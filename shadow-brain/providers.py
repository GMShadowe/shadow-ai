"""Where the generation call actually goes.

Shadow talks to Ollama. BYOK models talk to an OpenAI-compatible endpoint
instead. Everything above this file - the router, adapters, memory, the
tool loop, permissions, the context compressor - is identical either way:
only the call differs, and both backends yield the same little chunk shape
that model.py already reads (`chunk.message.content`, `chunk.message.tool_calls`).

The awkward part is message history. Ollama and OpenAI disagree on three
things, so the conversion happens here and nowhere else:

- images: Ollama takes `images: [base64]`; OpenAI takes content parts with
  a data: URL.
- tool calls: OpenAI needs an id on each call and the same id back on the
  result. Shadow's internal history labels a result with `tool_name`, so
  ids are assigned when converting, and results are matched to calls in
  order - which is safe, because model.py appends results in exactly the
  order the calls came in.
- the system prompt is a plain message in both, so that part is free.
"""

import json
import threading
import time
from dataclasses import dataclass, field

import httpx

import safety

TIMEOUT = httpx.Timeout(connect=10.0, read=300.0, write=30.0, pool=10.0)


class ProviderError(Exception):
    """Already worded for the user: what happened, and what to do."""


# ---- the shape model.py reads ------------------------------------------------

@dataclass
class Call:
    @dataclass
    class Function:
        name: str = ""
        arguments: dict = field(default_factory=dict)

    function: "Call.Function" = field(default_factory=lambda: Call.Function())
    id: str = ""


@dataclass
class Msg:
    content: str = ""
    tool_calls: list = field(default_factory=list)


@dataclass
class Chunk:
    message: Msg
    # Only the last chunk of a BYOK stream carries this: {"prompt", "completion"}.
    # model.py reads it with getattr, so an Ollama chunk needs nothing extra.
    usage: dict | None = None


# ---- Ollama -----------------------------------------------------------------

NUM_CTX = 16384
# Qwen 3.5 ships with 1.5, which pushes it off words it has to repeat: a
# variable name, a file path, the figure a tool just returned.
QWEN_PRESENCE_PENALTY = 1.2
KEEP_ALIVE = "30m"
# Long enough for a slow machine to read a full 16K prompt, or for a model
# to write a whole file into one tool call, both of which send nothing.
OLLAMA_TIMEOUT = httpx.Timeout(connect=10.0, read=600.0, write=60.0, pool=10.0)

_ollama_client = None


def ollama_client():
    global _ollama_client
    if _ollama_client is None:
        import ollama
        _ollama_client = ollama.Client(timeout=OLLAMA_TIMEOUT, event_hooks=safety.client_hooks())
    return _ollama_client


def ollama_options(temperature: float | None = None) -> dict:
    # Every call to a chat model must send the same num_ctx: Ollama reloads
    # the whole model when it changes, and a greeting or a memory save sent
    # without it cost two reloads.
    options = {"num_ctx": NUM_CTX}
    if temperature is not None:
        options["temperature"] = temperature
    return options


def keep_alive() -> str:
    import cool
    return cool.keep_alive(KEEP_ALIVE)


def ollama_chat(model: str, messages: list[dict], schemas=None, temperature: float | None = None,
                stream: bool = False, fmt: dict | None = None, warming: bool = False, think: bool = False):
    """fmt is a JSON schema the reply must follow (Ollama's structured output).
    warming reads the messages and writes one token, so the next real request
    that starts the same way finds them already read."""
    if not warming:
        _wait_for_preload(model)
    options = ollama_options(temperature)
    if model.startswith("qwen3.5"):
        options["presence_penalty"] = QWEN_PRESENCE_PENALTY
    if warming:
        options["num_predict"] = 1
    kwargs = {"model": model, "messages": messages, "think": think, "stream": stream,
              "options": options, "keep_alive": keep_alive()}
    if schemas:
        kwargs["tools"] = schemas
    if fmt:
        kwargs["format"] = fmt
    make_room(model)
    if stream:
        return _watched_stream(ollama_client().chat(**kwargs))
    with safety.watched():
        return ollama_client().chat(**kwargs)


def _watched_stream(chunks):
    with safety.watched():
        yield from chunks


ROOM_FOR_TWO_GB = 24
ROOM_BESIDE_STRONGEST_GB = 48
UNLOAD_WAIT_SECONDS = 60
_ram_gb: int | None = None


def room_for_two(model: str = "") -> bool:
    """The strongest tier takes most of a 32 GB computer by itself."""
    global _ram_gb
    if _ram_gb is None:
        import psutil
        from hardware import memory_on_the_box
        _ram_gb = memory_on_the_box(psutil.virtual_memory().total / 1e9)
    from config import TIER_ORDER, load_tier_config
    strongest = load_tier_config(TIER_ORDER[-1])["base_model"]
    alone = model == strongest or strongest in loaded_chat_models()
    return _ram_gb >= (ROOM_BESIDE_STRONGEST_GB if alone else ROOM_FOR_TWO_GB)


def loaded_chat_models() -> list[str]:
    from memory.long_term import EMBED_MODEL
    embedder = {EMBED_MODEL, f"{EMBED_MODEL}:latest"}
    return [m.model for m in ollama_client().ps().models if m.model not in embedder]


def in_use_or(model: str | None) -> str | None:
    """For work nobody is waiting on (greetings, the newspaper): the model
    already in memory, so it never loads a second one beside the chat's."""
    try:
        loaded = loaded_chat_models()
    except Exception as e:
        print(f"[model] couldn't ask Ollama what is loaded, using {model}: {e}")
        return model
    return loaded[0] if loaded else model


def _others(model: str) -> list[str]:
    return [m for m in loaded_chat_models() if m not in (model, f"{model}:latest")]


# What this run of Shadow loaded, which quitting gives back.
_used: set[str] = set()
_closing = False


def let_go() -> None:
    """For quitting: Ollama is a program of its own and would hold the model's gigabytes for up to half an hour more."""
    global _closing
    _closing = True
    safety.cut()
    if not _used or not safety.ollama_is_here():
        return
    import ollama
    from memory.long_term import EMBED_MODEL
    try:
        client = ollama.Client(timeout=2)
        for loaded in client.ps().models:
            if any(safety._same(loaded.model, used) for used in (*_used, EMBED_MODEL)):
                client.generate(model=loaded.model, keep_alive=0)
                print(f"[model] unloaded {loaded.model}")
    except Exception as e:
        print(f"[model] couldn't unload the model, Ollama will by itself later: {type(e).__name__}: {e}")


def make_room(model: str) -> None:
    """Below 24 GB only one chat model is held at a time. Ollama sizes memory
    by Metal's budget, not the machine's, so it loaded the 9B and the 4B
    together on a 16 GB Mac (a Plus chat's summary beside the Default
    assistant's greetings) and swapped it into a five-minute freeze.

    Raises safety.Unsafe for a model this computer can't hold."""
    if _closing:
        raise safety.Unsafe("Shadow is closing, so it didn't start the model.")
    _used.add(model)
    safety.check_fits(ollama_client(), model)
    _drop_saved_chats()
    _unload_others(model)
    safety.check_room(ollama_client(), model)


def _unload(names: list[str]) -> list[str]:
    """Returns the ones still loaded after the wait."""
    for name in names:
        ollama_client().generate(model=name, keep_alive=0)
    deadline = time.monotonic() + UNLOAD_WAIT_SECONDS
    left = names
    while left and time.monotonic() < deadline:
        time.sleep(0.25)
        left = [m for m in loaded_chat_models() if m in names]
    return left


def _drop_saved_chats() -> None:
    if not safety.saved_chats_too_big():
        return
    try:
        names = loaded_chat_models()
        print(f"[model] unloading {', '.join(names)}: the chats Ollama saved beside it take too much memory")
        _unload(names)
    except Exception as e:
        print(f"[model] couldn't clear the chats Ollama saved: {type(e).__name__}: {e}")


def _unload_others(model: str) -> None:
    try:
        if room_for_two(model):
            return
        others = _others(model)
        if others:
            print(f"[model] unloading {', '.join(others)} before {model}: this computer can't hold both")
        left = _unload(others)
        if left:
            print(f"[model] {', '.join(left)} still loaded after {UNLOAD_WAIT_SECONDS}s, loading {model} anyway")
    except Exception as e:
        print(f"[model] couldn't check what Ollama has loaded, loading {model} anyway: {type(e).__name__}: {e}")


_preloading: dict[str, threading.Event] = {}
_preload_lock = threading.Lock()
PRELOAD_WAIT_SECONDS = 60


def _wait_for_preload(model: str) -> None:
    """Sent alongside a warm-up that is still reading the chat, a message
    would read it all a second time instead of finding it read."""
    with _preload_lock:
        done = _preloading.get(model)
    if done and not done.wait(PRELOAD_WAIT_SECONDS):
        print(f"[model] the warm-up of {model} is still running after {PRELOAD_WAIT_SECONDS}s, sending anyway")


def is_loaded(model: str) -> bool:
    names = {m.model for m in ollama_client().ps().models}
    return model in names or f"{model}:latest" in names


def preload(model: str, start: tuple[list[dict], list[dict] | None] | None = None) -> str:
    """Loads a chat model with the options a real message will send, so the
    message doesn't wait for it. With the start of a chat (its messages and
    tool schemas) it reads that too: an unloaded model has forgotten the chat,
    and re-reading it is most of the wait. Returns at once; runs on a thread."""
    try:
        if is_loaded(model):
            return "loaded"
    except Exception as e:
        print(f"[model] couldn't ask Ollama what is loaded: {e}")
        return "unknown"
    with _preload_lock:
        if model in _preloading:
            return "loading"
        _preloading[model] = threading.Event()
    threading.Thread(target=_load, args=(model, start), daemon=True).start()
    return "loading"


def _load(model: str, start: tuple[list[dict], list[dict] | None] | None) -> None:
    messages, schemas = start or ([], None)
    try:
        ollama_chat(model, messages, schemas, warming=True)
        print(f"[model] {model} loaded ahead of the message" + (f", with {len(messages)} messages read" if messages else ""))
    except Exception as e:
        print(f"[model] couldn't load {model} ahead of the message: {e}")
    finally:
        with _preload_lock:
            _preloading.pop(model).set()


def ollama_stream(model: str, messages: list[dict], schemas, temperature, think: bool = False):
    return ollama_chat(model, messages, schemas, temperature, stream=True, think=think)


_thinkers: dict[str, bool] = {}


def can_think(model: str) -> bool:
    """Ollama refuses the whole request when a model that can't think is asked to."""
    if model not in _thinkers:
        try:
            _thinkers[model] = "thinking" in (ollama_client().show(model).capabilities or [])
        except Exception as e:
            print(f"[model] couldn't ask Ollama whether {model} can think, so it won't: {type(e).__name__}: {e}")
            return False
    return _thinkers[model]


# ---- OpenAI-compatible ------------------------------------------------------

def _openai_messages(messages: list[dict]) -> list[dict]:
    """Shadow's history, in the shape an OpenAI-compatible API expects."""
    out: list[dict] = []
    pending: list[str] = []  # tool_call ids waiting for their result

    for m in messages:
        role = m.get("role")

        if role == "tool":
            # Results come back in call order, so the oldest unanswered id
            # belongs to this one.
            call_id = pending.pop(0) if pending else f"call_{len(out)}"
            out.append({"role": "tool", "tool_call_id": call_id,
                        "content": str(m.get("content", ""))})
            continue

        if role == "assistant" and m.get("tool_calls"):
            calls = []
            for i, call in enumerate(m["tool_calls"]):
                fn = getattr(call, "function", None) or call.get("function", {})
                name = getattr(fn, "name", None) or fn.get("name", "")
                args = getattr(fn, "arguments", None)
                if args is None:
                    args = fn.get("arguments", {})
                call_id = getattr(call, "id", "") or f"call_{len(out)}_{i}"
                pending.append(call_id)
                calls.append({
                    "id": call_id,
                    "type": "function",
                    "function": {"name": name,
                                 "arguments": args if isinstance(args, str) else json.dumps(args or {})},
                })
            out.append({"role": "assistant", "content": m.get("content") or None,
                        "tool_calls": calls})
            continue

        images = m.get("images") or []
        if images:
            parts = [{"type": "text", "text": m.get("content", "")}]
            for b64 in images:
                parts.append({"type": "image_url",
                              "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})
            out.append({"role": role, "content": parts})
            continue

        out.append({"role": role, "content": m.get("content", "")})

    return out


def _explain(status: int, body: str, cfg: dict) -> str:
    """Provider errors, said plainly, with the next step."""
    host = cfg.get("host") or cfg.get("base_url", "")
    model = cfg.get("base_model") or ""
    detail = ""
    try:
        parsed = json.loads(body)
        detail = (parsed.get("error") or {}).get("message") or parsed.get("message") or ""
    except (ValueError, AttributeError):
        detail = body[:300]

    if status in (401, 403):
        return (f"{host} rejected the API key ({status}). Check the key in Settings - Models & brain, "
                f"and that it has access to {model}." + (f" It said: {detail}" if detail else ""))
    if status == 404:
        return (f"{host} has no model called '{model}' at that URL ({status}). Check the model "
                f"name and that the base URL ends where the provider's API starts, like /v1."
                + (f" It said: {detail}" if detail else ""))
    if status == 429:
        return f"{host} is rate limiting or out of quota ({status}). {detail or 'Try again shortly.'}"
    if status >= 500:
        return f"{host} had a server error ({status}). {detail or 'Not something this computer can fix; try again later.'}"
    if "tool" in detail.lower() or "function" in detail.lower():
        return (f"{host} refused the request because of the tools Shadow sent: {detail} "
                "If this model can't call tools, turn tool calling off for it in Settings - Models & brain.")
    return f"{host} refused the request ({status}). {detail or 'No reason given.'}"


class _NoStreamOptions(Exception):
    """This server doesn't accept stream_options. Ask again without it."""


def _stream_attempt(client, url, payload, headers, cfg, sink):
    """One request. Yields Chunks; puts any reported usage into `sink`.

    Raises _NoStreamOptions before yielding anything if the server rejected
    the request over that option, which makes retrying safe - nothing has
    reached the caller yet.
    """
    # Tool calls arrive in fragments, keyed by index, and have to be
    # reassembled before they mean anything.
    building: dict[int, dict] = {}

    with client.stream("POST", url, json=payload, headers=headers) as response:
        if response.status_code >= 400:
            body = response.read().decode("utf-8", "replace")
            if "stream_options" in payload and "stream_options" in body:
                raise _NoStreamOptions()
            raise ProviderError(_explain(response.status_code, body, cfg))

        for line in response.iter_lines():
            if not line or not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            try:
                event = json.loads(data)
            except ValueError:
                continue

            # The usage block arrives in a final chunk of its own, which has
            # no choices in it at all - so it is read before that check.
            reported = event.get("usage")
            if isinstance(reported, dict):
                sink["usage"] = {
                    "prompt": int(reported.get("prompt_tokens") or 0),
                    "completion": int(reported.get("completion_tokens") or 0),
                }

            choices = event.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}

            text = delta.get("content")
            if text:
                yield Chunk(Msg(content=text))

            for fragment in delta.get("tool_calls") or []:
                index = fragment.get("index", 0)
                slot = building.setdefault(index, {"id": "", "name": "", "arguments": ""})
                if fragment.get("id"):
                    slot["id"] = fragment["id"]
                fn = fragment.get("function") or {}
                if fn.get("name"):
                    slot["name"] += fn["name"]
                if fn.get("arguments"):
                    slot["arguments"] += fn["arguments"]

    if building:
        calls = []
        for slot in building.values():
            # Raw string, not {}: {} would run the tool with no arguments.
            args = slot["arguments"]
            try:
                parsed = json.loads(args) if args.strip() else {}
                if isinstance(parsed, dict):
                    args = parsed
            except ValueError:
                pass
            calls.append(Call(function=Call.Function(name=slot["name"], arguments=args), id=slot["id"]))
        yield Chunk(Msg(tool_calls=calls))


def _require_safe_url(cfg: dict) -> None:
    import custom
    try:
        custom.check_base_url(cfg.get("base_url", ""))
    except custom.CustomError as e:
        raise ProviderError(f"Not sent: {e} Change it in Settings - Models & brain.") from e


def openai_stream(cfg: dict, messages: list[dict], schemas, temperature):
    """Streams an OpenAI-compatible chat completion, yielding Chunks.

    The key goes in one place - this Authorization header - and is never
    logged, returned or written anywhere else.

    The last Chunk carries `usage` when the provider reported it, so the turn
    can be counted and capped. A provider that reports nothing yields a final
    Chunk with usage None, which is recorded as an unreported call rather than
    as zero tokens - a count that is quietly too low is worse than one that
    admits what it is missing.
    """
    from tools.state import offline
    if offline():
        raise ProviderError(
            "Offline mode is on, so Shadow can't send this conversation to "
            f"{cfg.get('host') or cfg.get('base_url', 'that endpoint')}. "
            "Turn offline mode off in Settings - Privacy, or pick a local model."
        )

    _require_safe_url(cfg)
    url = f"{cfg['base_url'].rstrip('/')}/chat/completions"
    payload = {
        "model": cfg["base_model"],
        "messages": _openai_messages(messages),
        "stream": True,
        # Ask the provider to report what this call cost. Without it a streamed
        # response carries no token counts at all, and there would be nothing
        # to count or cap with.
        "stream_options": {"include_usage": True},
    }
    if temperature is not None:
        payload["temperature"] = temperature
    if schemas and cfg.get("tools", True):
        payload["tools"] = schemas

    headers = {"Authorization": f"Bearer {cfg['key']}", "Content-Type": "application/json"}
    sink: dict = {"usage": None}

    try:
        with httpx.Client(timeout=TIMEOUT) as client:
            try:
                yield from _stream_attempt(client, url, payload, headers, cfg, sink)
            except _NoStreamOptions:
                # Not every OpenAI-compatible server takes that option. Lose
                # the counting rather than the answer, and say so once.
                print(f"[providers] {cfg.get('host', '')} rejected stream_options; "
                      "retrying without it. This endpoint won't report token counts.")
                without = {k: v for k, v in payload.items() if k != "stream_options"}
                yield from _stream_attempt(client, url, without, headers, cfg, sink)
    except httpx.HTTPError as e:
        host = cfg.get("host") or cfg.get("base_url", "")
        raise ProviderError(
            f"Couldn't reach {host}: {e}. Check the base URL, and that this computer is online "
            "and offline mode is off."
        ) from e

    # Always last, so model.py can record the call whether or not it was told
    # what it cost.
    yield Chunk(Msg(), usage=sink["usage"] or {"prompt": 0, "completion": 0, "reported": False})


def probe(cfg: dict) -> dict:
    """One tiny request, to say whether the endpoint works before the user
    relies on it mid-conversation. Reports what came back, never the key."""
    try:
        _require_safe_url(cfg)
    except ProviderError as e:
        return {"ok": False, "detail": str(e)}
    url = f"{cfg['base_url'].rstrip('/')}/chat/completions"
    payload = {"model": cfg["base_model"], "max_tokens": 1,
               "messages": [{"role": "user", "content": "ping"}]}
    headers = {"Authorization": f"Bearer {cfg['key']}", "Content-Type": "application/json"}
    try:
        with httpx.Client(timeout=httpx.Timeout(20.0)) as client:
            r = client.post(url, json=payload, headers=headers)
    except httpx.HTTPError as e:
        host = cfg.get("host") or cfg.get("base_url", "")
        return {"ok": False, "detail": f"Couldn't reach {host}: {e}."}
    if r.status_code >= 400:
        return {"ok": False, "detail": _explain(r.status_code, r.text, cfg)}

    # Does it take tools? Asking is cheaper than finding out mid-turn.
    tools_payload = dict(payload)
    tools_payload["tools"] = [{
        "type": "function",
        "function": {"name": "ping", "description": "A test.",
                     "parameters": {"type": "object", "properties": {}, "required": []}},
    }]
    tools_ok = True
    tools_detail = ""
    try:
        with httpx.Client(timeout=httpx.Timeout(20.0)) as client:
            t = client.post(url, json=tools_payload, headers=headers)
        if t.status_code >= 400:
            tools_ok = False
            tools_detail = _explain(t.status_code, t.text, cfg)
    except httpx.HTTPError as e:
        tools_ok = False
        tools_detail = str(e)

    return {"ok": True, "tools": tools_ok, "tools_detail": tools_detail,
            "detail": f"{cfg.get('host') or cfg['base_url']} answered as {cfg['base_model']}."
                      + ("" if tools_ok else " It rejected a request with tools, so tool calling is off.")}
