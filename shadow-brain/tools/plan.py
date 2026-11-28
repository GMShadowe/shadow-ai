"""A task list the model keeps for multi-step work, like a person ticking off
a checklist. Small models drift halfway through a long job; writing the steps
down and marking them done keeps the goal in front of them.

Kept in the chat's session, so "carry on" in the next message can pick it up.
"""

MAX_STEPS = 10
MAX_STEP_LENGTH = 160


def _as_steps(steps) -> list[str] | str:
    if isinstance(steps, str):
        steps = [line.strip(" -*0123456789.)\t") for line in steps.splitlines()]
    if not isinstance(steps, list):
        return "Error: steps must be a list of short sentences."
    clean = [str(s).strip()[:MAX_STEP_LENGTH] for s in steps if str(s).strip()]
    if len(clean) < 2:
        return "Error: a plan needs at least 2 steps. For one step, just do it."
    if len(clean) > MAX_STEPS:
        return f"Error: keep the plan to {MAX_STEPS} steps or fewer; group small ones together."
    return clean


def checklist(entry: dict) -> str:
    done = entry["done"]
    lines = [f"{i}. [{'x' if i <= done else ' '}] {step}" for i, step in enumerate(entry["steps"], start=1)]
    left = len(entry["steps"]) - done
    tail = (f"Next: {entry['steps'][done]}" if left else "All steps are done.")
    return "\n".join(lines) + "\n" + tail


def plan(steps, done=0, session: dict | None = None) -> str:
    clean = _as_steps(steps)
    if isinstance(clean, str):
        return clean
    try:
        count = int(done or 0)
    except (TypeError, ValueError):
        return "Error: done is how many steps, from the top, are finished: a whole number."
    entry = {"steps": clean, "done": max(0, min(count, len(clean)))}
    if session is not None:
        session["plan"] = entry
    return checklist(entry)


def unfinished(session: dict | None) -> list[str]:
    entry = (session or {}).get("plan")
    if not entry:
        return []
    return entry["steps"][entry["done"]:]
