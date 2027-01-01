"""A page Shadow made is used before it is called done (a calculator said 78 + 5 = 785)."""
import os
import sys

import pytest

import self_check
from config import get_workspace
from tests.helpers import call
from tests.test_self_check import play
from tools import page, state
from tools.registry import call_tool

mac = pytest.mark.skipif(sys.platform != "darwin", reason="uses macOS's own WebKit")
ADDS = """<p id=out>0</p><input placeholder=Item><button onclick="add('7')">7</button><button onclick="add('5')">5</button>
<button onclick="a=out.innerText; out.innerText=''">+</button><button onclick="out.innerText=%s">=</button>
<script>let a=''; const out=document.getElementById('out'); function add(n){ out.innerText=(out.innerText==='0'?'':out.innerText)+n }</script>"""


@pytest.fixture(autouse=True)
def no_page():
    if os.path.exists(os.path.join(get_workspace(), "p.html")):
        os.remove(os.path.join(get_workspace(), "p.html"))


def put(body: str) -> None:
    with open(os.path.join(get_workspace(), "p.html"), "w") as f:
        f.write(body)


def step(reads, labels=()):
    return {"reads": reads, "labels": list(labels)}


@pytest.mark.parametrize("wanted, reads, good", [
    ("83", "78 + | 83", True), ("83", "783", False), ("83", "83.5", False), ("5", "-5", False), ("20810", "20,810", True),
    ("78 + 5", "83", True), ("78 + 5", "78 + 5 | 785", False), ("5 − 7", "−2", True), ("1 / 3", "0.3333333333333333", True), ("78 + 5", "125", False),
    ("7 days", "7 | Days | 20 | Hours", True), ("8 days", "7 | Days", False), ("2026-01-02", "2026-01-02", True), ("Total: 3", "total: 3 items", True), ("-5", "-5", True),
])
def test_see_matches_the_whole_value(wanted, reads, good):
    assert page._shows(wanted, step(reads), []) is good


def test_a_button_that_was_always_there_is_not_a_result():
    assert not page._shows("5", step("0", ["5"]), ["5"])
    assert page._shows("Pause", step("", ["Pause"]), ["Start"])


@pytest.mark.parametrize("path", ["https://example.com", "http://localhost:8765/status", "http://localhost:5173/", "../x.html", "none.html"])
def test_only_the_users_own_pages(path):
    assert call_tool("try_page", {"path": path, "steps": ["see 1"]}).startswith("Error:")


@mac
def test_wrong_sums_are_caught_and_right_ones_pass():
    steps = ["press 7", "press +", "press 5", "press =", "see 12"]
    put(ADDS % "a+out.innerText")
    wrong = call_tool("try_page", {"path": "p.html", "steps": steps})
    assert "see 12: NO, it shows: 75" in wrong and wrong.endswith(page.FAILED)
    put(ADDS % "Number(a)+Number(out.innerText)")
    assert call_tool("try_page", {"path": "p.html", "steps": steps}).endswith(page.PASSED)
    assert call_tool("try_page", {"path": "p.html", "steps": [", ".join(steps)]}).endswith(page.PASSED)


@mac
def test_results_stay_hidden_until_the_model_says_what_it_expects():
    put(ADDS % "a+out.innerText")
    out = call_tool("try_page", {"path": "p.html", "steps": ["press 7", "press +", "press 5", "press ="]})
    assert "75" not in out and out.endswith(page.NOTHING_CHECKED)


@mac
def test_errors_and_missing_buttons_are_reported():
    put("<button onclick='nope()'>Go</button>")
    out = call_tool("try_page", {"path": "p.html", "steps": ["press Go", "press Stop"]})
    assert "nope" in out and "press Stop: NOT FOUND" in out and out.endswith(page.FAILED)


@mac
@pytest.mark.parametrize("script, says", [("let x = ;", "SyntaxError"), ("nope()", "error"),
                                          ("document.body.addEventListener('click', () => gone())", "gone")])
def test_errors_in_scripts_are_reported(script, says):
    put(f"<body><button>Go</button><script>{script}</script></body>")
    out = call_tool("try_page", {"path": "p.html", "steps": ["press Go"]})
    assert says in out.split("Errors in the page:")[1] and out.endswith(page.FAILED)


@mac
def test_a_page_that_never_stops_ends():
    put("<button onclick='while(true){}'>Go</button>")
    assert "stopped responding" in call_tool("try_page", {"path": "p.html", "steps": ["press Go"]})


@mac
def test_offline_mode_holds_for_the_page(monkeypatch):
    from http.server import BaseHTTPRequestHandler, HTTPServer
    from threading import Thread
    asked = []

    class Seen(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.path)
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Seen)
    Thread(target=server.serve_forever, daemon=True).start()
    put(f"<p>hi</p><img src='http://127.0.0.1:{server.server_port}/a.png'>")
    monkeypatch.setattr(page, "offline", lambda: True)
    monkeypatch.setattr(page, "LOCAL", ())
    call_tool("try_page", {"path": "p.html", "steps": ["see hi"]})
    assert asked == []
    monkeypatch.setattr(page, "LOCAL", ("localhost", "127.0.0.1"))
    call_tool("try_page", {"path": "p.html", "steps": ["see hi"]})
    server.shutdown()
    assert asked == ["/a.png"]


PAGE = call("write_file", {"path": "p.html", "content": "<p>1</p>"})
TOOLS = ("write_file", "run_command", "try_page")


@mac
def test_a_page_nobody_used_is_sent_back(monkeypatch):
    good = call("try_page", {"path": "p.html", "steps": ["see 1"]})
    final, checked, _ = play(monkeypatch, PAGE, "Done!", good, "It works.", tools=TOOLS)
    assert final == "It works." and checked == [self_check.SEEN["untested"]]


def test_fetching_the_page_is_not_using_it(monkeypatch):
    curl = call("run_command", {"command": "curl -s http://localhost:8000/p.html"})
    _, checked, _ = play(monkeypatch, PAGE, curl, "Done!", "It is untested.", tools=TOOLS, results=["<p>1</p>\n[exit code 0]"])
    assert checked == [self_check.SEEN["untested"]]


def test_where_pages_cannot_be_tried_nothing_is_asked(monkeypatch):
    assert "try_page" in state.MAC_ONLY_TOOLS
    assert play(monkeypatch, PAGE, "Done!")[1] == []
