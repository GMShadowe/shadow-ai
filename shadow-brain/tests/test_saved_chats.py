import pytest

import providers
import safety
from tests.test_one_model_at_a_time import FakeClient

GB = 10 ** 9


@pytest.fixture
def held(monkeypatch):
    """What each of Ollama's model processes holds, on a 16 GB computer."""
    now = {1: 3 * GB}
    monkeypatch.setattr(safety, "_first_seen", {})
    monkeypatch.setattr(safety, "_machine", lambda: {"os": "macOS 26", "machine": "arm64", "ram_total_gb": 17.2, "gpu": None})
    monkeypatch.setattr(safety, "_model_processes", lambda: dict(now))
    monkeypatch.setattr(safety, "check_room", lambda client, model: None)
    monkeypatch.setattr(providers, "_ram_gb", 16)
    return now


def test_saved_chats_are_dropped_once_they_grow_too_big(monkeypatch, held):
    client = FakeClient(["qwen3.5:4b", "nomic-embed-text:latest"])
    monkeypatch.setattr(providers, "_ollama_client", client)
    providers.ollama_chat("qwen3.5:4b", [])
    held[1] = 4 * GB
    providers.ollama_chat("qwen3.5:4b", [])
    assert client.unloaded == []
    held[1] = 6 * GB
    providers.ollama_chat("qwen3.5:4b", [])
    assert client.unloaded == ["qwen3.5:4b"] and len(client.chats) == 3


def test_a_freshly_loaded_model_is_judged_from_its_own_start(held):
    assert not safety.saved_chats_too_big()
    held.clear()
    held[2] = 7 * GB
    assert not safety.saved_chats_too_big()
    held[2] = 10 * GB
    assert safety.saved_chats_too_big()


def test_ollama_on_another_computer_is_left_alone(monkeypatch, held):
    safety.saved_chats_too_big()
    held[1] = 12 * GB
    monkeypatch.setenv("OLLAMA_HOST", "http://100.64.0.1:11434")
    assert not safety.saved_chats_too_big()


def test_not_being_able_to_measure_never_stops_a_reply(monkeypatch, held):
    def broken():
        raise OSError("no")
    monkeypatch.setattr(safety, "_model_processes", broken)
    assert not safety.saved_chats_too_big()
