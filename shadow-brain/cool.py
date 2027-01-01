"""Cool mode: the model does less at once, so the machine runs quieter and
cooler, and answers take a little longer.

What cools a machine is less work, so Cool mode caps the steps a turn may
take, pauses between them, and holds memory saving back until the chat is
quiet. It used to halve the processor threads where the model runs on the
processor; there that doubled a wait that is already the longest Shadow has
(43s before the first word of a 4K-token chat on an M5's processor alone).
"""

import platform

STEP_CAP = 40
STEP_PAUSE_SECONDS = 1.5
HOT_PAUSE_SECONDS = 10
QUIET_SECONDS = 120
KEEP_ALIVE = "10m"

_default: bool | None = None


def default() -> bool:
    global _default
    if _default is None:
        import hardware
        _default = hardware.cool_by_default(_machine())
    return _default


def on() -> bool:
    from settings import get_settings
    chosen = get_settings().get("cool_mode")
    return default() if chosen is None else bool(chosen)


def _machine() -> dict:
    import hardware
    hw = {"os": "macOS" if platform.system() == "Darwin" else platform.system(),
          "machine": platform.machine(), "gpu": hardware.gpu(), "ram_total_gb": None}
    try:
        import psutil
        hw["ram_total_gb"] = round(psutil.virtual_memory().total / 1e9, 1)
    except ImportError:
        pass
    return hw


def steps(limit: int) -> int:
    return min(limit, STEP_CAP) if on() else limit


def pause() -> float:
    import safety
    if safety.running_hot():
        return HOT_PAUSE_SECONDS
    return STEP_PAUSE_SECONDS if on() else 0.0


def keep_alive(normal: str) -> str:
    return KEEP_ALIVE if on() else normal


def quiet_seconds(normal: float) -> float:
    return QUIET_SECONDS if on() else normal


def report(hw: dict) -> dict:
    """What Settings shows about Cool mode on this machine."""
    return {
        "on": on(),
        "default": default(),
        "suggest_low_power": on() and hw.get("low_power") is False,
    }
