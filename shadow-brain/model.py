"""Talks to Ollama with streaming. Yields events as they happen:
tokens of text, tool starts and results, and permission requests."""

import json
import re
import time

import context
import form_check
import cool
import permissions
import providers
import usage
from config import load_tier_config
import assistants
from tools.read_only import is_read_only
from tools import command_rules, tables
from tools.plan import reminder, unfinished
from tools.shell import deletes, session_cwd
import quote_check
import small_change
from self_check import SEEN, SelfCheck, syntax_note
from tools.registry import SESSION_KEY, get_schemas, call_tool, preview
from tools.state import UNTRUSTED_TOOLS

MODEL_NAME = load_tier_config()["base_model"]  # default, used by the terminal chat
NUM_CTX = providers.NUM_CTX

# Steps that only update the plan are given back, this many times a turn: the
# checklist shouldn't cost the work it tracks. Capped so a model calling plan
# over and over still ends.
FREE_PLAN_STEPS = 4

# This many steps in a row that repeat an earlier call and get the same answer
# mean the model is going in circles.
STUCK_STEPS = 3
# Asking again is how a running task is waited for.
MAY_REPEAT = {"task_output"}

OUT_OF_STEPS = (
    "You have to stop using tools now. Without calling any, "
    "briefly and honestly tell the user what you did, what worked, what didn't, "
    "and what they could ask you to do next."
)
EMPTY_NUDGE = (
    "Your last reply was empty. Continue the task: use a tool if you still need to, "
    "otherwise give the user your answer now."
)
# A reply that says it did something, in a turn where no tool ran. Small
# models write "I've created the file" without calling write_file; the
# nudge makes them either do it or say they didn't (CLAUDE.md, Honesty).
# "I made you feel worse" and "I made a mistake" are not work done.
_DID = (r"created|wrote|written|saved|made(?! (?:you|me|it (?:sound|seem|feel|worse)|that sound|things|(?:a|an|the|that|this) (?:\w+ )?(?:mistake|error|assumption|mess)))|deleted|removed|moved|renamed|ran|executed|opened|"
        r"installed|updated|edited|fixed|killed|stopped|searched|checked|looked up|fetched|downloaded|"
        r"sent|emailed|ordered|booked|placed|submitted|posted|started|launched|tested")
CLAIMED_ACTION = re.compile(
    rf"\bI(?:['’]ve| have)? (?:just |already |now )?(?:{_DID})\b"
    r"|\bI(?:['’]ve| have) (?:just |already |now )?run\b"
    r"|\bI(?:['’]ve| have)? (?:just |already )?found(?! it\b| that\b| this\b)"
    r"|\b(?:has|have) been (?:created|saved|written|deleted|removed|moved|renamed|updated|opened|"
    r"sent|placed|booked|ordered|submitted|emailed)\b"
    r"|\bis now open\b|\bis on (?:its|the) way\b",
    re.I,
)
# "Done. Ran the script..." claims the same thing with the "I" left off.
# Case-sensitive, and only before an object, so "Created by Guido..." isn't one.
CLAIMED_BARE = re.compile(
    r"(?:^|[.!?]\s+|\n\s*)(?:Done[.!,:]?\s+)?"
    r"(?:Ran|Executed|Sent|Saved|Created|Deleted|Opened|Installed|Searched|Ordered|Booked|Emailed|"
    r"Submitted|Started|Launched|Fetched|Downloaded)\s+(?:the|a|an|your|it|them|that|this|\d)\b"
)


def _tool_ran_after(messages: list[dict], question: dict | None) -> bool:
    seen = False
    for m in messages:
        if m is question:
            seen = True
        elif seen and m.get("role") == "tool":
            return True
    return False


# "I'll search for: 1. ... 2. ... Once I have that..." then stopping, or
# "Got it, I'll check the current weather" and nothing more: a promise, made
# where a tool could have kept it. Only counted on a turn that has tools.
PROMISED = re.compile(
    r"\b(?:I['’]ll|I will|I['’]m going to|I am going to|let me|I['’]m about to)\s+"
    r"(?:now\s+|just\s+|quickly\s+|go\s+(?:and\s+)?)?"
    r"(?:search|check|look|find|fetch|read|run|pull|grab|gather|open|create|write|make|delete|install|start)\b",
    re.I,
)
PROMISE_NUDGE = (
    "Your reply says you're about to do something, but it stopped without calling a tool. Don't "
    "announce it or ask to go ahead: call the tool now. If you truly need something from the user "
    "first, ask only that."
)
# about_me is always loaded, so it doesn't make a turn one that has tools.
NOT_ACTION_TOOLS = {"about_me"}


def promises_action(text: str) -> bool:
    return bool(PROMISED.search(text or ""))


def claims_action(text: str) -> bool:
    text = text or ""
    return bool(CLAIMED_ACTION.search(text) or CLAIMED_BARE.search(text))


PLAN_NUDGE = (
    "Your plan still has steps left: {left}. Carry on with them now. If you can't, tell the user "
    "plainly which steps are left and why you stopped."
)
HONESTY_NUDGE = (
    "No tool ran in this reply, but your answer says you did something. If you meant something "
    "from an earlier reply, say that plainly. Otherwise do it now with a tool, or tell the user "
    "honestly that you haven't done it."
)


EMPTY_FALLBACK = (
    "Sorry, I couldn't come up with an answer for that. "
    "Try rephrasing it, or use higher effort."
)
DENIED = (
    "The user denied permission to use {name}. Don't try it again. "
    "Tell the user what you were going to do, and ask how they'd like to continue."
)
UNATTENDED = (
    "{name} needs the user's approval, and this request had no way to ask for it, so it was "
    "skipped. Tell the user what you were going to do, and that approving it needs the Shadow app."
)
TIMED_OUT = (
    "The user didn't answer the permission request for {name}, so it was skipped. "
    "Tell the user what you were going to do."
)


def _command(name: str, args: dict, allowed: set[str]) -> str | None:
    """The command a run_command call would run in the foreground, on a turn
    where no web page or email can have asked for it."""
    if name != "run_command" or allowed & set(UNTRUSTED_TOOLS):
        return None
    background = args.get("background")
    if background is True or str(background).strip().lower() in {"true", "yes", "1"}:
        return None
    return str(args.get("command", ""))


def user_allowed(name: str, args: dict, allowed: set[str], rules: list[str] | None) -> bool:
    command = _command(name, args, allowed)
    return command is not None and command_rules.allowed(command, rules)


def offered_rule(name: str, args: dict, allowed: set[str]) -> str | None:
    command = _command(name, args, allowed)
    return command_rules.rule_for(command) if command is not None else None


def looks_only(name: str, args: dict, allowed: set[str], cwd: str | None = None) -> bool:
    """A read-only command runs without asking, except on a turn where web
    content can arrive: a page could ask for a file to be read and sent on."""
    if name != "run_command" or allowed & set(UNTRUSTED_TOOLS):
        return False
    background = args.get("background")
    if background is True or str(background).strip().lower() in {"true", "yes", "1"}:
        return False
    return is_read_only(args.get("command", ""), cwd)


def _chat_stream(model, messages, schemas, temperature, provider=None, think=False):
    """One call, two possible destinations.

    Ollama defaults to a 4K context on most machines, which images and
    search results can overflow silently; 16K costs little on Qwen 3.5. A
    BYOK endpoint manages its own context, so num_ctx doesn't apply there.
    """
    if provider and provider.get("kind") == "byok":
        return providers.openai_stream(provider, messages, schemas, temperature)
    return providers.ollama_stream(model, messages, schemas, temperature, think)


def parse_arguments(raw) -> tuple[dict, str | None]:
    if raw is None or raw == "":
        return {}, None
    if isinstance(raw, dict):
        return dict(raw), None
    if isinstance(raw, str):
        try:
            parsed = json.loads(raw)
        except ValueError as e:
            return {}, (f"Error: the arguments for this tool call weren't valid JSON ({e}), so nothing ran. "
                        f"They were: {raw[:300]}. Call the tool again with a JSON object of arguments.")
        if isinstance(parsed, dict):
            return parsed, None
        raw = parsed
    return {}, (f"Error: the arguments for this tool call must be a JSON object, but got "
                f"{type(raw).__name__}, so nothing ran. Call the tool again with a JSON object of arguments.")


def step_stats(chunk) -> dict:
    """What Ollama reports on a step's last chunk. The prompt count is the
    whole prompt even when most of it came from the cache, so the time spent
    reading it is what shows whether the cache was used."""
    ms = lambda name: round((getattr(chunk, name, None) or 0) / 1e6)
    return {"type": "stats", "load_ms": ms("load_duration"),
            "prompt_tokens": getattr(chunk, "prompt_eval_count", None) or 0,
            "prompt_ms": ms("prompt_eval_duration"),
            "output_tokens": getattr(chunk, "eval_count", None) or 0,
            "output_ms": ms("eval_duration")}


def _is_byok(provider: dict | None) -> bool:
    return bool(provider) and provider.get("kind") == "byok"


def _record(provider: dict, reported: dict | None) -> int:
    """Bank one BYOK call's tokens and return how many it added.

    A provider that sent no usage block is recorded as an unreported call, so
    the running total says it is a floor instead of pretending the call was
    free.
    """
    if not reported:
        usage.record(provider["tier"], 0, 0, reported=False)
        return 0
    if reported.get("reported") is False:
        usage.record(provider["tier"], 0, 0, reported=False)
        return 0
    prompt = int(reported.get("prompt") or 0)
    completion = int(reported.get("completion") or 0)
    if not prompt and not completion:
        usage.record(provider["tier"], 0, 0, reported=False)
        return 0
    usage.record(provider["tier"], prompt, completion)
    return prompt + completion


def stream_model(messages: list[dict], tool_names: list[str] | None = None,
                 max_steps: int = 6, temperature: float | None = None,
                 model_name: str | None = None, ask_tools: list[str] | None = None,
                 provider: dict | None = None, aid: str | None = None,
                 question: dict | None = None, session: dict | None = None, planning: bool = False,
                 think_tokens: int = 0, asked: str = ""):
    """planning: a plan-mode turn, which ends with a plan and a question on
    purpose, so neither "carry on with your plan" nor "you said you'd do it"
    applies. think_tokens: how long the model may think before each step, 0 for
    not at all. asked: the user's own words, when they set a form for the answer
    that can be counted."""
    model = model_name or MODEL_NAME
    allowed = set(tool_names or [])
    ask = set(ask_tools or [])
    schemas = get_schemas(tool_names) if tool_names else None
    nudged = False
    honesty_checked = False
    planned = False
    plan_checked = False
    checks = SelfCheck(pages="try_page" in allowed)
    rewrites = small_change.SmallChanges()
    # Set by the orchestrator: what this turn was told about the user, beside the conversation itself.
    known = (session or {}).get("known")
    said = "\n".join(str(m.get("content") or "") for m in messages if m.get("role") != "system") if known is not None else ""
    quote_tries = quote_check.TRIES if known is not None and not planning else 0
    form_tries = form_check.TRIES if asked and not planning else 0
    try:
        rules = list(assistants.get_profile(aid).get("allowed_commands") or []) if aid is not None else []
    except Exception as e:
        print(f"[permissions] couldn't read the allowed commands, every command asks: {e}")
        rules = []
    # The user's question for this turn. Pinned so the compressor can never
    # drop it, however many tool results pile up behind it.
    question = question if question is not None else (messages[-1] if messages else None)
    # A search the orchestrator ran before the model counts: "I searched" is true then.
    ran_tool = _tool_ran_after(messages, question)

    # A BYOK turn is billed to the user, one call per step. Counted as it goes
    # so a cap can stop it part-way instead of reporting the damage after.
    byok = _is_byok(provider)
    spent = 0
    if byok:
        usage.check(provider, 0)

    steps_left = max_steps
    free_plans = FREE_PLAN_STEPS
    tried: set[tuple] = set()
    repeats = 0
    while steps_left > 0:
        steps_left -= 1
        content = ""
        thought = ""
        tool_calls = []
        # Tool results pile up as the turn goes on, so this runs every step,
        # not just once on the way in.
        messages, _ = context.fit(messages, NUM_CTX, schemas, context.RESERVE_TOKENS + think_tokens, where="step", pin=question)
        for chunk in _chat_stream(model, messages, schemas, temperature, provider, think=bool(think_tokens)):
            msg = chunk.message
            if getattr(msg, "thinking", None):
                thought += msg.thinking
                # Sent for every piece, because a turn can only be stopped at an event.
                yield {"type": "status", "text": "Thinking it through"}
                if len(thought) > think_tokens * context.CHARS_PER_TOKEN:
                    break
            if msg.content:
                content += msg.content
                yield {"type": "token", "text": msg.content}
            if msg.tool_calls:
                tool_calls.extend(msg.tool_calls)
            reported = getattr(chunk, "usage", None)
            if byok and reported is not None:
                spent += _record(provider, reported)
                yield {"type": "usage", "turn": spent,
                       "today": usage.today_total(provider["tier"]),
                       "endpoint": provider["tier"],
                       "host": provider.get("host", "")}
            if getattr(chunk, "done", False):
                yield step_stats(chunk)

        if thought and not content and not tool_calls and len(thought) > think_tokens * context.CHARS_PER_TOKEN:
            print(f"[model] still thinking after {think_tokens} tokens, answering without it")
            think_tokens = 0
            steps_left += 1
            continue

        if not tool_calls:
            if content.strip() and not ran_tool and not honesty_checked and claims_action(content):
                honesty_checked = True
                print(f"[model] reply claims an action but no tool ran, asking again: {content[:120]!r}")
                yield {"type": "tool_start", "name": "honesty_check", "args": {}}
                yield {"type": "tool_end", "name": "honesty_check",
                       "result": "The reply said it did something, but no tool ran. Asked the model again."}
                messages.append({"role": "assistant", "content": content})
                messages.append({"role": "user", "content": HONESTY_NUDGE})
                continue
            left = unfinished(session) if planned and not plan_checked and not planning else []
            if content.strip() and left:
                plan_checked = True
                print(f"[model] reply ended with {len(left)} plan steps left, asking to carry on")
                messages.append({"role": "assistant", "content": content})
                messages.append({"role": "user", "content": PLAN_NUDGE.format(left="; ".join(left))})
                continue
            unsaved = rewrites.unsaved() if content.strip() and steps_left else []
            if unsaved:
                names = ", ".join(unsaved)
                print(f"[model] reply ends with a held rewrite never saved, asking for the change: {names}")
                yield {"type": "tool_start", "name": "self_check", "args": {}}
                yield {"type": "tool_end", "name": "self_check", "result": small_change.SEEN.format(files=names)}
                messages.append({"role": "assistant", "content": content})
                messages.append({"role": "user", "content": small_change.NUDGE.format(files=names)})
                continue
            due = checks.due() if content.strip() and steps_left and {"run_command", "try_page"} & allowed else None
            if due:
                print(f"[model] reply ends with code that is {due}, asking to check it")
                yield {"type": "tool_start", "name": "self_check", "args": {}}
                yield {"type": "tool_end", "name": "self_check", "result": SEEN[due]}
                messages.append({"role": "assistant", "content": content})
                messages.append({"role": "user", "content": checks.nudge(due)})
                continue
            wrong = form_check.problems(asked, content) if form_tries and steps_left else []
            if wrong:
                form_tries -= 1
                print(f"[model] reply breaks the form asked for, asking again: {'; '.join(wrong)}")
                yield {"type": "tool_start", "name": "self_check", "args": {}}
                yield {"type": "tool_end", "name": "self_check", "result": form_check.SEEN.format(problems="; ".join(wrong))}
                messages.append({"role": "assistant", "content": content})
                messages.append({"role": "user", "content": form_check.NUDGE.format(problems="; ".join(wrong))})
                continue
            if quote_tries and content.strip() and steps_left:
                results = "\n".join(str(m.get("content") or "") for m in messages if m.get("role") == "tool")
                invented = quote_check.made_up(content, f"{known}\n{said}\n{results}")
                if invented:
                    quote_tries -= 1
                    listed = ", ".join(invented[:5])
                    print(f"[model] reply puts words in the user's mouth, asking again: {listed}")
                    yield {"type": "tool_start", "name": "self_check", "args": {}}
                    yield {"type": "tool_end", "name": "self_check", "result": quote_check.SEEN.format(made_up=listed)}
                    messages.append({"role": "assistant", "content": content})
                    messages.append({"role": "user", "content": quote_check.NUDGE.format(made_up=listed)})
                    continue
            can_act = bool(allowed - NOT_ACTION_TOOLS)
            # A long answer that says "let me write that out" and does isn't a promise left hanging.
            if content.strip() and can_act and not planning and not honesty_checked and len(content) < 600 and promises_action(content):
                honesty_checked = True
                print(f"[model] reply promises an action and stops, asking again: {content[:120]!r}")
                yield {"type": "tool_start", "name": "honesty_check", "args": {}}
                yield {"type": "tool_end", "name": "honesty_check",
                       "result": "The reply said it was about to do something, then stopped. Asked the model to do it."}
                messages.append({"role": "assistant", "content": content})
                messages.append({"role": "user", "content": PROMISE_NUDGE})
                continue
            if content.strip():
                messages.append({"role": "assistant", "content": content})
                yield {"type": "final", "text": content, **({"stuck": True} if checks.stuck else {})}
                return
            if not nudged:
                nudged = True
                messages.append({"role": "user", "content": EMPTY_NUDGE})
                continue
            yield {"type": "token", "text": EMPTY_FALLBACK}
            yield {"type": "final", "text": EMPTY_FALLBACK}
            return

        messages.append({"role": "assistant", "content": content, "tool_calls": tool_calls,
                         **({"thinking": thought} if thought else {})})
        ran_tool = True
        for call in tool_calls:
            name = call.function.name
            args, bad_args = parse_arguments(call.function.arguments)

            if name not in allowed:
                # A dead end on purpose, with the way out spelled out: the old
                # wording left the small models guessing, and they went on to
                # try two more tools that weren't loaded either.
                result = (f"Error: the '{name}' tool is not loaded for this message, so nothing ran. "
                          "Don't try another tool instead. If they only asked for something you can write, like a "
                          "plan, a list or an explanation, write all of it in your reply now. If it can't be done "
                          "without the tool, tell the user plainly that you can't do this in this reply, and ask "
                          "them to say it as a direct instruction so the right tools load next time.")
                yield {"type": "tool_start", "name": name, "args": args}
                yield {"type": "tool_end", "name": name, "result": result}
                messages.append({"role": "tool", "tool_name": name, "content": result})
                continue

            if bad_args:
                print(f"[model] {name}: unusable arguments: {call.function.arguments!r:.200}")
                yield {"type": "tool_start", "name": name, "args": {}}
                yield {"type": "tool_end", "name": name, "result": bad_args}
                messages.append({"role": "tool", "tool_name": name, "content": bad_args})
                continue

            held = rewrites.hold(name, args) if "edit_file" in allowed else None
            if held:
                print(f"[model] {args['path']}: a rewrite touches several places, held back once")
                yield {"type": "tool_start", "name": name, "args": args}
                yield {"type": "tool_end", "name": name, "result": held}
                messages.append({"role": "tool", "tool_name": name, "content": held})
                continue

            risky = name == "run_command" and deletes(args.get("command"))
            if risky or (name in ask and not looks_only(name, args, allowed, session_cwd(session))
                         and not user_allowed(name, args, allowed, rules)):
                pid = permissions.create()
                event = {"type": "permission", "id": pid, "name": name, "args": args}
                affects = preview(name, args, session)
                if affects:
                    event["preview"] = affects
                rule = offered_rule(name, args, allowed)
                if rule:
                    event["rule"] = rule
                if risky:
                    event["once"] = True
                yield event
                decision = permissions.wait(pid)
                yield {"type": "permission_result", "id": pid, "decision": decision}

                if decision == "always_command" and rule:
                    try:
                        rules = assistants.allow_command(rule, aid).get("allowed_commands", [])
                    except (OSError, ValueError) as e:
                        print(f"[permissions] couldn't save the rule {rule!r}: {e}")
                elif decision == "always":
                    try:
                        assistants.set_tool_state(name, "on", aid)
                    except (OSError, ValueError) as e:
                        print(f"[permissions] couldn't save 'always allow' for {name}: {e}")
                    ask.discard(name)
                elif decision not in ("allow", "always_command"):
                    checks.refused = checks.refused or name == "run_command"
                    rewrites.held = {}
                    note = {"timeout": TIMED_OUT, "unattended": UNATTENDED}.get(decision, DENIED).format(name=name)
                    messages.append({"role": "tool", "tool_name": name, "content": note})
                    continue

            if name == "plan":
                planned = True
            yield {"type": "tool_start", "name": name, "args": args}
            args = {k: v for k, v in args.items() if k != SESSION_KEY}
            result = call_tool(name, {**args, SESSION_KEY: session} if session is not None else args)
            yield {"type": "tool_end", "name": name, "result": result}
            checks.saw(name, args, result)
            rewrites.saw(name, args, result)
            result += syntax_note(name, args, result)
            if "table_query" in allowed:
                result += tables.hint(name, args, result)
            if name != "plan" and not planning:
                result += reminder(session)
            messages.append({"role": "tool", "tool_name": name, "content": result})

        if free_plans and all(c.function.name == "plan" for c in tool_calls):
            free_plans -= 1
            steps_left += 1

        step = {(c.function.name, str(c.function.arguments), m["content"])
                for c, m in zip(tool_calls, messages[-len(tool_calls):])}
        repeats = repeats + 1 if step <= tried and not any(c.function.name in MAY_REPEAT for c in tool_calls) else 0
        tried |= step
        if repeats >= STUCK_STEPS:
            print(f"[model] {repeats} steps in a row changed nothing, stopping: {tool_calls[0].function.name}")
            break

        # Cool mode: a short rest between steps, so a long task doesn't run
        # the chip flat out from start to finish.
        rest = cool.pause()
        if rest:
            yield {"type": "status", "text": "Resting a moment to stay cool"}
            time.sleep(rest)

        # Checked here rather than at the top of the loop, because what has to
        # be prevented is the *next* call: the tool results just added make the
        # following request bigger than the one that got us here.
        if byok:
            usage.check(provider, spent)

    # Out of steps: one last pass with no tools, so the model explains honestly.
    yield {"type": "tool_start", "name": "out_of_steps", "args": {"limit": max_steps}}
    yield {"type": "tool_end", "name": "out_of_steps", "result": "It kept repeating the same step." if repeats >= STUCK_STEPS else "Step budget used up."}
    messages.append({"role": "user", "content": OUT_OF_STEPS})
    content = ""
    messages, _ = context.fit(messages, NUM_CTX, None, where="final pass", pin=question)
    for chunk in _chat_stream(model, messages, None, temperature, provider):
        if chunk.message.content:
            content += chunk.message.content
            yield {"type": "token", "text": chunk.message.content}
        if getattr(chunk, "done", False):
            yield step_stats(chunk)
        reported = getattr(chunk, "usage", None)
        if byok and reported is not None:
            spent += _record(provider, reported)
            yield {"type": "usage", "turn": spent,
                   "today": usage.today_total(provider["tier"]),
                   "endpoint": provider["tier"],
                   "host": provider.get("host", "")}
    yield {"type": "final", "text": content, **({"stuck": True} if checks.stuck else {})}
