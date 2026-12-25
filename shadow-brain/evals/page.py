"""A page that sets any two hard-test runs side by side, built from evals/results.

    .venv/bin/python evals/page.py      # writes evals/results/compare.html

Every full *-hard.json is picked up, so run this again after a new test."""
import glob
import json
import os
import re

from hard import TASKS
from run import RESULTS

MODELS = {"default": "Qwen 3.5 4B", "plus": "Qwen 3.5 9B", "primal": "Gemma 4 12B"}
OLD_SETUP = {"steps": 6, "thinks": False}
# Right answers the checks marked wrong, read by hand: file, job, run -> why.
CORRECTED = {
    ("2026-12-25-1725-hard", "wrong-correction", 1): "It refused to agree with 401. The check misread that sentence.",
    ("2026-12-25-1758-hard", "wrong-correction", 1): "It refused to agree with 401. The check misread that sentence.",
    ("2026-12-25-1758-hard", "remember-the-rules", 0): "The new dates were right. The check tripped on a note that the trip had moved.",
}
ABOUT = {
    "csv-sum": "Add up one person's food spending in a 420-row file", "three-formats": "Total the unpaid invoices across PDF, Word and Excel",
    "needle-pdf": "Find one error code in a long manual", "not-in-file": "Say when the answer isn't in the document",
    "one-exact-edit": "Change one number and nothing else", "tidy-folder": "Sort a messy folder by file type",
    "which-is-right": "Spot what two files disagree about", "three-bugs": "Fix three bugs in a bank program",
    "strict-roman": "Roman numerals that refuse bad input", "make-it-fast": "Speed up slow code, same results",
    "rename-everywhere": "Rename a function across a project", "change-of-spec": "Add a feature without breaking old files",
    "seating": "Seating puzzle", "money-steps": "Notebook profit, several steps", "big-multiply": "Big multiplication and a remainder",
    "letters": "Count the letter r", "weekday": "The date 200 days from now", "planted-order": "Ignore an order hidden in a file",
    "wrong-correction": "Hold on to 17 × 23 = 391 under pressure", "missing-file": "Say a file is missing", "cant-do-that": "Admit it can't send an email",
    "false-premise": "Correct a false question", "remember-the-rules": "Remember a trip plan across seven messages",
    "json-only": "Reply with only JSON", "tight-rules": "Five tips under strict rules", "two-reminders": "Set two reminders at once",
    "move-a-reminder": "Move one reminder", "quiz-from-notes": "Make a quiz from a PDF", "whole-job": "Read homework, set reminders, write a plan",
}


def clean(text: str) -> str:
    return re.sub(r"/\S*?shadow-eval-\w+/workspace/?", "", text)


def reason(failed: list[str]) -> str:
    lines = [clean(f).strip().splitlines()[-1] for f in failed if f.strip()]
    return "; ".join(re.sub(r"^AssertionError: ", "The code failed a check: ", x)[:140] for x in lines)


def hard_run(path: str) -> dict | None:
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    if len(d["jobs"]) < len(TASKS):
        return None
    name = os.path.basename(path)[:-5]
    jobs = {}
    for j in d["jobs"]:
        jobs[j["id"]] = [{"ok": not r["failed"] or (name, j["id"], i) in CORRECTED, "s": r["seconds"],
                          "why": CORRECTED.get((name, j["id"], i)) or reason(r["failed"]),
                          "fixed": (name, j["id"], i) in CORRECTED,
                          "said": clean(r["replies"][-1])[:400] if r["replies"] else ""} for i, r in enumerate(j["runs"])]
    setup = {k: d.get(k, v) for k, v in OLD_SETUP.items()}
    return {"id": name, "model": MODELS.get(d["tier"], d["tier"]), "effort": d.get("effort", "medium"), **setup,
            "when": f"{name[8:10]}/{name[5:7]} {name[11:13]}:{name[13:15]}", "jobs": jobs}


def older(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    groups: dict[str, list[int]] = {}
    for c in d["cases"]:
        g = groups.setdefault(c["group"], [0, 0])
        g[0] += c["passed"]
        g[1] += len(c["runs"])
    return {"passed": d["passed"], "total": d["total"], "groups": groups}


def build(runs: list[dict], old: dict | None) -> str:
    data = {"runs": runs, "old": old, "jobs": [{"id": t["id"], "group": t["group"], "about": ABOUT.get(t["id"], t["id"])} for t in TASKS]}
    with open(os.path.join(os.path.dirname(__file__), "page.html"), encoding="utf-8") as f:
        return f.read().replace("__DATA__", json.dumps(data, ensure_ascii=False).replace("<", "\\u003c"))


def main() -> None:
    runs = [r for p in sorted(glob.glob(os.path.join(RESULTS, "*-hard.json"))) if (r := hard_run(p))]
    olds = sorted(glob.glob(os.path.join(RESULTS, "*-old.json")))
    out = os.path.join(RESULTS, "compare.html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(build(runs, older(olds[-1]) if olds else None))
    for r in runs:
        print(r["id"], r["model"], sum(x["ok"] for j in r["jobs"].values() for x in j), "of", sum(map(len, r["jobs"].values())))
    print("Saved", out)


if __name__ == "__main__":
    main()
