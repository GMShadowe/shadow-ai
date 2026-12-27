"""Code Shadow wrote gets run before Shadow says it's done.

On the hard test the 4B handed over broken code in half its coding jobs without
running it, and in others ran a file that only defines things, which prints
nothing and proves nothing. What counts here is what the commands really did,
never the model's word for it."""

import os
import re
import warnings

from changes import each

RUNNABLE = {".py", ".js", ".mjs", ".cjs", ".ts", ".sh", ".rb", ".go", ".rs", ".c", ".cpp", ".java", ".php", ".pl", ".swift"}
RUNS_CODE = re.compile(
    r"(?:^|[\s;&|/])(?:python[\d.]*|pytest|node|npm|npx|yarn|pnpm|deno|bun|tsx|ts-node|ruby|go|cargo|make|"
    r"java|php|perl|swift|bash|sh|zsh|uv|curl)\b|(?:^|[\s;&|])\./\S")
ONLY_PARSES = re.compile(r"\bpy_compile\b|\bcompileall\b|\bnode\s+(?:--check|-c)\b|\b(?:bash|sh|zsh)\s+-n\b|--version\b")
EXIT_RE = re.compile(r"\[exit code (-?\d+)\]")

HOW = (
    " Go back over what the user asked for and check each part with run_command, including any bad or unusual input "
    "they mentioned, with a short script that prints the results or fails loudly. Fix what's wrong and run it again. "
    "If the user said not to run it, or it can't be run here, tell them plainly that it's untested."
)
NUDGES = {
    "untested": "You wrote or changed code ({files}) and haven't run it, so you don't know that it works." + HOW,
    "silent": ("The code you wrote ({files}) ran but printed nothing, which only shows that it loads." + HOW),
    "failed": ("The last time you ran the code ({files}), it failed. Read that error, fix the cause and run it again. If you "
               "can't fix it, tell the user plainly that it doesn't work yet and what the error is."),
}
SEEN = {
    "untested": "The code hadn't been run yet. Asked the model to test it.",
    "silent": "The code ran but printed nothing. Asked the model to test what it does.",
    "failed": "The last run failed. Asked the model to fix it.",
}


class SelfCheck:
    def __init__(self):
        self.files: list[str] = []
        self.state: str | None = None
        self.asked: set[str] = set()
        self.refused = False

    def saw(self, name: str, args: dict, result: str) -> None:
        code = [] if name == "run_command" else [c["args"]["path"] for c in each({"name": name, "args": args, "result": result})
                if wrote_code(c["name"], c["args"], c["result"])]
        for path in code:
            file = os.path.basename(str(path))
            if file not in self.files:
                self.files.append(file)
        if code:
            self.state = "untested"
        elif name == "run_command" and self.files and tests_code(str(args.get("command", ""))):
            self.state = outcome(result)

    def due(self) -> str | None:
        """What still needs checking, once each: a model that can't fix its
        code has to be able to say so."""
        if self.refused or self.state is None or self.state in self.asked:
            return None
        self.asked.add(self.state)
        return self.state

    def nudge(self, state: str) -> str:
        return NUDGES[state].format(files=", ".join(self.files[-5:]))


def wrote_code(name: str, args: dict, result: str) -> bool:
    return (name in {"write_file", "edit_file"} and result.startswith(("Wrote ", "Edited "))
            and os.path.splitext(str(args.get("path", "")))[1].lower() in RUNNABLE)


def tests_code(command: str) -> bool:
    return bool(RUNS_CODE.search(command)) and not ONLY_PARSES.search(command)


def outcome(result: str) -> str | None:
    if result.startswith("Blocked"):
        return "untested"
    codes = EXIT_RE.findall(result)
    if not codes:
        return "failed" if result.startswith("Error") else None
    if codes[-1] != "0":
        return "failed"
    return None if result.split("[exit code", 1)[0].strip() else "silent"


def syntax_note(name: str, args: dict, result: str) -> str:
    """Python that can't even be read is caught as it is written, without running it."""
    if name == "replace_everywhere":
        return "".join(syntax_note(c["name"], c["args"], c["result"]) for c in each({"name": name, "result": result}))
    if not wrote_code(name, args, result) or not str(args["path"]).lower().endswith(".py"):
        return ""
    from tools.files import _safe_path
    try:
        with open(_safe_path(str(args["path"])), encoding="utf-8") as f, warnings.catch_warnings():
            warnings.simplefilter("ignore")
            compile(f.read(), str(args["path"]), "exec", dont_inherit=True)
    except SyntaxError as e:
        return f"\n{args['path']} has a syntax error on line {e.lineno}: {e.msg}. It can't run until that's fixed."
    except (OSError, ValueError, RecursionError, MemoryError) as e:
        print(f"[self-check] couldn't check {args['path']}: {e}")
    return ""
