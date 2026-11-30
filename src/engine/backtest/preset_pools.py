"""Freeze a configured research cohort under the local data root."""

from pathlib import Path

import pandas as pd

from src.data.hong_kong import hk_symbol

from .preset_cache import cache_root, digest, read_manifest, source_table
from .preset_catalog import preset_config, resolve_preset

MAP_COLUMNS = {"index_folder", "folder_symbol", "company_name", "price_start", "price_end", "price_rows"}


def preset_manifest_path(identifier: str) -> Path:
    if not identifier.startswith("preset:") or not identifier.removeprefix("preset:").replace("_", "").isalnum():
        raise ValueError("回测预设标识不合法")
    root = cache_root()
    path = (
        root / "pools" / f"v{preset_config()['version']}" / (identifier.removeprefix("preset:") + ".json")
    ).resolve()
    if not path.is_relative_to(root):
        raise ValueError("股票池路径超出数据目录")
    return path


def _market_symbol(value, market):
    if market == "HK":
        return hk_symbol(value)
    return value


def _archive_pool(preset):
    cfg = preset_config()
    universe = preset["universe"]
    if universe == "hsci":
        root = cache_root()
        path = (root / "membership" / "hsci.parquet").resolve()
        if not path.is_relative_to(root):
            raise ValueError("成分文件路径超出数据目录")
        if not path.is_file():
            raise ValueError("恒生综合指数需在研究数据目录下提供 membership/hsci.parquet")
        table = pd.read_parquet(path)
        if MAP_COLUMNS - set(table.columns):
            raise ValueError("本地恒生综合成分文件缺少必需字段")
        source = "user_supplied_hsci"
    else:
        table = source_table(cfg["reference_archive"]["map"], MAP_COLUMNS)
        source = cfg["reference_archive"]["root"]
    subset = table.loc[table["index_folder"].eq(universe)]
    if preset["kind"] == "self_test":
        cutoff = preset["dates"][0]
        if universe != "hsci":
            cutoff = max(cutoff, cfg["reference_archive"]["coverage"][0])
        subset = subset.loc[subset["price_start"].le(cutoff) & subset["price_end"].ge(cutoff)]
    else:
        cutoff = None
        first = (preset.get("train") or preset.get("warmup") or preset["dates"])[0]
        subset = subset.loc[subset["price_start"].le(preset["dates"][-1]) & subset["price_end"].ge(first)]
    subset = subset.sort_values("folder_symbol").drop_duplicates("folder_symbol")
    target = preset.get("count", len(subset))
    # Spread a fixed-size cohort across the ordered universe without selecting winners by future returns.
    if len(subset) > target:
        subset = subset.iloc[[index * len(subset) // target for index in range(target)]]
    if subset.empty:
        raise ValueError("归档没有覆盖该预设的证券")
    members = []
    for row in subset.itertuples(index=False):
        symbol = str(row.folder_symbol)
        members.append(
            {
                "symbol": _market_symbol(symbol, preset["market"]),
                "name": str(row.company_name) if pd.notna(row.company_name) else symbol,
                "archive_symbol": symbol,
                "first_available": str(row.price_start),
                "last_available": str(row.price_end),
            }
        )
    return {
        "members": members,
        "target_count": target,
        "selection_cutoff": cutoff,
        "membership_source": source,
        "membership_basis": "archive_observation_proxy" if universe != "hsci" else "user_supplied_universe",
        "data_coverage": cfg["reference_archive"]["coverage"] if universe != "hsci" else None,
    }


def load_preset_pool(market, identifier):
    preset = resolve_preset(market, identifier)
    path = preset_manifest_path(identifier)

    def prepare():
        if preset.get("size") == "small":
            symbols = preset_config()["markets"][market]["small"]
            return {
                "preset": preset,
                "members": [{"symbol": s, "name": s} for s in symbols],
                "target_count": preset["count"],
                "membership_basis": "fixed_workflow_basket",
            }
        return {"preset": preset, **_archive_pool(preset)}

    manifest = read_manifest(path, prepare)
    payload = manifest["payload"]
    if digest(payload["preset"]) != digest(preset):
        raise ValueError("预设配置已改变，请升级预设目录版本")
    return payload, manifest["sha256"]
