"""Configuration loader for profiles, matcher, tolerances, and rule packs."""

from __future__ import annotations

import pathlib
from functools import lru_cache
from typing import Any

import yaml

REPO_ROOT = pathlib.Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "config"
RULES_DIR = REPO_ROOT / "rules"


def load_yaml(path: pathlib.Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    return data if isinstance(data, dict) else {}


@lru_cache(maxsize=8)
def load_profile(profile_name: str = "default") -> dict[str, Any]:
    path = CONFIG_DIR / "profiles" / f"{profile_name}.yaml"
    return load_yaml(path)


@lru_cache(maxsize=4)
def load_matcher_config() -> dict[str, Any]:
    return load_yaml(CONFIG_DIR / "matcher.yaml")


@lru_cache(maxsize=4)
def load_tolerances() -> dict[str, Any]:
    return load_yaml(CONFIG_DIR / "tolerances.yaml")
