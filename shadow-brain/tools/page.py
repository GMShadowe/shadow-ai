"""try_page: a web page Shadow made is opened out of sight and used like a person would.

A calculator that answered 78 + 5 with 785 was handed over as done, because
nothing had pressed its buttons. macOS's own WebKit does it, so nothing is installed."""

import json
import math
import os
import re
import subprocess
import sys
from urllib.parse import urlsplit

from config import get_workspace
from tools.calc import NotArithmetic, _work
from tools.files import _safe_path
from tools.state import offline

MAX_STEPS = 40
FAILED = "[page check: failed]"
NOTHING_CHECKED = "[page check: nothing was checked]"
PASSED = "[page check: passed]"
NEXT_STEP = re.compile(r"\s*[\n;]\s*|,\s*(?:then\s+)?(?=(?:press|click|tap|type|key|see)\s)", re.I)
SUM = re.compile(r"(?=.*\d\s*(?:[+*×÷]|\s[-−/]\s)\s*[\d(])[\d\s.,()+*×÷/−-]+")
NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?")
LOCAL = ("localhost", "127.0.0.1")


def _shadow_ports() -> set[int]:
    return {int(os.environ.get("SHADOW_PORT", 8765)), 5173}


def _rules() -> list[dict]:
    """Offline mode holds for the page too, and no page tried here may reach Shadow itself."""
    rules = []
    if offline():
        rules += [{"trigger": {"url-filter": f"^{scheme}://"}, "action": {"type": "block"}} for scheme in ("http", "https", "ws", "wss")]
        rules += [{"trigger": {"url-filter": f"^{scheme}://{host.replace('.', '[.]')}[:/]"}, "action": {"type": "ignore-previous-rules"}}
                  for scheme in ("http", "ws") for host in LOCAL]
    return rules + [{"trigger": {"url-filter": f"^[a-z]+://[^/]*:{port}/"}, "action": {"type": "block"}} for port in _shadow_ports()]


def _plain(text: str) -> str:
    return re.sub(r"(?<=\d),(?=\d{2,3}(?!\d))", "", " ".join(text.replace("−", "-").split())).lower()


def _sum(want: str) -> float | None:
    """A sum is worked out here: asked for 78 + 5, the 4B said to look for 125."""
    if not SUM.fullmatch(want):
        return None
    try:
        return float(_work(want)[-1][1])
    except (NotArithmetic, SyntaxError, ArithmeticError, ValueError):
        return None


def _shows(wanted: str, step: dict, first: list[str]) -> bool:
    want = _plain(wanted.strip("\"' "))
    answer = _sum(want)
    if answer is not None:
        return any(math.isclose(float(n), answer, rel_tol=1e-6, abs_tol=1e-9) for n in NUMBER.findall(_plain(step["reads"])))
    before = r"(?<![\w.\-−])" if want[:1].isdigit() else r"(?<!\w)"
    # A page often keeps "7" and "days" in separate boxes, which a person still reads as "7 days".
    if any(re.search(before + re.escape(want) + r"(?!\w|[.]\d)", _plain(reads)) for reads in (step["reads"], step["reads"].replace("|", " "))):
        return True
    # A label only counts if it is new: a calculator always has a 5 on a button.
    return want in {_plain(b) for b in step["labels"]} - {_plain(b) for b in first}


def _target(path: str) -> dict:
    if re.match(r"https?://", path, re.I):
        parts = urlsplit(path)
        if parts.hostname not in LOCAL or (parts.port or 80) in _shadow_ports():
            raise ValueError("try_page only opens a page file in the workspace, or a server you started on localhost")
        return {"url": path}
    full = _safe_path(path)
    if not os.path.isfile(full):
        raise ValueError(f"there's no file {path}. Give the page's .html file")
    if not full.lower().endswith((".html", ".htm")):
        raise ValueError(f"{path} isn't a page. Give the .html file that uses it")
    return {"path": full, "root": get_workspace()}


def try_page(path: str, steps=None) -> str:
    if isinstance(steps, str):
        steps = [steps]
    steps = [one.strip() for s in steps or [] for one in NEXT_STEP.split(str(s)) if one.strip()]
    if len(steps) > MAX_STEPS:
        return f"Error: at most {MAX_STEPS} steps in one try. Split them over two calls."
    try:
        job = {**_target(str(path)), "steps": steps, "rules": _rules()}
    except ValueError as e:
        return f"Error: {e}."
    try:
        ran = subprocess.run([sys.executable, os.path.join(os.path.dirname(__file__), "page_runner.py")],
                             input=json.dumps(job), capture_output=True, text=True, timeout=40 + 2 * len(steps))
        out = json.loads(ran.stdout.strip().splitlines()[-1])
    except subprocess.TimeoutExpired:
        out = {"problem": "it stopped responding, which usually means a loop that never ends"}
    except (OSError, ValueError, IndexError) as e:
        print(f"[page] couldn't try {path}: {e}; {ran.stderr[-400:] if 'ran' in locals() else ''}")
        return "Error: Shadow's own page checker broke, so the page is untested. Say that plainly."
    if out.get("problem"):
        return f"{path}: {out['problem']}.\n{FAILED}"
    return _report(str(path), out)


def _report(path: str, out: dict) -> str:
    lines = [f"Opened {path}. It shows: {out['start'][:300] or '(no text)'}"]
    checks = wrong = 0
    # Shown what came out before saying what should, a model checks for that, right or wrong.
    told = any(re.match(r"see\s", step["step"], re.I) for step in out["done"])
    for step in out["done"]:
        see = re.match(r"see\s+(.+)", step["step"], re.I)
        shows = step["reads"][:200] or "(no text)"
        if see:
            checks += 1
            good = _shows(see[1], step, out["buttons"])
            wrong += not good
            answer = _sum(_plain(see[1].strip("\"' ")))
            lines.append(step["step"] + (f" (which is {answer:.10g})" if answer is not None else "") + ": " + ("yes" if good else f"NO, it shows: {shows}"))
        elif step["missing"]:
            wrong += 1
            lines.append(f"{step['step']}: NOT FOUND on the page")
        else:
            lines.append(f"{step['step']}: " + ("no text changed" if not step["changed"] else f"now shows {shows}" if told else "the text changed"))
    if any(step["missing"] for step in out["done"]):
        lines.append(f"What can be pressed: {', '.join(out['buttons']) or 'nothing'}. Fields: {', '.join(out['fields']) or 'none'}.")
    if out["errors"]:
        lines.append("Errors in the page: " + "; ".join(dict.fromkeys(out["errors"]))[:600])
    if out["twice"]:
        lines.append(f"These ids are used more than once, so code that looks them up only ever finds the first: {', '.join(out['twice'])}.")
    if wrong or out["errors"]:
        lines.append("Work out by hand what it should show, then fix the cause and try it again.")
        lines.append(FAILED)
    elif not checks:
        lines.append("Nothing was compared with what it should show. Work out the right results yourself and try it again with a 'see' step for each.")
        lines.append(NOTHING_CHECKED)
    else:
        if "://" not in path:
            lines.append("The user opens it from its card under your reply; it needs no server.")
        lines.append(PASSED)
    return "\n".join(lines)
