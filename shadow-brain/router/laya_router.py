"""Fast, persistent Laya wrapper with automatic device selection."""

import os
import threading
import time
import warnings

# Avoid TensorFlow initialization issues in supported environments.
os.environ.setdefault("USE_TF", "0")

# classifier.py's thresholds were tuned on this exact revision. To upgrade, re-run
# test_router.py, then update the SHA and the sha256 digests below.
LAYA_REPO = "convaiinnovations/laya"
LAYA_REVISION = "7b928d828b7b0e022f929d9bd2e44165aa270148"
LAYA_SHA256 = {
    "model.safetensors": "891102d372688fc2a094dac56a384bc537b87c63f21f9f3dac0be2b7cbc8d86c",
    "rl_agent_config.json": "ae287b56bbcf5f8c4f4541ae9dfd00c914c4c48b940b8398c3058af37ba92bbd",
    "encoder/config.json": "bf3ab80598fdccf414855a2ce80f22859e4492d06ca8a62ddd1cfb63972f8979",
    "tokenizer/tokenizer_config.json": "50044de60daaa73df97d262e15a40d4faf0160e7d742df64b377877a1320dd12",
    "tokenizer/tokenizer.json": "6c8aaa9a542084f2457eab775d4eeb51f92a70c0fd9de28d5edb0ddec3c08d30",
}

LAYA_FILES = ["rl_agent_config.json", "model.safetensors", "tokenizer/*", "encoder/*"]

# A checkpoint fine-tuned with laya-train/ and put here by laya-train/install.py,
# which records its digests. Used instead of the pinned one when present.
TUNED_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "laya")
TUNED_RECORD = "installed.json"


def _sha256(path: str) -> str:
    import hashlib
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def tuned_checkpoint() -> str | None:
    """The installed fine-tune, if there is one and every file still matches
    the digest recorded when it was installed. Otherwise the pinned Laya."""
    record = os.path.join(TUNED_DIR, TUNED_RECORD)
    if not os.path.exists(record):
        return None
    import json
    try:
        with open(record, encoding="utf-8") as f:
            digests = json.load(f)["sha256"]
        changed = [name for name, expected in digests.items()
                   if _sha256(os.path.join(TUNED_DIR, name)) != expected]
    except Exception as e:
        print(f"[Laya] The fine-tuned checkpoint in {TUNED_DIR} can't be read ({e}); using the pinned Laya. "
              "Reinstall it with laya-train/install.py, or remove it with --remove.")
        return None
    if changed:
        print(f"[Laya] {', '.join(changed)} in {TUNED_DIR} changed since it was installed; using the pinned "
              "Laya. Reinstall it with laya-train/install.py.")
        return None
    return TUNED_DIR


_agent = None
_device = None
_load_lock = threading.Lock()
# One prediction at a time, so a warmup started while typing and the real
# routing of the message that follows can't run on the device together.
_predict_lock = threading.Lock()
_last_predict = 0.0
_warming = False

# Measured on an M-series Mac: a prediction right after another takes ~65ms,
# ~110ms after up to 20s idle, and ~320ms - as slow as the first one - after
# 45s. Warming at most this often while someone types keeps it in the first
# two bands without running predictions back to back.
WARM_INTERVAL_S = 10


def _select_device(torch) -> str:
    """Prefer the best available supported inference device."""
    requested = os.getenv("LAYA_DEVICE", "auto").strip().lower()

    available = {
        "cpu": True,
        "cuda": torch.cuda.is_available(),
        "mps": (
            hasattr(torch.backends, "mps")
            and torch.backends.mps.is_available()
        ),
    }

    if requested == "auto":
        for device in ("cuda", "mps", "cpu"):
            if available[device]:
                return device

    elif requested in available:
        if available[requested]:
            return requested

        warnings.warn(
            f"LAYA_DEVICE={requested!r} is unavailable; "
            "selecting an available device automatically.",
            RuntimeWarning,
        )

    else:
        warnings.warn(
            f"Unknown LAYA_DEVICE={requested!r}; "
            "selecting an available device automatically.",
            RuntimeWarning,
        )

    for device in ("cuda", "mps", "cpu"):
        if available[device]:
            return device

    return "cpu"


def _configure_cpu(torch) -> int:
    """Set a configurable CPU thread count before loading Laya."""
    configured = os.getenv("LAYA_CPU_THREADS")

    if configured is not None:
        try:
            threads = int(configured)
        except ValueError as exc:
            raise ValueError(
                "LAYA_CPU_THREADS must be a positive integer."
            ) from exc

        if threads < 1:
            raise ValueError("LAYA_CPU_THREADS must be at least 1.")
    else:
        # Conservative default; benchmark other values on each machine.
        threads = min(4, os.cpu_count() or 1)

    torch.set_num_threads(threads)
    return threads


def cached_snapshot() -> str | None:
    from huggingface_hub import snapshot_download
    try:
        return snapshot_download(LAYA_REPO, revision=LAYA_REVISION, allow_patterns=LAYA_FILES,
                                 local_files_only=True)
    except Exception:
        return None


def model_cached() -> bool:
    return cached_snapshot() is not None


def _half_on_mps(agent):
    """Laya's 421M weights load as float32, 1.6 GB of a Mac's shared memory.
    In float16 they take 0.8 GB and route twice as fast; all 88 real test
    messages got the same route. Only measured on Apple silicon."""
    if _device == "mps":
        agent.model.half()
        import torch
        torch.mps.empty_cache()
    return agent


def load():
    """Load Laya once and reuse the same agent."""
    global _agent, _device

    if _agent is None:
        with _load_lock:
            # Check again after acquiring the lock.
            if _agent is None:
                import torch

                _device = _select_device(torch)

                if _device == "cpu":
                    threads = _configure_cpu(torch)
                    print(f"[Laya] Device: CPU | Threads: {threads}")
                else:
                    print(f"[Laya] Device: {_device}")

                import laya

                tuned = tuned_checkpoint()
                if tuned:
                    print(f"[Laya] Using the fine-tuned checkpoint in {tuned}")
                    _agent = _half_on_mps(laya.load(tuned, device=_device))
                    return _agent

                source = cached_snapshot()
                if source is None:
                    from settings import get_settings
                    if get_settings().get("offline"):
                        raise RuntimeError(
                            "The Laya router hasn't been downloaded yet and offline mode is on, so "
                            "routing uses keywords. Turn offline mode off once to download it.")

                _agent = _half_on_mps(laya.load(
                    source or LAYA_REPO,
                    revision=LAYA_REVISION,
                    expected_sha256=LAYA_SHA256,
                    device=_device,
                ))

    return _agent


def predict_routes(
    text: str,
    previous: str | None = None,
) -> tuple[dict, float]:
    """Return ({route: probability}, warm inference milliseconds)."""
    import torch
    from router.routes import QUESTIONS

    agent = load()

    state = text[:1500]
    if previous:
        state = (
            f"Previous message: {previous[:400]}\n"
            f"Current message: {state}"
        )

    result, elapsed_ms = _predict(agent, torch, state, QUESTIONS)
    probabilities = result["answers"]["route"]["probabilities"]
    return probabilities, elapsed_ms


def predict_kind(text: str, previous: str | None = None) -> dict:
    """{kind: probability} for what the message is, whichever tools it needs."""
    import torch
    from router.routes import KIND_QUESTIONS

    state = f"Previous message: {previous[:400]}\nCurrent message: {text[:1500]}" if previous else text[:1500]
    return _predict(load(), torch, state, KIND_QUESTIONS)[0]["answers"]["kind"]["probabilities"]


def predict_comfort(text: str, previous: str | None = None) -> float:
    import torch
    from router.routes import COMFORT_QUESTIONS

    state = f"Previous message: {previous[:400]}\nCurrent message: {text[:1500]}" if previous else text[:1500]
    return _predict(load(), torch, state, COMFORT_QUESTIONS)[0]["answers"]["comfort"]["probabilities"]["yes"]


def _predict(agent, torch, state: str, questions) -> tuple[dict, float]:
    global _last_predict
    with _predict_lock:
        start = time.perf_counter()
        # Safe for inference; avoids autograd overhead if not already disabled.
        with torch.inference_mode():
            result = agent.predict(state, questions)
        _last_predict = time.monotonic()
        return result, (time.perf_counter() - start) * 1000


def warmup() -> float:
    """Run one discarded prediction to warm up the inference path."""
    import torch
    from router.routes import QUESTIONS

    return _predict(load(), torch, "Warmup routing request.", QUESTIONS)[1]


def warm_in_background() -> str:
    """Warm Laya on a thread because someone has started typing, so the
    message they send is routed at warm speed. Returns what it did, and never
    loads Laya: a router that isn't loaded yet is loading at startup already.
    """
    global _warming
    if _agent is None:
        return "not loaded"
    with _load_lock:
        if _warming:
            return "already warming"
        if time.monotonic() - _last_predict < WARM_INTERVAL_S:
            return "already warm"
        _warming = True

    def run():
        global _warming
        try:
            warmup()
        except Exception as e:
            print(f"[Laya] warmup failed: {e}")
        finally:
            _warming = False

    threading.Thread(target=run, name="laya-warm", daemon=True).start()
    return "warming"
