"""Dated public index closes cached under the configured data directory."""

import hashlib
import json
from datetime import date, timedelta
from uuid import uuid4

from src.core.config import get_settings
from src.core.page_work import check
from src.data.market_reference import dated_index_history
from src.engine.economics.config import economics_config

from .config import backtest_config
from .preset_cache import source_table
from .preset_catalog import preset_config


def index_choices(market: str) -> dict[str, str]:
    policy = economics_config()["market_history"]
    extra = backtest_config()["comparison"]["additional_indices"]
    return {**policy.get(market.lower(), {}), **extra.get(market, {})}


def index_closes(market: str, symbol: str, dates: list[str]) -> dict[str, float]:
    if symbol not in index_choices(market):
        raise ValueError("请选择同一市场的有效大盘指数")
    cfg = backtest_config()
    history = cfg["history"]
    first, last = date.fromisoformat(dates[0]), date.fromisoformat(dates[-1])
    if (last - first).days > history["max_calendar_days"]:
        raise ValueError("大盘基准日期跨度超过历史行情配置上限")
    cfg_version = cfg["comparison"]["benchmark_cache_version"]
    key = hashlib.sha256(json.dumps([cfg_version, market, symbol, dates]).encode()).hexdigest()
    root = get_settings().data_dir.resolve()
    folder = (root / "reports/backtest/index_history").resolve()
    if not folder.is_relative_to(root):
        raise ValueError("大盘基准缓存目录超出数据目录")
    path = folder / f"{key}.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))

    closes = _archive_closes(market, symbol, dates)
    if not closes:
        closes = _public_closes(market, symbol, first, last, history)
    selected = {day: closes[day] for day in dates if day in closes}
    if len(selected) == len(dates):
        folder.mkdir(parents=True, exist_ok=True)
        staging = folder / f"{uuid4().hex}.tmp"
        staging.write_text(json.dumps(selected, allow_nan=False), encoding="utf-8")
        staging.replace(path)
    return selected


def _archive_closes(market, symbol, dates):
    if market != "US":
        return {}
    cfg = preset_config()
    first, last = cfg["reference_archive"]["coverage"]
    for universe, index in cfg["universe_benchmarks"].items():
        if symbol == index and first <= dates[0] <= dates[-1] <= last:
            try:
                table = source_table(f"{universe}/index_prices_daily.parquet", {"date", "close"})
            except ValueError:
                return {}
            return dict(zip(table["date"].astype(str), table["close"].astype(float), strict=True))
    return {}


def _public_closes(market, symbol, first, last, history):
    closes: dict[str, float] = {}
    current = first
    while current <= last:
        check()
        boundary = min(current + timedelta(days=history["batch_calendar_days"] - 1), last)
        rows = dated_index_history(market, symbol, current.isoformat(), boundary.isoformat(), history["max_bars"])
        closes.update((row["date"], row["close"]) for row in rows)
        current = boundary + timedelta(days=1)
    return closes
