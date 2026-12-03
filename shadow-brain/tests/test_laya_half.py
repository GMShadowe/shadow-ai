from router import laya_router


class FakeModel:
    halved = False

    def half(self):
        self.halved = True


class FakeAgent:
    def __init__(self):
        self.model = FakeModel()


def test_weights_are_halved_on_apple_silicon(monkeypatch):
    monkeypatch.setattr(laya_router, "_device", "mps")
    monkeypatch.setattr("torch.mps.empty_cache", lambda: None)
    assert laya_router._half_on_mps(FakeAgent()).model.halved


def test_weights_stay_full_elsewhere(monkeypatch):
    for device in ("cpu", "cuda"):
        monkeypatch.setattr(laya_router, "_device", device)
        assert not laya_router._half_on_mps(FakeAgent()).model.halved
