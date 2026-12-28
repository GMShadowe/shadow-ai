import io
import os
import subprocess
import sys

import auth

HOST = "127.0.0.1:8765"


def window(**extra):
    return {"host": HOST, "sec-fetch-site": "same-origin", "cookie": f"other=1; {auth.COOKIE}={auth.token()}", **extra}


def test_the_apps_window_is_let_in_by_its_cookie():
    assert auth.check("GET", "/conversations", window()) is None
    assert auth.check("POST", "/chat", window(origin=f"http://{HOST}")) is None


def test_the_cookie_does_not_let_another_page_in():
    assert auth.check("POST", "/chat", window(**{"sec-fetch-site": "same-site"}))[0] == 403
    assert auth.check("POST", "/chat", window(origin="http://127.0.0.1:3000"))[0] == 403


def test_a_wrong_cookie_is_refused():
    assert auth.check("GET", "/memory", window(cookie=f"{auth.COOKIE}=nope"))[0] == 401
    assert auth.check("GET", "/memory", window(cookie=f"{auth.COOKIE}=é"))[0] == 401


RUN = """
import os, sys
sys.path[:0] = [{brain!r}, {tests!r}]
import paths, auth, settings, assistants
from tools import files
from memory import past_chats
past_chats.index_quietly = lambda aid: None
assert all(p.startswith({data!r}) for p in (paths.DATA, auth.TOKEN_PATH, settings.SETTINGS_PATH, assistants.ASSISTANTS_DIR, files.BACKUP_DIR))
settings.update_settings({{"router": "keywords"}})
import server
from fastapi.testclient import TestClient
with TestClient(server.app, base_url="http://{host}") as c:
    assert c.get("/").status_code == 401
    assert c.get("/api/status").status_code == 401
    c.cookies.set(auth.COOKIE, auth.token())
    page = c.get("/")
    assert page.text == "the page" and "default-src 'self'" in page.headers["content-security-policy"]
    assert page.headers["cache-control"] == "no-cache"
    assert "immutable" in c.get("/assets/a.js").headers["cache-control"]
    assert c.get("/api/settings").json() == c.get("/settings").json()
    assert c.get("/../auth_token").status_code == 404
print("fine")
"""


def test_the_brain_serves_the_page_and_keeps_its_data_where_the_app_says(tmp_path):
    ui, data = tmp_path / "ui", tmp_path / "data"
    (ui / "assets").mkdir(parents=True)
    (ui / "index.html").write_text("the page")
    (ui / "assets" / "a.js").write_text("1")
    tests = os.path.dirname(os.path.abspath(__file__))
    code = RUN.format(brain=os.path.dirname(tests), tests=tests, data=str(data), host=HOST)
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                          env={**os.environ, "SHADOW_UI": str(ui), "SHADOW_DATA": str(data), "OLLAMA_HOST": "127.0.0.1:1"})
    assert done.stdout.strip().endswith("fine"), done.stderr


def test_the_brain_stops_when_the_app_goes_away(monkeypatch):
    import desktop

    class Stdin:
        buffer = io.BytesIO(b"")

    class Server:
        should_exit = False

    monkeypatch.setattr(sys, "stdin", Stdin)
    server = Server()
    desktop.stop_with_the_app(server)
    assert server.should_exit
