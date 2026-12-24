"""The user's screen, for a message that asks about it ("what's on my screen?").

The window captured is the one in front of Shadow's: the user typed or spoke
in Shadow, so the screen itself would mostly show Shadow. It goes on the
message as an image, so the chat shows exactly what Shadow saw, and the Mac's
own text reader (Vision) reads its words, which the 4B gets wrong on its own.
Mac only, and never sent to a BYOK model (server._look_at_screen)."""
import base64
import io
import os
import re
import subprocess
import sys
import tempfile

from PIL import Image

ASKS_RE = re.compile(
    r"\b(?:on|at|read|see|check)\s+(?:my|the|this)\s+screen\b(?!\s*record)|"
    r"\bwhat(?:'s| is)\s+on\s+screen\b|\bwhat\s+am\s+i\s+looking\s+at\b", re.I)
# shadow-ui/index.html's <title>, which browsers give the window.
SHADOW_WINDOW_RE = re.compile(r"^Shadow(?:\s+[-–—|].*)?$")
MIN_SIDE = 200
MAX_SIDE = 1440
MAX_LINES = 80
MAX_CHARS = 4000


class ScreenError(Exception):
    pass


def asks_about_screen(text: str) -> bool:
    return sys.platform == "darwin" and bool(ASKS_RE.search(text or ""))


def front_window(windows: list[dict]) -> dict | None:
    """The first ordinary window, front to back, that isn't Shadow's."""
    for w in windows:
        bounds = w.get("kCGWindowBounds") or {}
        if (w.get("kCGWindowLayer") != 0 or w.get("kCGWindowAlpha", 1) == 0
                or bounds.get("Width", 0) < MIN_SIDE or bounds.get("Height", 0) < MIN_SIDE
                or SHADOW_WINDOW_RE.match(w.get("kCGWindowName") or "")):
            continue
        return w
    return None


def _windows() -> list[dict]:
    import Quartz
    if not Quartz.CGPreflightScreenCaptureAccess():
        Quartz.CGRequestScreenCaptureAccess()
        raise ScreenError(
            "Shadow can't see your screen yet. Open System Settings - Privacy & Security - Screen Recording, "
            "turn on the app Shadow runs in (like Terminal), then restart Shadow and ask again.")
    options = Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements
    return list(Quartz.CGWindowListCopyWindowInfo(options, Quartz.kCGNullWindowID) or [])


def _grab(window_id: int) -> Image.Image:
    with tempfile.TemporaryDirectory() as folder:
        path = os.path.join(folder, "screen.png")
        done = subprocess.run(["screencapture", "-x", "-o", "-l", str(window_id), path],
                              capture_output=True, text=True, timeout=10)
        if done.returncode != 0 or not os.path.exists(path):
            raise ScreenError(f"The Mac wouldn't capture the window: {done.stderr.strip() or 'no image came back'}.")
        image = Image.open(path)
        image.load()
    return image


def capture() -> dict:
    """{image: JPEG base64, window: "App - title", text: [lines read off it]}."""
    if sys.platform != "darwin":
        raise ScreenError("Looking at the screen works only on a Mac for now.")
    window = front_window(_windows())
    if window is None:
        raise ScreenError("There's no window beside Shadow's to look at. Put the window you mean on the "
                          "same screen as Shadow, then ask again.")
    return shot_of(_grab(window["kCGWindowNumber"]),
                   window.get("kCGWindowOwnerName") or "an app", window.get("kCGWindowName") or "")


def shot_of(image: Image.Image, app: str, title: str) -> dict:
    image = image.convert("RGB")
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    from tools.video import read_text
    lines = read_text(image, MAX_LINES) or []
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    return {"image": base64.b64encode(buffer.getvalue()).decode(),
            "window": f"{app} - {title}" if title and title != app else app,
            "text": lines}


def describe(shot: dict) -> str:
    """What follows the user's words for the model: where the image came from and its text."""
    text = "\n".join(shot["text"])[:MAX_CHARS] or "(the Mac found no text on it)"
    return (f"\n\n[My screen: the {shot['window']} window, captured as I sent this and attached as the image. "
            f"Text the Mac read on it:\n{text}]")
