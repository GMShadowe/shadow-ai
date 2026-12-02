import json

from adapters import registry
from router.classifier import classify_detailed
from tools.registry import TOOLS


def test_each_service_is_a_package_served_as_its_own_adapter():
    assert set(registry.PACKAGES) == {"mail", "calendar"}
    assert registry.get_adapter("mail")["tools"] == ["mail_search", "mail_read", "mail_draft", "mail_send"]
    assert not set(registry.get_adapter("calendar")["tools"]) & set(registry.get_adapter("mail")["tools"])


def test_every_package_tool_exists():
    for package in registry.PACKAGES.values():
        assert set(package["tools"]) <= set(TOOLS)


def test_a_message_loads_only_the_package_it_is_about(data_dir):
    assert classify_detailed("check my inbox for anything from priya")["adapters"] == ["mail"]
    assert classify_detailed("am i free tomorrow afternoon?")["adapters"] == ["calendar"]


def test_a_new_package_needs_only_the_connectors_file(tmp_path, monkeypatch):
    configs = tmp_path / "configs"
    configs.mkdir()
    cfg = json.load(open(f"{registry.CONFIG_DIR}/connectors.json"))
    cfg["packages"]["notes"] = {"specialty_prompt": "Notes.", "tools": ["read_file"],
                                "phrases": ["my notes app"], "keywords": ["notes"]}
    (configs / "connectors.json").write_text(json.dumps(cfg))
    monkeypatch.setattr(registry, "CONFIG_DIR", str(configs))
    adapters, packages = registry._load_all()
    assert adapters["notes"]["tools"] == ["read_file"] and adapters["notes"]["temperature"] == cfg["temperature"]
    assert packages["notes"]["phrases"] == ["my notes app"]
