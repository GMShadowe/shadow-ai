"""Reads this computer's specs, decides which tiers fit it, and whether Cool
mode should start on."""

import os
import platform
import shutil
import subprocess
import time

_gpu: dict | None = None
_gpu_read = False
_chip: str | None = None
_low_power: tuple[float, bool | None] = (0.0, None)
LOW_POWER_TTL = 30


def get_hardware(workspace: str) -> dict:
    system = platform.system()
    if system == "Darwin":
        os_name = f"macOS {platform.mac_ver()[0]}"
    else:
        os_name = f"{system} {platform.release()}"

    info = {
        "os": os_name,
        "machine": platform.machine(),
        "chip": chip(),
        "cpu_cores": os.cpu_count(),
        "cpu_physical": None,
        "ram_total_gb": None,
        "ram_free_gb": None,
        "gpu": gpu(),
        "low_power": low_power_mode(),
    }
    info["runs_on_cpu"] = runs_on_cpu(info)
    try:
        import psutil
        vm = psutil.virtual_memory()
        info["ram_total_gb"] = round(vm.total / 1e9, 1)
        info["ram_free_gb"] = round(vm.available / 1e9, 1)
        info["cpu_physical"] = psutil.cpu_count(logical=False)
    except ImportError:
        pass

    target = workspace if os.path.isdir(workspace) else os.path.expanduser("~")
    disk = shutil.disk_usage(target)
    info["disk_free_gb"] = round(disk.free / 1e9, 1)
    info["disk_total_gb"] = round(disk.total / 1e9, 1)
    info["models_disk_free_gb"] = _models_disk_free_gb()
    return info


def chip() -> str:
    global _chip
    if _chip is None:
        _chip = platform.processor() or platform.machine()
        if platform.system() == "Darwin":
            try:
                _chip = subprocess.run(["sysctl", "-n", "machdep.cpu.brand_string"], capture_output=True, text=True,
                                       timeout=3).stdout.strip() or _chip
            except (OSError, subprocess.SubprocessError) as e:
                print(f"[hardware] couldn't read the chip's name: {e}")
    return _chip


def _models_disk_free_gb() -> float | None:
    """On the disk Ollama keeps its models on, which needn't be the workspace's."""
    folder = os.path.abspath(os.path.expanduser(os.environ.get("OLLAMA_MODELS") or "~/.ollama/models"))
    while not os.path.isdir(folder) and folder != os.path.dirname(folder):
        folder = os.path.dirname(folder)
    try:
        return round(shutil.disk_usage(folder).free / 1e9, 1)
    except OSError as e:
        print(f"[hardware] couldn't read the free space where Ollama keeps its models: {e}")
        return None


def runs_on_cpu(hw: dict) -> bool:
    """No graphics chip Ollama can use, so the model runs on the processor:
    reading a chat is about 9x slower there (94 against 846 tokens a second
    for the 4B on an M5). AMD cards aren't read yet, so they count as none."""
    is_apple_silicon = (hw.get("os") or "").startswith("macOS") and hw.get("machine") == "arm64"
    return not is_apple_silicon and not hw.get("gpu")


def gpu() -> dict | None:
    """An NVIDIA card, if there is one. Read once: it doesn't change while
    the brain runs. Apple silicon has no separate card - its memory is the
    machine's memory, which ram_total_gb already says."""
    global _gpu, _gpu_read
    if _gpu_read:
        return _gpu
    _gpu_read = True
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=5, check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError) as e:
        print(f"[hardware] nvidia-smi is installed but didn't answer: {e}")
        return None
    cards = []
    for line in out.strip().splitlines():
        name, _, mib = line.rpartition(",")
        try:
            cards.append({"name": name.strip().removeprefix("NVIDIA ").removeprefix("GeForce "),
                          "vram_gb": round(int(mib.strip()) / 1024), "vendor": "nvidia"})
        except ValueError:
            print(f"[hardware] couldn't read nvidia-smi's line: {line!r}")
    _gpu = max(cards, key=lambda c: c["vram_gb"]) if cards else None
    return _gpu


def low_power_mode() -> bool | None:
    """macOS Low Power Mode, which slows the chip down and with it the heat.
    None where there is no such thing or it can't be read."""
    global _low_power
    if platform.system() != "Darwin":
        return None
    at, value = _low_power
    if time.monotonic() - at < LOW_POWER_TTL:
        return value
    try:
        out = subprocess.run(["pmset", "-g"], capture_output=True, text=True, timeout=3).stdout
        line = next((l for l in out.splitlines() if "lowpowermode" in l), None)
        value = None if line is None else line.split()[-1] == "1"
    except (OSError, subprocess.SubprocessError) as e:
        print(f"[hardware] couldn't read Low Power Mode: {e}")
        value = None
    _low_power = (time.monotonic(), value)
    return value


def memory_on_the_box(decimal_gb: float | None) -> int:
    """psutil counts decimal gigabytes, so a 16 GB Mac reports 17.2. People
    know their machine by the number on the box."""
    return round(decimal_gb * 1e9 / 2 ** 30) if decimal_gb else 0


def _nvidia_vram(hw: dict) -> int:
    card = hw.get("gpu") or {}
    return card.get("vram_gb", 0) if card.get("vendor") == "nvidia" else 0


GIB = 2 ** 30 / 1e9
# A loaded model beside its download, with a 16K chat: the 4B is 3.3 GB on disk and 3.6 loaded, and grows as it is used.
LOADED, CHAT_GB = 1.1, 0.5
# How much of a card a model can have; the screen and other programs use the rest.
CARD_SHARE = 0.9
# With less of it on the graphics chip than this, a model waits for the processor most of the time.
MIN_ON_CARD = 0.6
# Memory the user's own apps need beside a model for it to be suggested.
LEFT_FOR_APPS_GB = 12
DISK_SPARE_GB = 5
# GB a second a model gets through, on the low side: the 4B wrote 39 tokens a second on an M5, which is 103.
APPLE_PACE = {"Ultra": 560, "Max": 280, "Pro": 140}
APPLE_BASE_PACE, CARD_PACE, PROCESSOR_PACE = 70, 175, 28
FULL_PACE_CORES = 6
QUICK, STEADY = 20, 12


def _memory_for_models(ram: float) -> float:
    """Half of the first 16 GB and three quarters of the rest: the system and the user's apps don't grow with the machine."""
    first = min(ram, 16 * GIB)
    return first * 0.5 + (ram - first) * 0.75


def judge(hw: dict, tier: dict) -> dict:
    """How a built-in model would run here: whether it fits, tokens a second
    (a rough guess, only used to compare and to pick a word), and whether it is
    comfortable enough to suggest."""
    ram = memory_on_the_box(hw.get("ram_total_gb")) * GIB
    if not ram:
        return {"fits": True, "pace": None, "comfortable": False}
    need = tier["download_gb"] * LOADED + CHAT_GB
    if runs_on_cpu(hw):
        # Reading a chat on the processor is so slow that only the smallest model is bearable.
        on_card, spill, fits_here = 0.0, need, not tier.get("needs_graphics")
        chip = PROCESSOR_PACE
    elif hw.get("gpu"):
        on_card = min(1.0, _nvidia_vram(hw) * GIB * CARD_SHARE / need)
        spill = need * (1 - on_card)
        fits_here = on_card >= MIN_ON_CARD or not tier.get("needs_graphics")
        chip = CARD_PACE
    else:
        on_card, spill, fits_here = 1.0, need, True
        chip = next((pace for name, pace in APPLE_PACE.items() if name in (hw.get("chip") or "")), APPLE_BASE_PACE)
    processor = PROCESSOR_PACE * min(1.0, (hw.get("cpu_physical") or FULL_PACE_CORES) / FULL_PACE_CORES)
    pace = 1 / (tier["active_gb"] * (on_card / chip + (1 - on_card) / processor))
    fits_here = fits_here and spill <= _memory_for_models(ram)
    return {"fits": fits_here, "pace": pace,
            "comfortable": fits_here and pace >= STEADY and ram - spill >= LEFT_FOR_APPS_GB}


def fits(hw: dict, tier: dict) -> bool:
    return judge(hw, tier)["fits"]


def expect(hw: dict, tier: dict) -> str | None:
    """What to say about its speed here, or None when it can't be told."""
    pace = judge(hw, tier)["pace"]
    if pace is None:
        return None
    if runs_on_cpu(hw) or pace < STEADY:
        return "Answers slowly here."
    return "Answers quickly here." if pace >= QUICK else "Answers at a steady pace here."


def no_disk_room(hw: dict, tier: dict) -> str | None:
    """Why there is no room to download it, or None."""
    free = hw.get("models_disk_free_gb")
    if free is None or free >= tier["download_gb"] + DISK_SPARE_GB:
        return None
    return f"Needs {tier['download_gb'] + DISK_SPARE_GB:.0f} GB of free disk space to download. {free:.0f} GB is free"


def recommend_tier(hw: dict, installed: set[str] | None = None) -> str:
    """The strongest model that runs comfortably, not the biggest thing that
    loads: a 9B on a 16 GB laptop works, but warm and slow enough to worry
    someone who doesn't know a model is running."""
    from config import TIER_ORDER, load_tier_config
    good = [t for t in map(load_tier_config, TIER_ORDER) if judge(hw, t)["comfortable"]
            and (t["base_model"] in (installed or ()) or not no_disk_room(hw, t))]
    return good[-1]["tier"] if good else TIER_ORDER[0]


def cool_by_default(hw: dict) -> bool:
    """Cool mode starts on where a model works the machine hardest."""
    return memory_on_the_box(hw.get("ram_total_gb")) <= 16 and _nvidia_vram(hw) < 8
