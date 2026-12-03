import threading

import providers


class FakeClient:
    def __init__(self, loaded):
        self.loaded = loaded
        self.chats = []
        self.done = threading.Event()

    def ps(self):
        class Model:
            def __init__(self, name):
                self.model = name

        class Listing:
            models = [Model(n) for n in self.loaded]
        return Listing

    def chat(self, **kwargs):
        self.chats.append(kwargs)
        self.done.set()


def test_a_loaded_model_is_left_alone(monkeypatch):
    client = FakeClient(["qwen3.5:4b"])
    monkeypatch.setattr(providers, "_ollama_client", client)
    assert providers.preload("qwen3.5:4b") == "loaded"
    assert client.chats == []


def test_an_unloaded_model_is_loaded_with_the_chat_options(monkeypatch):
    client = FakeClient([])
    monkeypatch.setattr(providers, "_ollama_client", client)
    assert providers.preload("qwen3.5:4b") == "loading"
    assert client.done.wait(2)
    call = client.chats[0]
    assert call["messages"] == [] and call["options"]["num_ctx"] == providers.NUM_CTX
    assert call["keep_alive"] == providers.KEEP_ALIVE


def test_byok_is_never_preloaded(client, monkeypatch):
    import server
    monkeypatch.setattr(server, "load_tier_config", lambda name=None: {"kind": "byok", "base_model": "gpt"})
    assert server._warm_model(None) == "not used"


def test_the_model_picked_in_the_composer_is_the_one_loaded(client, monkeypatch):
    import server
    loaded = []
    monkeypatch.setattr(server.providers, "preload", lambda model, start=None: loaded.append(model) or "loading")
    client.post("/router/warm", json={"model": "plus"})
    client.post("/router/warm", json={"model": None})
    import config
    assert loaded == [config.load_tier_config("plus")["base_model"],
                      config.load_tier_config(server.assistants.get_profile()["model"])["base_model"]]


def test_an_unloaded_model_reads_the_chat_it_will_be_asked_about(monkeypatch):
    client = FakeClient([])
    monkeypatch.setattr(providers, "_ollama_client", client)
    start = ([{"role": "system", "content": "stable"}, {"role": "user", "content": "hi"}], [{"name": "about_me"}])
    providers.preload("qwen3.5:4b", start)
    assert client.done.wait(2)
    call = client.chats[0]
    assert call["messages"] == start[0] and call["tools"] == start[1]
    assert call["options"]["num_predict"] == 1


def test_a_message_waits_for_a_warm_up_still_reading_the_chat(monkeypatch):
    client = FakeClient([])
    monkeypatch.setattr(providers, "_ollama_client", client)
    order = []
    release = threading.Event()

    def chat(**kwargs):
        order.append("warm" if kwargs["options"].get("num_predict") == 1 else "message")
        if kwargs["options"].get("num_predict") == 1:
            release.wait(2)
    client.chat = chat
    providers.preload("qwen3.5:4b", ([{"role": "user", "content": "hi"}], None))
    sender = threading.Thread(target=providers.ollama_chat, args=("qwen3.5:4b", [{"role": "user", "content": "hi"}]))
    sender.start()
    sender.join(0.3)
    assert order == ["warm"]
    release.set()
    sender.join(2)
    assert order == ["warm", "message"]



def test_typing_in_a_chat_warms_it_with_its_last_request(client, monkeypatch):
    import config
    import server
    from memory.short_term import ShortTermMemory
    model = config.load_tier_config(server.assistants.get_profile()["model"])["base_model"]
    memory = ShortTermMemory()
    memory.add("user", "hello")
    memory.add("assistant", "hi there")
    memory.session["last_request"] = {"model": model, "stable": "stable prompt", "tools": ["read_file"]}
    monkeypatch.setitem(server.sessions, "c1", memory)
    starts = []
    monkeypatch.setattr(server.providers, "preload", lambda m, start=None: starts.append(start) or "loading")
    client.post("/router/warm", json={"model": None, "conversation_id": "c1"})
    client.post("/router/warm", json={"model": "plus" if model != config.load_tier_config("plus")["base_model"] else "default",
                                      "conversation_id": "c1"})
    messages, schemas = starts[0]
    assert messages[0] == {"role": "system", "content": "stable prompt"}
    assert [m["content"] for m in messages[1:]] == ["hello", "hi there"]
    assert [s["function"]["name"] for s in schemas] == ["read_file"]
    assert starts[1] is None
