"""When a job is more than the model in use does well, and what could take it over.
Decided here from the message and from what ran, never by the model: a small one
doesn't notice that it is out of its depth."""
import custom
import providers
from config import TIER_ORDER, load_tier_config
from hardware import fits
from tools.state import offline

BIG_NOTE = (
    "The user wants something big: a whole app or system with many parts. The model you run on is a small one, and on a job this "
    "size it loses track and hands over something broken, so this reply builds nothing and writes no code. Answer in three or "
    "four short, friendly sentences: say plainly that the whole thing is too big for the model in use; name the first small piece "
    "of their project that you can do well right now, one page, one script or how the data is laid out; and ask if you should "
    "start on it. {way}")
WAYS = {
    True: "Also say that the button under your reply hands the whole job to {label}, a stronger model.",
    False: "Also say that no stronger model fits this computer, and that the button under your reply is for adding an online one.",
}


# Told to start with the first piece, the 4B planned and wrote the whole app, then said it all worked.
PIECE_NOTE = (
    "Earlier in this chat the user asked for something too big for the model you run on, so it is built one small piece per "
    "reply. In this reply make only the next piece, in one or two short files, run it, and stop. Then say in a few plain "
    "sentences what works now, what is not built yet, and which piece would come next.")


def _installed() -> set[str] | None:
    try:
        names = {m.model for m in providers.ollama_client().list().models}
    except Exception as e:
        print(f"[handoff] couldn't ask Ollama which models are here: {type(e).__name__}: {e}")
        return None
    return names | {n.removesuffix(":latest") for n in names}


def _machine() -> dict:
    import cool
    return cool._machine()


def local_models() -> list[dict]:
    """The built-in models with whether each fits this computer and is downloaded, weakest first."""
    here, hw = _installed(), _machine()
    out = []
    for tier in TIER_ORDER:
        cfg = load_tier_config(tier)
        fit = fits(hw, cfg.get("requires"))
        if cfg.get("base_model") and (fit or not cfg.get("hidden")):
            out.append({**cfg, "fits": fit, "installed": None if here is None else cfg["base_model"] in here})
    return out


def stronger(tier: str, big: bool) -> dict | None:
    """What to offer instead of this model: the strongest that fits and is
    downloaded, then one to download, then the user's own API model. For a big
    build, only a model that isn't too small for one itself."""
    if tier not in TIER_ORDER:
        return None
    ahead = [m for m in local_models() if m["fits"] and TIER_ORDER.index(m["tier"]) > TIER_ORDER.index(tier)
             and not (big and m.get("big_builds") is False)]
    ahead.sort(key=lambda m: (bool(m["installed"]), TIER_ORDER.index(m["tier"])))
    if ahead:
        best = ahead[-1]
        return {"tier": best["tier"], "label": best["label"], "model": best["base_model"],
                "installed": best["installed"] is not False, "download_gb": best.get("download_gb"), "host": None}
    if not offline():
        for entry in custom.all_models():
            if entry.get("kind") == "byok":
                return {"tier": entry["id"], "label": entry["label"], "model": entry["model"], "installed": True,
                        "download_gb": None, "host": custom.host_of(entry.get("base_url", ""))}
    return None


def too_big_for(cfg: dict, kind: str | None) -> bool:
    return kind == "bigbuild" and cfg.get("big_builds") is False


def offer(tier: str, reason: str) -> dict:
    return {"reason": reason, "to": stronger(tier, reason == "big")}


def big_note(offered: dict) -> str:
    to = offered["to"]
    return BIG_NOTE.format(way=WAYS[bool(to)].format(label=to["label"] if to else ""))
