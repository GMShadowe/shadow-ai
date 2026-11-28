"""Commands the user said to always allow, by their first word or two.

"Always allow" on a run_command card used to switch the whole tool on. Now it
can name one kind of command instead: allowing "npm test" lets "npm test
--watch" run without a card, but not "npm publish", and never anything joined
on with ; && | or redirected, because the shell would run that part too.

Some commands never get a rule. An interpreter or shell would run whatever
file or text it is given - and the model writes the files - so allowing
"python3" or "bash" would allow everything. The same goes for commands that
delete, change permissions, escalate, reach the network or run a package
fetched on the spot.
"""

import re
import shlex

from tools.read_only import SHELL_SYNTAX

MAX_RULES = 50
NEVER = {
    "sh", "bash", "zsh", "fish", "dash", "ksh", "csh", "tcsh", "python", "python2", "python3", "node", "deno",
    "ruby", "perl", "php", "lua", "osascript", "pwsh", "powershell", "cmd", "sudo", "su", "doas", "env", "xargs",
    "eval", "exec", "source", "nohup", "time", "watch", "rm", "rmdir", "dd", "mkfs", "shred", "chmod", "chown",
    "chgrp", "curl", "wget", "ssh", "scp", "sftp", "rsync", "nc", "ncat", "telnet", "ftp", "kill", "killall",
    "pkill", "shutdown", "reboot", "halt", "launchctl", "crontab", "open", "npx", "pnpx", "bunx", "uvx",
}
# The second word of these runs a package or script, so it needs a third word.
RUNNERS = {("npm", "run"), ("pnpm", "run"), ("yarn", "run"), ("bun", "run"), ("npm", "exec"),
           ("pnpm", "dlx"), ("pnpm", "exec"), ("yarn", "dlx"), ("uv", "run"), ("poetry", "run"),
           ("pipenv", "run"), ("cargo", "run"), ("go", "run"), ("make", "-f")}
NEVER_PAIRS = {("npm", "exec"), ("pnpm", "dlx"), ("pnpm", "exec"), ("yarn", "dlx"), ("git", "config"),
               ("git", "-c"), ("brew", "uninstall"), ("pip", "uninstall"), ("pip3", "uninstall"),
               ("npm", "uninstall"), ("npm", "publish"), ("git", "push")}
# Tools made of subcommands: a rule for one of them always names the
# subcommand, so allowing "git status" can never become allowing "git".
MULTI = {"git", "npm", "pnpm", "yarn", "bun", "cargo", "go", "pip", "pip3", "uv", "poetry", "pipenv", "docker",
         "podman", "kubectl", "brew", "apt", "gh", "rustup", "dotnet", "gradle", "mvn", "swift", "flutter"}
SUBCOMMAND = re.compile(r"^[a-z][a-z0-9_:\-]*$")


def _words(command: str) -> list[str] | None:
    text = str(command or "").strip()
    if not text or SHELL_SYNTAX.search(text):
        return None
    try:
        words = shlex.split(text)
    except ValueError:
        return None
    return words or None


def rule_for(command: str) -> str | None:
    """The rule "Always allow" would save for this command, or None when no
    rule is safe to offer for it."""
    words = _words(command)
    if not words or "/" in words[0] or words[0] in NEVER:
        return None
    take = 1
    if words[0] in MULTI and (len(words) < 2 or not SUBCOMMAND.match(words[1])):
        return None
    if len(words) > 1 and SUBCOMMAND.match(words[1]):
        take = 2
        if tuple(words[:2]) in NEVER_PAIRS:
            return None
        if tuple(words[:2]) in RUNNERS:
            if len(words) < 3 or not SUBCOMMAND.match(words[2]):
                return None
            take = 3
    return " ".join(words[:take])


def allowed(command: str, rules: list[str] | None) -> bool:
    """Whether a saved rule covers this command: its words start with the
    rule's words, and nothing in it hands extra work to the shell."""
    words = _words(command)
    if not words or not rules:
        return False
    for rule in rules:
        parts = str(rule).split()
        if parts and words[:len(parts)] == parts and rule_for(" ".join(words)) is not None:
            if rule_for(" ".join(words[:len(parts)])) == rule:
                return True
    return False


def add(rules: list[str] | None, rule: str) -> list[str]:
    current = [r for r in (rules or []) if isinstance(r, str)]
    if rule in current:
        return current
    return (current + [rule])[-MAX_RULES:]
