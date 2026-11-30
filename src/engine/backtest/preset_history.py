"""Load the saved universe's OHLCV without substituting simulated prices."""

from concurrent.futures import ThreadPoolExecutor, as_completed
from contextvars import copy_context
from datetime import date, timedelta
from hashlib import sha256
from io import BytesIO

import numpy as np
import pandas as pd

from src.data import DataSourceManager, backtest_history

from .config import backtest_config
from .preset_cache import atomic_bytes, cache_root, digest, locked, source_table
from .preset_catalog import preset_config
from .preset_pools import load_preset_pool

PRICE_FIELDS = {"date", "open", "high", "low", "close", "volume"}


def frozen_preset(payload, market):
    selection = payload.get("pool_snapshot") or {}
    recorded = selection.get("research_preset")
    if not recorded:
        return None
    saved, identity = load_preset_pool(market, recorded["id"])
    if (
        saved["preset"] != recorded
        or identity != selection.get("preset_manifest_sha256")
        or len(selection["symbols"]) == 0
    ):
        raise ValueError("回测预设或本地股票池清单已变化，请重新应用")
    return saved


def _symbol_candidates(symbol, market):
    if market == "CN" and len(symbol) > 6 and symbol[:2] in {"SH", "SZ", "BJ"}:
        return symbol, symbol[2:]
    if market == "HK":
        return symbol, "HK" + symbol.removesuffix(".HK").lstrip("0").zfill(4)
    return (symbol,)


def _archive_table(saved, member):
    preset = saved["preset"]
    universe = preset.get("universe") or "sp500"
    archive_symbol = member.get("archive_symbol", member["symbol"])
    if universe == "hsci":
        root = (cache_root() / "membership" / "hsci_prices").resolve()
        path = (root / f"{archive_symbol}.parquet").resolve()
        if path.parent != root or not path.is_file():
            raise ValueError(f"恒生综合指数缺少证券 {member['symbol']} 的本地行情")
        return pd.read_parquet(path)
    price = f"{universe}/constituents/{archive_symbol}/prices_daily.parquet"
    return source_table(price, PRICE_FIELDS)


def _live_table(market, symbol, begin, end, adjustment):
    provider = DataSourceManager(market=market, mode="real")
    if provider.is_mock:
        raise ValueError("已保存研究预设需要真实历史行情")
    config = backtest_config()["history"]
    rows = []
    first, last = date.fromisoformat(begin), date.fromisoformat(end)
    while first <= last:
        boundary = min(first + timedelta(days=config["batch_calendar_days"] - 1), last)
        detail = backtest_history.load_history(provider, symbol, first.isoformat(), boundary.isoformat(), adjustment)
        rows.extend(detail["kline"])
        first = boundary + timedelta(days=1)
    return pd.DataFrame(rows)


def _validated(table, first, last, basis):
    if PRICE_FIELDS - set(table.columns):
        raise ValueError("行情缺少日期或 OHLCV 字段")
    columns = ["date", "open", "high", "low", "close", "volume"]
    if "amount" in table:
        columns.append("amount")
    frame = table.loc[:, columns].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="raise").dt.strftime("%Y-%m-%d")
    frame = frame.loc[frame["date"].between(first, last)].sort_values("date")
    numeric = columns[1:6]
    frame[numeric] = frame[numeric].apply(pd.to_numeric)
    if (
        frame.empty
        or frame["date"].duplicated().any()
        or not np.isfinite(frame[numeric].to_numpy()).all()
        or (frame[["open", "high", "low", "close"]] <= 0).any().any()
        or (frame["volume"] < 0).any()
        or (frame["high"] + 1e-8 < frame[["open", "close"]].max(axis=1)).any()
        or (frame["low"] - 1e-8 > frame[["open", "close"]].min(axis=1)).any()
    ):
        raise ValueError("历史行情为空或存在无效、重复数据")
    frame["data_source"] = basis
    return frame


class PresetHistory:
    def __init__(self, saved, first, last, adjustment, warmup=False):
        self.saved, self.first, self.last = saved, first, last
        self.market = saved["preset"]["market"]
        self.root = cache_root()
        folder = self.root / "ohlcv" / self.market.lower()
        folder.mkdir(parents=True, exist_ok=True)
        self.folder = folder.resolve()
        if not self.folder.is_relative_to(self.root):
            raise ValueError("行情分片路径超出数据目录")
        self.adjustment = adjustment
        self.uses_archive = saved["preset"].get("size") != "small" or self.market == "US"
        archive = preset_config()["reference_archive"]
        self.revision = archive["root"] if self.uses_archive else None
        self.source = "pinned historical archive" if self.uses_archive else "public market history"
        if saved["preset"].get("universe") == "hsci":
            self.source = "local historical archive"
        warmup_days = backtest_config()["history"]["warmup_calendar_days"] if warmup else 0
        self.begin = (date.fromisoformat(first) - timedelta(days=warmup_days)).isoformat()
        if self.uses_archive and self.source != "local historical archive":
            coverage = archive["coverage"]
            if first < coverage[0] or last > coverage[1]:
                raise ValueError(f"参考历史归档覆盖 {coverage[0]} 至 {coverage[1]}，请调整日期或导入匹配的数据")
            self.begin = max(self.begin, coverage[0])
        self.members = {
            key: member for member in saved["members"] for key in _symbol_candidates(member["symbol"], self.market)
        }

    def prepare(self, symbols, checkpoint=None):
        if not self.uses_archive:
            for symbol in symbols:
                if checkpoint:
                    checkpoint()
                yield symbol, self.detail(symbol)
            return
        workers = preset_config()["download"]["parallel_symbols"]
        with ThreadPoolExecutor(max_workers=workers) as executor:
            jobs = {executor.submit(copy_context().run, self.detail, symbol): symbol for symbol in symbols}
            try:
                for job in as_completed(jobs):
                    if checkpoint:
                        checkpoint()
                    symbol = jobs[job]
                    try:
                        yield symbol, job.result()
                    except ValueError as exc:
                        raise ValueError(f"{symbol}：{exc}") from exc
            finally:
                for job in jobs:
                    job.cancel()

    def detail(self, symbol):
        member = self.members.get(symbol)
        if member is None:
            raise ValueError("所选证券不在已保存的研究股票池中")
        if self.uses_archive and (
            member.get("last_available", self.last) < self.begin
            or member.get("first_available", self.first) > self.last
        ):
            return {
                "kline": [],
                "coverage": {
                    "source": self.source,
                    "archive": self.source,
                    "calendar_completeness_verified": False,
                    "status": "outside_observation_window",
                },
            }
        identity = digest([self.saved["preset"], self.revision, member, self.begin, self.last, self.adjustment])
        path = self.folder / f"{identity}.parquet"
        if path.is_symlink():
            raise ValueError("行情分片路径超出数据目录")
        with locked(path):
            if path.is_file():
                content = path.read_bytes()
                frame = pd.read_parquet(BytesIO(content))
            else:
                frame = (
                    _archive_table(self.saved, member)
                    if self.uses_archive
                    else _live_table(self.market, member["symbol"], self.begin, self.last, self.adjustment)
                )
                basis = self.source
                if "price_basis" in frame:
                    basis = ", ".join(sorted(frame["price_basis"].dropna().astype(str).unique()))
                frame = _validated(frame, self.begin, self.last, basis)
                if not self.uses_archive and frame.loc[frame["date"].between(self.first, self.last)].empty:
                    raise ValueError(f"{symbol} 在所选日期没有行情")
                target = BytesIO()
                frame.to_parquet(target, index=False)
                content = target.getvalue()
                atomic_bytes(path, content)
        rows = frame.astype(object).where(pd.notna(frame), None).to_dict("records")
        return {
            "kline": rows,
            "coverage": {
                "actual_start": rows[0]["date"],
                "actual_end": rows[-1]["date"],
                "source": self.source,
                "archive": self.source if self.uses_archive else None,
                "partition_sha256": sha256(content).hexdigest(),
                "price_basis": rows[0]["data_source"],
                "calendar_completeness_verified": False,
            },
        }
