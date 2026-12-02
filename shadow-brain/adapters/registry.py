"""Loads adapter configs. Today an adapter is a specialty prompt plus
a tool whitelist on the shared base model. Later, each one also gets
real LoRA weights, and this file is where we'll point to them.

A config with "packages" is one adapter for many services: each package is
a service's tools, prompt and phrases, and is served as its own adapter
named after it, so a turn about mail loads only the mail tools."""

import json
import os

CONFIG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "configs")


def _load_all() -> tuple[dict, dict]:
    adapters, packages = {}, {}
    for filename in sorted(os.listdir(CONFIG_DIR)):
        if not filename.endswith(".json"):
            continue
        with open(os.path.join(CONFIG_DIR, filename), "r", encoding="utf-8") as f:
            cfg = json.load(f)
        if "packages" not in cfg:
            adapters[cfg["name"]] = cfg
            continue
        for name, package in cfg["packages"].items():
            adapters[name] = {"name": name, "temperature": cfg["temperature"],
                              "specialty_prompt": package["specialty_prompt"], "tools": package["tools"]}
            packages[name] = package
    return adapters, packages


ADAPTERS, PACKAGES = _load_all()


def get_adapter(name: str) -> dict | None:
    return ADAPTERS.get(name)


def list_adapters() -> list[str]:
    return sorted(ADAPTERS.keys())


def package_phrases(kind: str) -> dict[str, list[str]]:
    """Each package's "phrases" (always route there) or "keywords" (the
    fallback router's looser words)."""
    return {name: package[kind] for name, package in PACKAGES.items()}
