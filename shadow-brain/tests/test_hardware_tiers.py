import pytest

import hardware
from config import TIER_ORDER, load_tier_config

THIS_MAC = {"os": "macOS 26.5", "machine": "arm64", "ram_total_gb": 17.2, "gpu": None}
MAC_36 = {"os": "macOS 26.5", "machine": "arm64", "ram_total_gb": 38.7, "gpu": None}
PC_4080 = {"os": "Windows 11", "machine": "AMD64", "ram_total_gb": 34.4,
           "gpu": {"name": "RTX 4080", "vram_gb": 16, "vendor": "nvidia"}}
PC_3060 = {"os": "Windows 11", "machine": "AMD64", "ram_total_gb": 17.1,
           "gpu": {"name": "RTX 3060", "vram_gb": 12, "vendor": "nvidia"}}
LAPTOP_8 = {"os": "Windows 11", "machine": "AMD64", "ram_total_gb": 8.5, "gpu": None}
DESKTOP_32_NO_CARD = {"os": "Windows 11", "machine": "AMD64", "ram_total_gb": 34.4, "gpu": None}
INTEL_MAC_32 = {"os": "macOS 15.6", "machine": "x86_64", "ram_total_gb": 34.4, "gpu": None}


def mac(gb, chip="Apple M4"):
    return {**THIS_MAC, "ram_total_gb": round(gb * hardware.GIB, 1), "chip": chip}


def pc(gb, card):
    return {**LAPTOP_8, "ram_total_gb": round(gb * hardware.GIB, 1), "gpu": {"name": "RTX", "vram_gb": card, "vendor": "nvidia"} if card else None}


def test_memory_is_counted_the_way_the_box_says():
    assert hardware.memory_on_the_box(17.2) == 16
    assert hardware.memory_on_the_box(8.5) == 8


@pytest.mark.parametrize("hw, tier", [
    (THIS_MAC, "default"), (MAC_36, "max"), (PC_4080, "max"),
    (PC_3060, "primal"), (LAPTOP_8, "default"), (DESKTOP_32_NO_CARD, "default"), (INTEL_MAC_32, "default"),
    (mac(24), "plus"), (mac(24, "Apple M4 Pro"), "primal"), (pc(16, 8), "primal"), (pc(16, 16), "primal"), (pc(32, 0), "default"),
])
def test_the_suggestion_is_what_runs_comfortably(hw, tier):
    assert hardware.recommend_tier(hw) == tier


@pytest.mark.parametrize("tier, enough, too_little", [
    ("default", [mac(8), LAPTOP_8], [mac(6), pc(6, 0)]),
    ("plus", [mac(16), pc(16, 6)], [mac(8), pc(16, 4), DESKTOP_32_NO_CARD, INTEL_MAC_32]),
    ("primal", [mac(18), pc(16, 6), PC_3060], [THIS_MAC, pc(16, 4), DESKTOP_32_NO_CARD, INTEL_MAC_32]),
    ("max", [mac(32), pc(16, 16)], [mac(24), pc(8, 16), pc(32, 12), DESKTOP_32_NO_CARD, INTEL_MAC_32]),
])
def test_what_each_model_says_it_needs_is_what_it_needs(tier, enough, too_little):
    cfg = load_tier_config(tier)
    assert all(hardware.fits(hw, cfg) for hw in enough)
    assert not any(hardware.fits(hw, cfg) for hw in too_little)


def test_a_few_slow_cores_make_a_model_that_spills_off_the_card_slower():
    cfg = load_tier_config("primal")
    few, many = {**pc(16, 8), "cpu_physical": 2}, {**pc(16, 8), "cpu_physical": 8}
    assert hardware.judge(few, cfg)["pace"] < hardware.judge(many, cfg)["pace"]
    assert hardware.recommend_tier(few) == "plus" and hardware.recommend_tier(many) == "primal"


def test_speed_is_said_in_words():
    default = load_tier_config("default")
    assert hardware.expect(mac(16), default) == "Answers quickly here."
    assert hardware.expect(DESKTOP_32_NO_CARD, default) == "Answers slowly here."
    assert hardware.expect({"os": "macOS", "machine": "arm64"}, default) is None


def test_a_full_disk_lowers_the_suggestion_unless_the_model_is_already_here():
    full = {**MAC_36, "models_disk_free_gb": 15}
    assert hardware.recommend_tier(full) == "plus"
    assert hardware.recommend_tier(full, {"gemma4:26b"}) == "max"


@pytest.mark.parametrize("hw, cool", [(THIS_MAC, True), (LAPTOP_8, True), (MAC_36, False), (PC_3060, False)])
def test_cool_mode_starts_on_where_the_machine_works_hardest(hw, cool):
    assert hardware.cool_by_default(hw) is cool


def test_all_four_are_listed_everywhere_and_a_full_disk_says_so(client, monkeypatch):
    import server
    monkeypatch.setattr(server, "_installed_models", lambda: {})
    models = {m["id"]: m for m in server._models({**MAC_36, "models_disk_free_gb": 6})}
    assert list(models)[:4] == TIER_ORDER == ["default", "plus", "primal", "max"]
    assert not models["max"]["fits"] and models["max"]["needs"] == "24 GB of free disk space"
    assert models["max"]["reason"] == "Needs 24 GB of free disk space to download. 6 GB is free"
    assert models["default"]["fits"] and not models["default"]["available"]


def test_a_download_with_no_room_for_it_is_refused(client, monkeypatch):
    import server
    monkeypatch.setattr(server, "get_hardware", lambda ws: {**MAC_36, "models_disk_free_gb": 6})
    answer = client.post("/models/pull", json={"model": "gemma4:26b"})
    assert answer.status_code == 400 and "free disk space" in answer.json()["detail"]


def test_a_tier_that_doesnt_fit_says_what_it_needs(client, monkeypatch):
    import server
    monkeypatch.setattr(server, "_installed_models", lambda: None)
    primal = next(m for m in server._models(THIS_MAC) if m["id"] == "primal")
    assert not primal["available"]
    assert primal["reason"] == "Needs an Apple silicon Mac with 18 GB of memory, or a 6 GB NVIDIA card. This computer has 16 GB"


def test_setup_learns_what_fits_apart_from_what_is_downloaded(client, monkeypatch):
    import server
    monkeypatch.setattr(server, "_installed_models", lambda: set())
    models = {m["id"]: m for m in server._models(THIS_MAC)}
    assert models["plus"]["fits"] and not models["plus"]["available"]
    assert not models["primal"]["fits"]
    assert models["default"]["download_gb"] == 3.3
