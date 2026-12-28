import providers


class FakeClient:
    def __init__(self, loaded):
        self.loaded = list(loaded)
        self.unloaded = []
        self.chats = []

    def ps(self):
        class Model:
            def __init__(self, name):
                self.model = name

        class Listing:
            models = [Model(n) for n in self.loaded]
        return Listing

    def generate(self, model, keep_alive):
        assert keep_alive == 0
        self.unloaded.append(model)
        self.loaded.remove(model)

    def chat(self, **kwargs):
        self.chats.append(kwargs["model"])


def test_a_16gb_machine_unloads_the_other_chat_model_first(monkeypatch):
    client = FakeClient(["qwen3.5:9b", "nomic-embed-text:latest"])
    monkeypatch.setattr(providers, "_ollama_client", client)
    monkeypatch.setattr(providers, "_ram_gb", 16)
    providers.ollama_chat("qwen3.5:4b", [])
    assert client.unloaded == ["qwen3.5:9b"]
    assert client.chats == ["qwen3.5:4b"]


def test_the_same_model_and_the_embedder_stay(monkeypatch):
    client = FakeClient(["qwen3.5:4b", "nomic-embed-text:latest"])
    monkeypatch.setattr(providers, "_ollama_client", client)
    monkeypatch.setattr(providers, "_ram_gb", 16)
    providers.ollama_chat("qwen3.5:4b", [])
    assert client.unloaded == []


def test_a_machine_with_room_keeps_both(monkeypatch):
    client = FakeClient(["qwen3.5:9b"])
    monkeypatch.setattr(providers, "_ollama_client", client)
    monkeypatch.setattr(providers, "_ram_gb", 32)
    providers.ollama_chat("qwen3.5:4b", [])
    assert client.unloaded == []


def test_the_strongest_model_has_a_32_gb_computer_to_itself(monkeypatch):
    client = FakeClient(["qwen3.5:9b"])
    monkeypatch.setattr(providers, "_ollama_client", client)
    monkeypatch.setattr(providers, "_ram_gb", 32)
    providers.ollama_chat("gemma4:26b", [])
    assert client.unloaded == ["qwen3.5:9b"]


def test_greetings_use_the_model_already_loaded(data_dir, monkeypatch):
    import greetings
    client = FakeClient(["qwen3.5:9b", "nomic-embed-text:latest"])
    monkeypatch.setattr(providers, "_ollama_client", client)
    assert greetings._local_model() == "qwen3.5:9b"


def test_greetings_use_the_assistants_model_when_nothing_is_loaded(data_dir, monkeypatch):
    import greetings
    from config import load_tier_config
    monkeypatch.setattr(providers, "_ollama_client", FakeClient(["nomic-embed-text:latest"]))
    assert greetings._local_model() == load_tier_config()["base_model"]


def test_the_newspaper_uses_the_model_already_loaded(data_dir, monkeypatch):
    from newspaper import paper
    monkeypatch.setattr(providers, "_ollama_client", FakeClient(["qwen3.5:9b"]))
    assert paper._model({"model": "default"}) == "qwen3.5:9b"
