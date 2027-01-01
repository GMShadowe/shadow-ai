"""Model tiers and effort levels. User choices come from settings.py."""

import json
import os

from settings import get_settings

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Four tiers, and the ids match the labels the user sees - the old
# potato/medium/good ids against Efficient/Default/Plus labels were a
# standing source of confusion.
TIER_ORDER = ["default", "plus", "primal", "max"]

# Old ids, so saved profiles and remembered preferences keep working.
# "potato" was the 2B tier, dropped because its failures were tool-use
# competence rather than anything a smaller choice of tools could fix
# (see the tool tree note in CLAUDE.md). Anything pointing at it lands on
# the new floor, the 4B.
TIER_ALIASES = {"potato": "default", "medium": "default", "good": "plus", "inkling": "max", "gpt-oss": "max"}

# Effort is how hard Shadow thinks. The steps are only where a turn that never
# finishes is stopped: a money sum ran out one subtraction short at six.
EFFORT_STEPS = {"low": 10, "medium": 20, "high": 40, "extra": 60, "ultra": 100}
# Every step of an API model is a call the user pays for.
PAID_STEPS = {"low": 3, "medium": 8, "high": 20, "extra": 20, "ultra": 32}
# Tokens a model may think for before each step; an effort not here doesn't think.
THINK_TOKENS = {"high": 2000, "extra": 4000, "ultra": 6000}
# Sums, dates and study questions are thought about at medium too.
CARE_TOKENS = 700


def normalize_tier(name: str | None) -> str | None:
    """A model id as it is today, or None if the name means nothing.

    Besides the built-in tiers this accepts the user's own models, whose ids
    are prefixed byom: or byok: (see custom.py). They behave like tiers
    everywhere above this file.
    """
    if not name:
        return None
    if name in TIER_ORDER:
        return name
    if name in TIER_ALIASES:
        return TIER_ALIASES[name]
    import custom
    if custom.is_custom(name) and custom.get(name) is not None:
        return name
    return None


def default_tier() -> str:
    from assistants import get_profile
    return normalize_tier(get_profile()["model"]) or TIER_ORDER[0]


def default_effort() -> str:
    from assistants import get_profile
    effort = get_profile()["effort"]
    return effort if effort in EFFORT_STEPS else "medium"


def relative(path: str, start: str) -> str:
    """With "/" on Windows too: the window, undo and the model all read names written this way."""
    return os.path.relpath(path, start).replace(os.sep, "/")


def get_workspace() -> str:
    path = os.path.realpath(os.path.expanduser(get_settings()["workspace"]))
    os.makedirs(path, exist_ok=True)
    return path


def load_tier_config(name: str | None = None) -> dict:
    """The config for a model, whether it is a built-in tier or one of the
    user's own. Same keys either way - label, base_model, vision - so the
    rest of the brain doesn't care which it got."""
    tier = default_tier() if name is None else normalize_tier(name)
    if tier is None:
        raise ValueError(
            f"Unknown model '{name}'. The built-in tiers are: {', '.join(TIER_ORDER)}. "
            "Your own models are listed in Settings - Models & brain."
        )

    import custom
    if custom.is_custom(tier):
        entry = custom.get(tier)
        if entry is None:
            raise ValueError(
                f"The model '{tier}' isn't in your list any more. Pick another one in Settings."
            )
        cfg = {
            "tier": tier,
            "kind": entry["kind"],
            "label": entry["label"],
            "description": ("Your own model, running in your Ollama." if entry["kind"] == "byom"
                            else f"Your own endpoint at {custom.host_of(entry.get('base_url', ''))}."),
            "base_model": entry["model"],
            "vision": bool(entry.get("vision")),
            "tools": bool(entry.get("tools", True)),
            "custom": True,
        }
        if entry["kind"] == "byok":
            cfg["base_url"] = entry.get("base_url", "")
            cfg["host"] = custom.host_of(entry.get("base_url", ""))
            cfg["key"] = entry.get("key", "")  # never leaves the brain
            # The spend caps have to travel with the config: model.py checks
            # them against this dict, not against the stored entry.
            cfg["cap_turn"] = int(entry.get("cap_turn") or 0)
            cfg["cap_day"] = int(entry.get("cap_day") or 0)
        return cfg

    with open(os.path.join(BASE_DIR, "tiers", f"{tier}.json"), "r", encoding="utf-8") as f:
        cfg = json.load(f)
    cfg["tier"] = tier
    cfg.setdefault("kind", "builtin")
    cfg.setdefault("tools", True)
    cfg.setdefault("custom", False)
    return cfg


def is_placeholder(name: str | None = None) -> bool:
    """Primal has no model chosen yet, so it can't run anything. Callers
    check this instead of discovering it as an Ollama error."""
    try:
        cfg = load_tier_config(name)
    except (ValueError, OSError):
        return False
    return bool(cfg.get("placeholder")) or not cfg.get("base_model")


def all_tiers(include_custom: bool = True) -> list[dict]:
    """The built-in tiers, then the user's own models, in picker order."""
    out = [load_tier_config(n) for n in TIER_ORDER]
    if include_custom:
        import custom
        for entry in custom.all_models():
            try:
                out.append(load_tier_config(entry["id"]))
            except (ValueError, OSError) as e:
                print(f"[config] skipping custom model {entry.get('id')}: {e}")
    return out


def max_steps(effort: str | None = None, paid: bool = False) -> int:
    import cool
    table = PAID_STEPS if paid else EFFORT_STEPS
    return cool.steps(table.get(effort or default_effort(), table["medium"]))
