import os
import sys

import pytest

BRAIN = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BRAIN not in sys.path:
    sys.path.insert(0, BRAIN)


class NoOllama:
    """What the user's Ollama has loaded must not decide a test."""

    def ps(self):
        class Listing:
            models = []
        return Listing

    def __getattr__(self, name):
        raise ConnectionError("tests don't reach the real Ollama; stub the call")


def pytest_collection_finish(session):
    # Importing server touches the real data folder before the redirects run.
    if "server" in sys.modules:
        raise pytest.UsageError("A test module imports server at the top level. Import it inside "
                                "the test, or use the client fixture, so it sees the test data folder.")


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    from tests.helpers import redirect_data

    monkeypatch.setenv("HOME", str(tmp_path.parent))
    monkeypatch.setenv("USERPROFILE", str(tmp_path.parent))
    data = tmp_path / "data"
    data.mkdir()
    redirect_data(str(data), monkeypatch.setattr)
    import settings
    settings.update_settings({"router": "keywords"})
    # Cool mode follows the machine when unset; the tests mustn't.
    import cool
    monkeypatch.setattr(cool, "_default", False)
    import providers
    monkeypatch.setattr(providers, "_ram_gb", 32)
    monkeypatch.setattr(providers, "_ollama_client", NoOllama())
    # Whether this machine is hot, full or small mustn't decide a test either.
    import safety
    monkeypatch.delenv("OLLAMA_HOST", raising=False)
    monkeypatch.setattr(safety, "_machine", lambda: {"os": "macOS 26", "machine": "arm64", "ram_total_gb": 38.7, "gpu": None})
    monkeypatch.setattr(safety, "_memory_critical", lambda: False)
    monkeypatch.setattr(safety, "_heat_level", lambda: 0)
    monkeypatch.setattr(safety, "_model_processes", lambda: {})
    # The embedder runs in the user's Ollama; a test that needs it stubs it.
    from memory import long_term
    monkeypatch.setattr(long_term, "_embed", lambda text: None)
    # A summary timer firing mid-suite would call a real model.
    from memory import recent
    monkeypatch.setattr(recent, "QUIET_SECONDS", 3600)
    # The real Calendar app holds the user's own events. A test that wants
    # it turns it on and stubs what it answers.
    from connectors import calendar_app

    def no_calendar_app(*args, **kwargs):
        raise AssertionError("a test reached the real Calendar app")

    monkeypatch.setattr(calendar_app, "available", lambda: False)
    monkeypatch.setattr(calendar_app, "_run", no_calendar_app)
    from tools import mac_calendar
    monkeypatch.setattr(mac_calendar, "_run", no_calendar_app)
    import routines
    import selection

    def no_mac_services(*args, **kwargs):
        raise AssertionError("a test reached the real Services menu")

    monkeypatch.setattr(selection, "_run", no_mac_services)
    monkeypatch.setattr(routines, "_notify", lambda name: None)
    from tools import screen

    def no_screen(*args, **kwargs):
        raise AssertionError("a test reached the real screen")

    monkeypatch.setattr(screen, "_windows", no_screen)
    monkeypatch.setattr(screen, "_grab", no_screen)
    # A test that stubs the route mustn't load the real Laya for the kind.
    from router import laya_router
    monkeypatch.setattr(laya_router, "predict_kind", lambda text, previous=None: {"ordinary": 1.0})
    monkeypatch.setattr(laya_router, "predict_comfort", lambda text, previous=None: 1.0)
    from tools import undo_copy
    bin_dir = tmp_path / "Trash"
    bin_dir.mkdir()
    monkeypatch.setattr(undo_copy, "trash", lambda full: os.rename(full, bin_dir / os.path.basename(full)))
    return data


@pytest.fixture
def client(data_dir):
    from fastapi.testclient import TestClient

    import auth
    import server

    saved_token = auth._cached
    auth._cached = None
    server.sessions.clear()
    import storage
    from memory import long_term
    storage.init()
    long_term.init()
    with TestClient(server.app, base_url="http://127.0.0.1:8765",
                    headers={auth.HEADER: auth.token()}) as c:
        yield c
    auth._cached = saved_token
    server.sessions.clear()
