import psutil
import pytest

import settings


def on_a_machine_with(monkeypatch, decimal_gb):
    real = psutil.virtual_memory()
    monkeypatch.setattr(psutil, "virtual_memory", lambda: real._replace(total=int(decimal_gb * 1e9)))


@pytest.mark.parametrize("decimal_gb, expected", [(8.6, "keywords"), (17.2, "laya")])
def test_unchosen_routing_follows_the_machine(monkeypatch, decimal_gb, expected):
    settings.update_settings({"router": None})
    on_a_machine_with(monkeypatch, decimal_gb)
    assert settings.router_in_use() == expected


def test_a_chosen_router_wins_on_8_gb(monkeypatch):
    settings.update_settings({"router": "laya"})
    on_a_machine_with(monkeypatch, 8.6)
    assert settings.router_in_use() == "laya"


def test_saving_another_setting_keeps_following_the_machine(monkeypatch):
    settings.update_settings({"router": None})
    settings.update_settings({"offline": True})
    assert settings.get_settings()["router"] is None


def test_the_ui_is_shown_the_router_in_use(client, monkeypatch):
    settings.update_settings({"router": None})
    on_a_machine_with(monkeypatch, 8.6)
    assert client.get("/settings").json()["settings"]["router"] == "keywords"
    assert client.get("/status").json()["router"] == "keywords"
