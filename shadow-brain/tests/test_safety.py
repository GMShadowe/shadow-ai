import socket
import threading
import time
from types import SimpleNamespace as Obj

import ollama
import pytest

import cool
import errors
import providers
import safety

GB = 10 ** 9
LAPTOP_8 = {"os": "Windows 11", "machine": "AMD64", "ram_total_gb": 8.5, "gpu": None}
MAC_8 = {"os": "macOS 26", "machine": "arm64", "ram_total_gb": 8.6, "gpu": None}
MAC_16 = {"os": "macOS 26", "machine": "arm64", "ram_total_gb": 17.2, "gpu": None}
PC_3060 = {"os": "Windows 11", "machine": "AMD64", "ram_total_gb": 17.1, "gpu": {"vram_gb": 12, "vendor": "nvidia"}}


class Ollama:
    def __init__(self, sizes, loaded=()):
        self.sizes, self.loaded, self.chats = sizes, list(loaded), []

    def list(self):
        return Obj(models=[Obj(model=n, size=s) for n, s in self.sizes.items()])

    def ps(self):
        return Obj(models=[Obj(model=n) for n in self.loaded])

    def chat(self, **kwargs):
        self.chats.append(kwargs["model"])
        return iter([])


def on(monkeypatch, hw, client, free_gb=None):
    monkeypatch.setattr(safety, "_machine", lambda: hw)
    monkeypatch.setattr(providers, "_ollama_client", client)
    import psutil
    total = int(hw["ram_total_gb"] * GB)
    free = total if free_gb is None else int(free_gb * GB)
    monkeypatch.setattr(psutil, "virtual_memory", lambda: Obj(total=total, available=free))
    return client


@pytest.mark.parametrize("hw, model, size, runs", [
    (LAPTOP_8, "gemma4:12b", 7.6, False), (MAC_8, "gemma4:12b", 7.6, False), (MAC_16, "gemma4:12b", 7.6, False),
    (PC_3060, "gemma4:12b", 7.6, True),
    (LAPTOP_8, "qwen3.5:4b", 3.3, True), (LAPTOP_8, "qwen3.5:9b", 7.6, False), (MAC_16, "qwen3.5:9b", 7.6, True),
    (LAPTOP_8, "mistral-nemo:12b", 7.1, False), (LAPTOP_8, "llama3.2:3b", 2.0, True), (MAC_16, "qwen3:8b", 5.2, True),
    (MAC_16, "some:32b", 20, False),
])
def test_what_each_computer_may_run(hw, model, size, runs):
    assert (safety.too_big(model, int(size * GB), hw) is None) is runs


def test_a_12b_of_your_own_never_reaches_ollama_on_8_gb(monkeypatch):
    client = on(monkeypatch, LAPTOP_8, Ollama({"mistral-nemo:12b": int(7.1 * GB)}))
    with pytest.raises(safety.Unsafe, match="too big for this computer"):
        providers.ollama_chat("mistral-nemo:12b", [])
    assert client.chats == []


def test_a_model_that_fits_waits_for_free_memory(monkeypatch):
    sizes = {"qwen3.5:9b": int(7.6 * GB)}
    client = on(monkeypatch, MAC_16, Ollama(sizes), free_gb=2)
    with pytest.raises(safety.Unsafe, match="Close some apps"):
        providers.ollama_chat("qwen3.5:9b", [])
    assert client.chats == []
    client = on(monkeypatch, MAC_16, Ollama(sizes, loaded=["qwen3.5:9b"]), free_gb=2)
    providers.ollama_chat("qwen3.5:9b", [])
    assert client.chats == ["qwen3.5:9b"]


def test_the_default_model_starts_on_a_busy_8_gb_laptop(monkeypatch):
    client = on(monkeypatch, LAPTOP_8, Ollama({"qwen3.5:4b": int(3.3 * GB)}), free_gb=2)
    providers.ollama_chat("qwen3.5:4b", [])
    assert client.chats == ["qwen3.5:4b"]


def test_nothing_starts_while_memory_is_critical(monkeypatch):
    client = on(monkeypatch, MAC_16, Ollama({"qwen3.5:4b": int(3.3 * GB)}))
    monkeypatch.setattr(safety, "_memory_critical", lambda: True)
    with pytest.raises(safety.Unsafe, match="almost out of memory"):
        providers.ollama_chat("qwen3.5:4b", [])
    assert client.chats == []


@pytest.mark.parametrize("host, here", [("", True), ("127.0.0.1:11434", True), ("0.0.0.0", True), ("http://localhost:1", True),
                                        ("http://100.64.0.1:11434", False), ("mypc:11434", False)])
def test_a_model_on_another_computer_isnt_judged_by_this_one(monkeypatch, host, here):
    monkeypatch.setenv("OLLAMA_HOST", host)
    assert safety.ollama_is_here() is here
    assert (safety.too_big("gemma4:12b", None, LAPTOP_8) is None) is not here


@pytest.fixture
def stuck_server():
    """Takes a request and never answers, like Ollama loading a model into swap."""
    server = socket.create_server(("127.0.0.1", 0))
    hung_up = threading.Event()

    def serve():
        conn, _ = server.accept()
        conn.settimeout(10)
        while conn.recv(65536):
            pass
        hung_up.set()
    threading.Thread(target=serve, daemon=True).start()
    yield server.getsockname()[1], hung_up
    server.close()


@pytest.mark.parametrize("why, stream", [("memory", True), ("memory", False), ("heat", True)])
def test_a_stuck_model_is_cut_off_and_unloaded(monkeypatch, stuck_server, why, stream):
    port, hung_up = stuck_server
    unloaded = []
    client = ollama.Client(host=f"http://127.0.0.1:{port}", timeout=20, event_hooks=safety.client_hooks())
    monkeypatch.setattr(client, "generate", lambda model, keep_alive: unloaded.append((model, keep_alive)))
    monkeypatch.setattr(providers, "_ollama_client", client)
    monkeypatch.setattr(providers, "make_room", lambda model: None)
    monkeypatch.setattr(providers, "loaded_chat_models", lambda: ["big:12b"])
    monkeypatch.setattr(safety, "CHECK_SECONDS", 0.05)
    monkeypatch.setattr(safety, "trouble", lambda: why)
    began = time.monotonic()
    with pytest.raises(safety.Unsafe) as stopped:
        list(providers.ollama_chat("big:12b", [{"role": "user", "content": "hi"}], stream=stream) or [])
    assert time.monotonic() - began < 5
    assert str(stopped.value) == safety.STOPPED[why]
    assert hung_up.wait(5)
    time.sleep(0.2)
    assert unloaded and unloaded[0] == ("big:12b", 0)


def test_a_short_spike_doesnt_stop_anything(monkeypatch):
    levels = iter(["memory"] * (safety.CRITICAL_CHECKS - 1))
    monkeypatch.setattr(safety, "CHECK_SECONDS", 0.01)
    monkeypatch.setattr(safety, "trouble", lambda: next(levels, None))
    monkeypatch.setattr(safety, "stop", lambda why: pytest.fail("stopped on a spike"))
    with safety.watched():
        time.sleep(0.3)


def test_a_hot_computer_rests_longer_even_without_cool_mode(monkeypatch):
    assert cool.pause() == 0
    monkeypatch.setattr(safety, "_heat_level", lambda: 2)
    assert cool.pause() == cool.HOT_PAUSE_SECONDS


def test_the_chat_says_why_and_offers_the_model_settings():
    shown = errors.explain(safety.Unsafe(safety.STOPPED["memory"]))
    assert shown["message"] == safety.STOPPED["memory"] and shown["action"] == "models"


def test_the_model_list_and_downloads_know(client, monkeypatch):
    import custom
    import server
    custom._put({"id": "byom:mistral-nemo:12b", "kind": "byom", "label": "Nemo", "model": "mistral-nemo:12b"})
    monkeypatch.setattr(server, "_installed_models", lambda: {"mistral-nemo:12b": int(7.1 * GB)})
    nemo = next(m for m in server._models(LAPTOP_8) if m["custom"])
    assert not nemo["available"] and "This computer has 8 GB" in nemo["reason"]
    monkeypatch.setattr(safety, "_machine", lambda: LAPTOP_8)
    refused = client.post("/models/pull", json={"model": "gemma4:12b"})
    assert refused.status_code == 400 and "wasn't downloaded" in refused.json()["detail"]
