"""Versioned self-test and paper backtest definitions."""

from datetime import date
from functools import lru_cache

import yaml

from src.core.config import PROJECT_ROOT


@lru_cache(maxsize=1)
def preset_config() -> dict:
    path = PROJECT_ROOT / "egs/config/strategies/backtest_presets.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def market_presets(market: str) -> dict[str, dict]:
    cfg = preset_config()
    profile = cfg["markets"].get(market)
    if not profile:
        return {}
    entries = {}
    for size, settings in cfg["sizes"].items():
        universe = profile.get(f"{size}_universe")
        base = {
            **settings,
            "kind": "self_test",
            "size": size,
            "universe": universe,
            "benchmark": profile["benchmark"],
            "market": market,
        }
        suffix = f" · {settings['count']} 只"
        entries[f"preset:{market.lower()}_{size}"] = {**base, "label": f"自测 · {settings['label']} · 全区间{suffix}"}
        for regime, dates in profile["stress"].items():
            entries[f"preset:{market.lower()}_{size}_{regime}"] = {
                **base,
                "dates": dates,
                "regime": regime,
                "label": f"自测 · {settings['label']} · {cfg['stress_labels'][regime]}{suffix}",
            }
    for key, paper in cfg["papers"].items():
        for universe, overrides in paper["universe"].get(market, {}).items():
            entries[f"preset:{key}_{universe}"] = {
                **{k: v for k, v in paper.items() if k != "universe"},
                **overrides,
                "kind": "paper",
                "market": market,
                "universe": universe,
                "benchmark": cfg["universe_benchmarks"][universe],
                "label": f"论文复现 · {paper['label']} · {universe.upper()}",
                "dates": overrides.get("test", paper.get("test")),
            }
    return entries


def resolve_preset(market: str, identifier: str) -> dict:
    preset = market_presets(market).get(identifier)
    if preset is None:
        raise ValueError("当前市场没有该回测预设")
    return {**preset, "id": identifier, "catalog_version": preset_config()["version"]}


def preset_dates(preset, start: str, end: str):
    first, last = preset["dates"]
    if (
        not date.fromisoformat(first)
        <= date.fromisoformat(start)
        <= date.fromisoformat(end)
        <= date.fromisoformat(last)
    ):
        raise ValueError(f"所选预设只覆盖 {first} 至 {last}")
