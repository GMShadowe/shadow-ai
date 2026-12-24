"""system_info is a snapshot of the computer right now: use, battery, the
busiest apps by name and what Shadow's own models take. App names stay off a
turn whose model sends the conversation out."""
import orchestrator
from memory.short_term import ShortTermMemory
from orchestrator import handle_turn
from tests.helpers import quiet_turn
from tools import desktop

GB = desktop.GB
APPS = {"Opera": [3.0, 3 * GB], "Google Chrome": [40.0, 2 * GB], "ollama": [55.0, 4 * GB], "zed": [0.2, GB // 4]}


def fake_apps(monkeypatch):
    monkeypatch.setattr(desktop, "_apps", lambda psutil: (61.0, {k: list(v) for k, v in APPS.items()}))


def test_the_snapshot_names_the_busiest_apps_and_leaves_idle_ones_out(monkeypatch):
    fake_apps(monkeypatch)
    snapshot = desktop.system_info()
    assert "Most CPU (share of the whole CPU): ollama 55%, Google Chrome 40%, Opera 3%\n" in snapshot
    assert "zed 0%" not in snapshot
    assert "Most memory: ollama 4.0 GB, Opera 3.0 GB, Google Chrome 2.0 GB, zed 0.2 GB" in snapshot
    assert "Ollama, which runs Shadow's models, right now: 55% CPU, 4.0 GB memory" in snapshot
    assert "CPU in use right now: 61%" in snapshot


def test_a_turn_that_sends_the_conversation_out_gets_no_app_names(monkeypatch):
    fake_apps(monkeypatch)
    snapshot = desktop.system_info({"sends_out": True})
    assert "Opera" not in snapshot and "Chrome" not in snapshot
    assert "left out" in snapshot and "CPU in use right now" in snapshot


def test_helpers_count_toward_their_app():
    assert desktop.HELPER_RE.sub("", "Google Chrome Helper (Renderer)") == "Google Chrome"
    assert desktop.HELPER_RE.sub("", "Safari Web Content") == "Safari"
    assert desktop.HELPER_RE.sub("", "Helpers Hub") == "Helpers Hub"


def test_ollama_not_answering_is_said_not_hidden(monkeypatch):
    fake_apps(monkeypatch)
    import providers

    def down():
        raise ConnectionError("refused")

    monkeypatch.setattr(providers, "ollama_client", down)
    assert "Models loaded: unknown, Ollama didn't answer" in desktop.system_info()


def test_a_byok_turn_marks_its_session(monkeypatch):
    monkeypatch.setattr(orchestrator, "classify_detailed",
                        lambda *a, **k: {"adapters": ["system"], "method": "test", "probabilities": None, "ms": 0})
    import custom
    tier = custom.add_byok("https://api.example.com/v1", "gpt-test", "sk-test")["id"]
    quiet_turn(monkeypatch, "Fine.", "Fine.")
    memory = ShortTermMemory()
    handle_turn("how is my computer doing", memory, tier=tier)
    assert memory.session["sends_out"] is True
    handle_turn("how is my computer doing", memory)
    assert memory.session["sends_out"] is False
