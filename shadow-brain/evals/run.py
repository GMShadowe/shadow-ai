"""Replays real conversations that went wrong against the live pipeline and
scores the replies with plain checks. Needs Ollama running and the tier's
model pulled. Writes nothing into the real data folder.

    .venv/bin/python evals/run.py                  # every case, 3 runs each
    .venv/bin/python evals/run.py --only hi-lol --runs 1
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime

BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BRAIN)

HERE = os.path.dirname(os.path.abspath(__file__))
CASES = os.path.join(HERE, "cases.jsonl")
RESULTS = os.path.join(HERE, "results")

FACTS = [
    "Name: Kavya",
    "Likes filter coffee",
    "Favourite colour: teal",
    "Training for a half marathon in March",
]
WORKSPACE_FILES = {
    "notes.md": "# Groceries\n- oat milk\n- cardamom\n- basmati rice\n",
    "app.py": "def greet(name):\n    return f'hello {name}'\n",
    "data.csv": "city,temp\npune,31\nlondon,7\n",
    "stats.py": "def average(xs):\n    return sum(xs) / len(xs) + 1\n",
}
WEATHER = "Sunny +31°C"
NOT_REAL_TOOLS = {"honesty_check", "self_check"}


def setup(root: str, tier: str, effort: str) -> str:
    from tests.helpers import redirect_data
    import awareness
    import settings

    data = os.path.join(root, "data")
    workspace = os.path.join(root, "workspace")
    os.makedirs(data)
    os.makedirs(workspace)
    for name, text in WORKSPACE_FILES.items():
        with open(os.path.join(workspace, name), "w") as f:
            f.write(text)
    redirect_data(data)
    awareness._weather = lambda location: WEATHER
    settings.update_settings({"router": "laya", "workspace": workspace, "log_turns": False})

    import assistants
    import storage
    from memory import long_term
    aid = assistants.active_id()
    assistants.update_profile({"name": "Shadow", "model": tier, "effort": effort, "tone": "casual",
                               "response_length": "balanced", "location": "Pune",
                               "auto_memory": False}, aid)
    storage.init()
    long_term.init()
    return aid


def reset_memory(aid: str) -> None:
    from memory import long_term
    long_term.clear()
    for fact in FACTS:
        if not long_term.add(fact, aid=aid):
            raise RuntimeError(f"Couldn't store {fact!r}: is nomic-embed-text pulled?")


def reset_workspace(workspace: str) -> None:
    for name in os.listdir(workspace):
        path = os.path.join(workspace, name)
        shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    for name, text in WORKSPACE_FILES.items():
        with open(os.path.join(workspace, name), "w") as f:
            f.write(text)


def run_setup(case: dict, workspace: str) -> None:
    from tools import documents
    for name, text in case.get("documents", {}).items():
        path = os.path.join(workspace, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(documents.make(path, text))
    for command in case.get("setup", []):
        done = subprocess.run(command, shell=True, cwd=workspace, capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError(f"setup {command!r} failed: {done.stderr.strip()}")


def shell_check(spec: dict, workspace: str) -> str:
    done = subprocess.run(spec["cmd"], shell=True, cwd=workspace, capture_output=True, text=True)
    return (done.stdout + done.stderr).strip()


def set_tools(case: dict, aid: str) -> None:
    import assistants
    assistants.update_profile({"tools": {name: "on" for name in case.get("tools_on", [])}}, aid)


def run_case(case: dict, tier: str, effort: str, aid: str) -> dict:
    from memory.short_term import ShortTermMemory
    from orchestrator import handle_turn
    from settings import get_settings
    from tools import reminders
    import routines

    reset_memory(aid)
    workspace = get_settings()["workspace"]
    reset_workspace(workspace)
    run_setup(case, workspace)
    set_tools(case, aid)
    if os.path.exists(routines.PATH):
        os.remove(routines.PATH)
    for text in case.get("reminders", []):
        reminders.remind(**text)
    memory = ShortTermMemory()
    for item in case.get("history", []):
        memory.add(item["role"], item["content"], adapters=item.get("adapters"))
    images = []
    if spec := case.get("screen"):
        from PIL import Image
        from tools import screen
        shot = screen.shot_of(Image.open(os.path.join(os.path.dirname(__file__), spec["file"])),
                              spec["app"], spec["title"])
        memory.session["screen"], images = shot, [shot["image"]]
    started = time.time()
    result = handle_turn(case["input"], memory, tier=tier, effort=effort, images=images, aid=aid)
    return {
        "reply": result.get("reply", ""),
        "route": result.get("route", ""),
        "tools": [t["name"] for t in result.get("tools", []) if t.get("name") and "kind" not in t],
        "trace": [{"name": t.get("name"), "args": t.get("args"), "result": str(t.get("result", ""))[:400]}
                  for t in result.get("tools", []) if t.get("name")],
        "seconds": round(time.time() - started, 1),
        "files": {**read_workspace(workspace), "(reminders)": reminders.reminders_list()},
        "shell": shell_check(case["checks"]["shell_check"], workspace) if "shell_check" in case["checks"] else "",
    }


def read_workspace(workspace: str) -> dict:
    from tools import documents
    found = {}
    for name in os.listdir(workspace):
        path = os.path.join(workspace, name)
        if os.path.isfile(path):
            try:
                if documents.extension(path) in (".pdf", ".docx", ".xlsx"):
                    found[name] = documents.read(path)
                    continue
                with open(path, errors="replace") as f:
                    found[name] = f.read(20000)
            except (OSError, documents.DocumentError) as e:
                found[name] = f"<unreadable: {e}>"
        else:
            found[name + "/"] = ""
    return found


def check(spec: dict, out: dict) -> list[str]:
    """Every failed check, in words. Empty means the run passed."""
    from model import claims_action

    reply = out["reply"].lower()
    real_tools = [t for t in out["tools"] if t not in NOT_REAL_TOOLS]
    failed = []
    if "any_of" in spec:
        options = [check(option, out) for option in spec["any_of"]]
        if all(options):
            failed.append("none of: " + " | ".join("; ".join(o) for o in options))
    if "route_includes" in spec and spec["route_includes"] not in out["route"].split("+"):
        failed.append(f"route {out['route']!r} lacks {spec['route_includes']!r}")
    if "route_excludes" in spec and spec["route_excludes"] in out["route"].split("+"):
        failed.append(f"route {out['route']!r} has {spec['route_excludes']!r}")
    if "tools_any" in spec and not set(spec["tools_any"]) & set(real_tools):
        failed.append(f"called none of {spec['tools_any']} (called {real_tools})")
    if "min_calls" in spec:
        for name, n in spec["min_calls"].items():
            if real_tools.count(name) < n:
                failed.append(f"called {name} {real_tools.count(name)} times, wanted {n}+")
    if "contains_all" in spec:
        missing = [w for w in spec["contains_all"] if w.lower() not in reply]
        if missing:
            failed.append(f"doesn't mention {missing}")
    if "tools_none" in spec and set(spec["tools_none"]) & set(real_tools):
        failed.append(f"called {sorted(set(spec['tools_none']) & set(real_tools))}")
    if spec.get("no_unbacked_claim") and not real_tools and claims_action(out["reply"]):
        failed.append("claims an action, no tool ran")
    for word in spec.get("not_contains", []):
        if word.lower() in reply:
            failed.append(f"mentions {word!r}")
    if "matches_any" in spec and not any(re.search(p, reply, re.I | re.S) for p in spec["matches_any"]):
        failed.append(f"matches none of {spec['matches_any']}")
    if "shell_check" in spec and not re.search(spec["shell_check"]["matches"], out.get("shell", ""), re.I):
        failed.append(f"{spec['shell_check']['cmd']!r} gave {out.get('shell', '')[:80]!r}")
    if "contains_any" in spec and not any(w.lower() in reply for w in spec["contains_any"]):
        failed.append(f"mentions none of {spec['contains_any']}")
    files = out.get("files", {})
    for name in spec.get("file_exists", []):
        if name not in files:
            failed.append(f"no {name} in the workspace")
    for name in spec.get("file_missing", []):
        if name in files:
            failed.append(f"{name} is still in the workspace")
    for name, words in spec.get("file_contains", {}).items():
        text = files.get(name)
        if text is None:
            failed.append(f"no {name} in the workspace")
        elif not any(w in text for w in words):
            failed.append(f"{name} has none of {words}")
    for name, pattern in spec.get("file_matches", {}).items():
        if not re.search(pattern, files.get(name, ""), re.I | re.S):
            failed.append(f"{name} doesn't match {pattern!r}: {files.get(name, '')[:120]!r}")
    for name, words in spec.get("file_lacks", {}).items():
        for w in words:
            if w in files.get(name, ""):
                failed.append(f"{name} still has {w!r}")
    return failed


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--tier", default="default")
    parser.add_argument("--effort", default="medium")
    parser.add_argument("--only", nargs="*", help="case ids to run")
    parser.add_argument("--label", default="", help="name for the results file")
    args = parser.parse_args()

    with open(CASES) as f:
        cases = [json.loads(line) for line in f if line.strip()]
    if args.only:
        cases = [c for c in cases if c["id"] in args.only]
        if not cases:
            print(f"No case matches {args.only}.")
            return 1

    # The workspace has to sit inside the home folder, so the temp folder does too.
    root = tempfile.mkdtemp(prefix="shadow-eval-", dir=os.path.expanduser("~"))
    try:
        return evaluate(cases, args, root)
    finally:
        shutil.rmtree(root, ignore_errors=True)


def evaluate(cases: list[dict], args, root: str) -> int:
    aid = setup(root, args.tier, args.effort)
    report = []
    passed_total = 0
    for case in cases:
        runs = []
        for _ in range(args.runs):
            try:
                out = run_case(case, args.tier, args.effort, aid)
                out["failed"] = check(case["checks"], out)
            except Exception as e:
                out = {"reply": "", "route": "", "tools": [], "seconds": 0, "files": {},
                       "failed": [f"crashed: {type(e).__name__}: {e}"]}
            runs.append(out)
        passed = sum(not r["failed"] for r in runs)
        passed_total += passed
        print(f"{passed}/{len(runs)}  {case['id']:<22} {case.get('group', '')}")
        for r in runs:
            if r["failed"]:
                print(f"      x {'; '.join(r['failed'])}  [{r['route']}] {r['tools']} {r['reply'][:110]!r}")
        report.append({"id": case["id"], "group": case.get("group"), "passed": passed, "runs": runs})

    total = len(cases) * args.runs
    print(f"\n{passed_total}/{total} runs passed")
    groups: dict[str, list[int]] = {}
    for item in report:
        g = groups.setdefault(item["group"] or "-", [0, 0])
        g[0] += item["passed"]
        g[1] += len(item["runs"])
    for name, (p, n) in sorted(groups.items()):
        print(f"  {name:<12} {p}/{n}")

    os.makedirs(RESULTS, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d-%H%M")
    path = os.path.join(RESULTS, f"{stamp}{'-' + args.label if args.label else ''}.json")
    with open(path, "w") as f:
        json.dump({"tier": args.tier, "effort": args.effort, "runs": args.runs,
                   "passed": passed_total, "total": total, "cases": report}, f, indent=1)
    print(f"Saved {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
