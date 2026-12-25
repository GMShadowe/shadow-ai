"""Public benchmarks, on Shadow as it ships and on the bare model under it.

    .venv/bin/python evals/public.py --n 100

Both get the same questions, once each, with the same words. Offline mode is on,
so Shadow can't look an answer up. A sample, not the full sets: with 100
questions a score is good to about 10 points either way. Questions are cached in
evals/results/bench-data; written code runs without network or file writes."""
import argparse
import gzip
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from datetime import datetime

import run
from run import RESULTS

CACHE = os.path.join(RESULTS, "bench-data")
GSM8K = "https://raw.githubusercontent.com/openai/grade-school-math/master/grade_school_math/data/test.jsonl"
HUMANEVAL = "https://github.com/openai/human-eval/raw/master/data/HumanEval.jsonl.gz"
MMLU_ROWS = ("https://datasets-server.huggingface.co/rows?dataset=TIGER-Lab/MMLU-Pro&config=default&split=test"
             "&offset={at}&length=1")
MMLU_SIZE = 12032
SANDBOX = "(version 1)(allow default)(deny network*)(deny file-write*)"


def cached(name: str, url: str) -> str:
    path = os.path.join(CACHE, name)
    if not os.path.exists(path):
        os.makedirs(CACHE, exist_ok=True)
        with urllib.request.urlopen(url, timeout=60) as r:
            data = r.read()
        with open(path, "wb") as f:
            f.write(data)
    return path


def gsm8k(n: int) -> list[dict]:
    with open(cached("gsm8k.jsonl", GSM8K), encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    return [{"ask": f"{r['question']}\n\nWork it out step by step, then end with a line like: Answer: 42",
             "want": r["answer"].split("####")[1].strip().replace(",", "")}
            for r in random.Random(1).sample(rows, n)]


def mmlu_pro(n: int) -> list[dict]:
    out = []
    for i in range(n):
        at = i * MMLU_SIZE // n
        with open(cached(f"mmlu-{at}.json", MMLU_ROWS.format(at=at)), encoding="utf-8") as f:
            row = json.load(f)["rows"][0]["row"]
        options = "\n".join(f"{chr(65 + j)}. {o}" for j, o in enumerate(row["options"]))
        out.append({"ask": f"{row['question']}\n\n{options}\n\nThink it through step by step, then end with a line "
                           "like: Answer: C", "want": row["answer"], "category": row["category"]})
    return out


def humaneval(n: int) -> list[dict]:
    with gzip.open(cached("humaneval.jsonl.gz", HUMANEVAL), "rt", encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    return [{"ask": "Complete this Python function. Reply with the whole function in one Python code block.\n\n"
                    f"```python\n{r['prompt']}```", "want": r} for r in random.Random(1).sample(rows, n)]


def number_right(reply: str, want: str) -> bool:
    said = re.findall(r"answer\W*?\s*(-?[$€£]?-?\d[\d,]*(?:\.\d+)?)", reply, re.I) or re.findall(r"-?\d[\d,]*(?:\.\d+)?", reply)
    return bool(said) and abs(float(re.sub(r"[^\d.\-]", "", said[-1])) - float(want)) < 1e-6


def letter_right(reply: str, want: str) -> bool:
    said = re.findall(r"answer\W*(?:is\W*)?(?:\\?(?:text|boxed)?\W*)?([A-J])\b", reply, re.I)
    return bool(said) and said[-1].upper() == want


def code_right(reply: str, want: dict, written: str = "") -> bool:
    blocks = [b for b in re.findall(r"```(?:python|py)?\s*\n(.*?)```", reply, re.S | re.I) if f"def {want['entry_point']}" in b]
    code = blocks[-1] if blocks else written or reply
    program = f"{want['prompt']}\n    pass\n\n{code}\n\n{want['test']}\n\ncheck({want['entry_point']})\n"
    command = [sys.executable, "-I", "-c", program]
    if sys.platform == "darwin":
        command = ["sandbox-exec", "-p", SANDBOX, *command]
    try:
        return subprocess.run(command, capture_output=True, timeout=20, cwd=tempfile.gettempdir()).returncode == 0
    except subprocess.TimeoutExpired:
        return False


SETS = {"gsm8k": (gsm8k, number_right), "mmlu-pro": (mmlu_pro, letter_right), "humaneval": (humaneval, code_right)}


def ask_bare(question: str, tier: str) -> dict:
    import config
    import providers
    done = providers.ollama_chat(config.load_tier_config(tier)["base_model"], [{"role": "user", "content": question}])
    return {"reply": done.message.content or "", "tools": [], "route": ""}


def ask_shadow(question: str, tier: str, aid: str, workspace: str) -> dict:
    from memory.short_term import ShortTermMemory
    from orchestrator import handle_turn
    for name in os.listdir(workspace):
        path = os.path.join(workspace, name)
        shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    done = handle_turn(question, ShortTermMemory(), tier=tier, effort="medium", aid=aid)
    written = ""
    for name in sorted(os.listdir(workspace)):
        if name.endswith(".py"):
            with open(os.path.join(workspace, name), encoding="utf-8", errors="replace") as f:
                written += f.read() + "\n"
    return {"reply": done.get("reply", ""), "route": done.get("route", ""), "written": written,
            "tools": [t["name"] for t in done.get("tools", []) if t.get("name") and "kind" not in t]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--n", type=int, default=100)
    parser.add_argument("--sets", nargs="*", default=list(SETS), choices=list(SETS))
    parser.add_argument("--who", nargs="*", default=["bare", "shadow"], choices=["bare", "shadow"])
    parser.add_argument("--tier", default="default")
    args = parser.parse_args()
    questions = {name: SETS[name][0](args.n) for name in args.sets}

    root = tempfile.mkdtemp(prefix="shadow-eval-", dir=os.path.expanduser("~"))
    rows = []
    try:
        aid = run.setup(root, args.tier, "medium")
        import assistants
        import settings
        assistants.update_profile({"location": "", "tone": "friendly"}, aid)
        settings.update_settings({"offline": True})
        workspace = settings.get_settings()["workspace"]
        for name in args.sets:
            for who in args.who:
                right = 0
                for i, q in enumerate(questions[name]):
                    started = time.time()
                    try:
                        out = ask_bare(q["ask"], args.tier) if who == "bare" else ask_shadow(q["ask"], args.tier, aid, workspace)
                        extra = (out.get("written", ""),) if name == "humaneval" else ()
                        ok = SETS[name][1](out["reply"], q["want"], *extra)
                    except Exception as e:
                        out, ok = {"reply": "", "error": f"{type(e).__name__}: {e}"}, False
                    right += ok
                    want = q["want"]["task_id"] if name == "humaneval" else q["want"]
                    rows.append({"set": name, "who": who, "i": i, "right": ok, "want": want, "category": q.get("category"),
                                 "seconds": round(time.time() - started, 1), **out})
                    print(f"[{name} {who}] {i + 1}/{args.n} {right} right" + (f"  {out['error']}" if "error" in out else ""),
                          flush=True)
    finally:
        shutil.rmtree(root, ignore_errors=True)
        path = os.path.join(RESULTS, f"{datetime.now():%Y-%m-%d-%H%M}-public.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"tier": args.tier, "n": args.n, "rows": rows}, f, indent=1)
    for name in args.sets:
        for who in args.who:
            mine = [r for r in rows if r["set"] == name and r["who"] == who]
            print(f"SCORE {name:<10} {who:<7} {sum(r['right'] for r in mine)}/{len(mine)}  "
                  f"{sum(r['seconds'] for r in mine) / max(1, len(mine)):.1f}s each, "
                  f"{sum('error' in r for r in mine)} errors")
    print(f"Saved {path}")


if __name__ == "__main__":
    main()
