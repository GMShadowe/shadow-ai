"""Run by the Ask Shadow Service with the selected text on stdin: hands it to
the brain and opens Shadow on it. Standard library only."""
import http.client
import json
import os
import subprocess
import sys

TOKEN_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "auth_token")
PORT = 8765


def say(message: str) -> None:
    script = 'on run argv\ndisplay notification (item 1 of argv) with title "Shadow"\nend run'
    subprocess.run(["/usr/bin/osascript", "-e", script, message], capture_output=True, timeout=10)


def send(text: str, token: str) -> str:
    conn = http.client.HTTPConnection("127.0.0.1", PORT, timeout=10)
    try:
        conn.request("POST", "/selection", json.dumps({"text": text}),
                     {"Content-Type": "application/json", "x-shadow-token": token})
        res = conn.getresponse()
        body = json.loads(res.read())
    finally:
        conn.close()
    if res.status != 200:
        raise ValueError(body.get("detail") or f"Shadow answered {res.status}.")
    return body["url"]


def main() -> int:
    global TOKEN_PATH, PORT
    if len(sys.argv) > 2:
        TOKEN_PATH, PORT = sys.argv[1], int(sys.argv[2])
    text = sys.stdin.buffer.read().decode("utf-8", errors="replace")
    try:
        with open(TOKEN_PATH, "r", encoding="utf-8") as f:
            token = f.read().strip()
        subprocess.run(["/usr/bin/open", send(text, token)], check=True, timeout=10)
    except (OSError, http.client.HTTPException):
        say("Shadow isn't running. Start it, then try again.")
        return 1
    except (ValueError, subprocess.SubprocessError) as e:
        say(f"Couldn't ask about that: {e}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
