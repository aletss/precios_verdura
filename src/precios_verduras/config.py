from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = ROOT / "config"


def load_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    if not isinstance(data, dict):
        raise ValueError(f"YAML root must be a mapping: {path}")
    return data


@dataclass
class Settings:
    raw: dict[str, Any]

    @property
    def timezone(self) -> str:
        return str(self.raw.get("timezone", "America/Mexico_City"))

    @property
    def sniim(self) -> dict[str, Any]:
        return dict(self.raw.get("sniim", {}))

    @property
    def sqlite_path(self) -> Path:
        p = self.raw.get("storage", {}).get("sqlite_path", "data/precios.sqlite")
        return (ROOT / p).resolve()

    @property
    def raw_dir(self) -> Path:
        p = self.raw.get("storage", {}).get("raw_dir", "data/raw")
        return (ROOT / p).resolve()

    @property
    def processed_dir(self) -> Path:
        p = self.raw.get("storage", {}).get("processed_dir", "data/processed")
        return (ROOT / p).resolve()


def load_settings() -> Settings:
    return Settings(load_yaml(CONFIG_DIR / "settings.yml"))


def load_basket() -> list[dict[str, Any]]:
    data = load_yaml(CONFIG_DIR / "basket.yml")
    products = data.get("products", [])
    if not isinstance(products, list):
        raise ValueError("basket.yml: products must be a list")
    return products


def load_markets() -> list[dict[str, Any]]:
    data = load_yaml(CONFIG_DIR / "markets.yml")
    markets = data.get("markets", [])
    if not isinstance(markets, list):
        raise ValueError("markets.yml: markets must be a list")
    return markets
