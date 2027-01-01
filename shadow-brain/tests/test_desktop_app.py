import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request

import pytest

import auth
import safety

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
    assert c.get("/api/settings").json()["settings"] == c.get("/settings").json()["settings"]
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


def test_the_brain_starts_with_its_stdin_held_open_and_ends_when_it_closes(tmp_path):
    """As the app runs it, in a process of its own."""
    data = tmp_path / "data"
    data.mkdir(exist_ok=True)
    (data / "settings.json").write_text(json.dumps({"router": "keywords"}))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    log = tmp_path / "brain.log"
    with open(log, "wb") as out:
        brain = subprocess.Popen([sys.executable, "desktop.py"], cwd=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                 stdin=subprocess.PIPE, stdout=out, stderr=out,
                                 env={**os.environ, "SHADOW_DATA": str(data), "SHADOW_PORT": str(port), "OLLAMA_HOST": "127.0.0.1:1",
                                      "PYTHONUNBUFFERED": "1"})
    try:
        for _ in range(240):
            try:
                up = urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2).status == 200
                break
            except OSError:
                up = False
                time.sleep(0.25)
        assert up, log.read_text(errors="replace")
        brain.stdin.close()
        assert brain.wait(timeout=10) == 0, log.read_text(errors="replace")
    finally:
        if brain.poll() is None:
            brain.kill()
            brain.wait()


class Stdin:
    buffer = io.BytesIO(b"")


def test_the_brain_stops_its_replies_when_the_app_goes_away(client, monkeypatch):
    import desktop
    import server as brain

    class Server:
        should_exit, started = False, True

    stop = threading.Event()
    monkeypatch.setitem(brain._stops, "a chat", (stop, brain._Partial()))
    monkeypatch.setattr(sys, "stdin", Stdin)
    server = Server()
    desktop.stop_with_the_app(server)
    assert server.should_exit and stop.is_set()


def test_a_reply_cut_off_by_quitting_is_kept_and_is_no_error(client, monkeypatch):
    import server as brain

    def turn(*args, **kwargs):
        yield {"type": "token", "text": "Half an"}
        brain.stop_turns()
        raise ConnectionError("the model was cut off")

    monkeypatch.setattr(brain, "stream_turn", turn)
    client.post("/chat/stream", json={"conversation_id": "c", "message": "hi"})
    last = client.get("/conversations/c").json()["messages"][-1]
    assert (last["role"], last["content"]) == ("assistant", "Half an")
    assert brain.turns_ended(1)


def test_quitting_gives_back_only_the_models_shadow_loaded(monkeypatch):
    import ollama

    import providers

    class Model:
        def __init__(self, model):
            self.model = model

    unloaded = []

    class Client:
        def __init__(self, timeout):
            pass

        def ps(self):
            return type("Listing", (), {"models": [Model("qwen3.5:4b"), Model("someone-elses:7b")]})

        def generate(self, model, keep_alive):
            unloaded.append((model, keep_alive))

    monkeypatch.setattr(ollama, "Client", Client)
    monkeypatch.setattr(providers, "_closing", False)
    monkeypatch.setattr(providers, "_used", {"qwen3.5:4b"})
    providers.let_go()
    assert unloaded == [("qwen3.5:4b", 0)]
    with pytest.raises(safety.Unsafe):
        providers.make_room("qwen3.5:4b")


def test_a_fault_in_shadow_is_said_in_words(client, monkeypatch):
    import errors
    import server as brain
    assert "itself broke" in errors.explain(KeyError("content"))["message"]
    assert errors.explain(RuntimeError("the disk is full"))["message"] == "the disk is full"
    assert errors.explain(RuntimeError())["message"]

    from fastapi.testclient import TestClient
    monkeypatch.setattr(brain.long_term, "all_memories", lambda: {}["x"])
    calm = TestClient(brain.app, base_url="http://" + HOST, headers=dict(client.headers), raise_server_exceptions=False)
    answer = calm.get("/memory")
    assert answer.status_code == 500 and "KeyError" in answer.json()["detail"]
