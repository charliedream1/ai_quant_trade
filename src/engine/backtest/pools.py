"""Resolve, rank and record candidate universes for historical experiments."""

import hashlib
import json
from datetime import date, timedelta
from importlib import import_module
from typing import Any

import yaml

from src.core.config import PROJECT_ROOT
from src.core.page_work import PageCancelled, check
from src.core.repository import Repository, json_loads
from src.core.timeutil import utc_now_iso
from src.data import DataSourceManager, backtest_history
from src.data.hong_kong import hk_symbol
from src.data.security_master import US_TICKER_PATTERN, SecurityMasterService
from src.data.symbols import parse_symbol
from src.strategy.research_data.store import ResearchDataStore

from .pool_ranking import rank_pool
from .preset_catalog import market_presets, preset_dates
from .preset_pools import load_preset_pool

WORKFLOW_POOL_SOURCE = "workflow_test"


def _settings(name):
    path = PROJECT_ROOT / "egs/config/strategies" / f"{name}.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def pool_settings():
    return _settings("backtest_pools")


def _historical_pools(repo, market):
    records = repo.db.query("SELECT version, payload FROM monitor_universes ORDER BY observed_at DESC")
    return {
        row["version"]: parsed
        for row in records
        if (parsed := json_loads(row["payload"], {})).get("market") == market and parsed.get("memberships")
    }


def pool_catalog(market, repo=None):
    from src.engine.market.resource_pool import ResourcePoolService

    repo = repo or Repository()
    options = [("证券目录", "manual"), ("自选股", "watchlist")]
    workflow_pool = pool_settings()[WORKFLOW_POOL_SOURCE]
    if market in workflow_pool["markets"]:
        options.append((workflow_pool["label"], WORKFLOW_POOL_SOURCE))
    options.extend((preset["label"], key) for key, preset in market_presets(market).items())
    options.extend(
        (row["name"], f"resource:{row['id']}")
        for row in ResourcePoolService(repo).list_pools(market)
        if row["symbol_count"]
    )
    options.extend(
        (row["label"], f"etf:{key}")
        for key, row in _settings("etf_universes")["universes"].items()
        if row["market"] == market
    )
    if market == "CN":
        options.extend(
            (row["label"] + " · 当前成分", f"index:{key}")
            for key, row in _settings("factor_monitor")["universes"].items()
            if row["kind"] == "index"
        )
    options.extend(
        (f"{row['source']} · {key[:8]}", f"historical:{key}") for key, row in _historical_pools(repo, market).items()
    )
    return options


def normalize_pool_symbols(values, market):
    symbols = []
    for raw in values:
        value = str(raw).strip().upper()
        if market == "HK":
            value = hk_symbol(value)
        elif market == "CN":
            identity = parse_symbol(
                "SZ" + value if value.isdigit() and value.startswith("000") and len(value) == 6 else value,
                stock_only=True,
            )
            if identity.market == "HK":
                raise ValueError("股票池含其他市场的证券")
            value = identity.code
        elif not US_TICKER_PATTERN.fullmatch(value):
            raise ValueError("股票池含无效的美股代码")
        symbols.append(value)
    return list(dict.fromkeys(symbols))


def _source_rows(repo, market, source, before, allow_current):
    kind, _, key = source.partition(":")
    if kind == "preset":
        result, stamp = load_preset_pool(market, source)
        preset = result["preset"]
        evidence = {
            "research_preset": preset,
            "preset_manifest_sha256": stamp,
            "membership_basis": result["membership_basis"],
            "target_count": result["target_count"],
            "reference_archive_coverage": result.get("data_coverage"),
            "selection_cutoff": result.get("selection_cutoff"),
            "replication_status": "partial_replication" if preset["kind"] == "paper" else "self_test",
        }
        return result["members"], evidence
    if source == WORKFLOW_POOL_SOURCE:
        rows = pool_settings()[WORKFLOW_POOL_SOURCE]["markets"].get(market)
        if not rows:
            raise ValueError("当前市场没有流程测试池")
        return rows, {"purpose": "workflow_validation", "fixed_basket": True}
    if kind == "manual":
        SecurityMasterService(repo)
        return repo.db.query("SELECT symbol, name FROM security_master WHERE market = ?", (market,)), {}
    if kind == "watchlist":
        return repo.list("watchlist", "market = ?", (market,)), {}
    if kind == "resource":
        from src.engine.market.resource_pool import ResourcePoolService

        return [row for row in ResourcePoolService(repo).list_items(int(key)) if row["market"] == market], {}
    if kind == "etf":
        definition = _settings("etf_universes")["universes"].get(key) or {}
        if definition.get("market") != market:
            raise ValueError("ETF 池与当前市场不一致")
        return definition["symbols"], {"fixed_basket": True}
    if kind == "historical":
        record = _historical_pools(repo, market).get(key)
        if not before or not record:
            raise ValueError("请选择起始日期及已登记的历史成分名单")
        as_of = (date.fromisoformat(before) - timedelta(days=1)).isoformat()
        rows = [
            row
            for row in record["memberships"]
            if row["valid_from"] <= as_of <= (row.get("valid_to") or date.max.isoformat())
            and str(row.get("available_at") or row["valid_from"])[:10] <= as_of
        ]
        return rows, {"membership_version": key, "membership_as_of": as_of, "membership_source": record["source"]}
    if kind == "index":
        definition = _settings("factor_monitor")["universes"].get(key) or {}
        if market != "CN" or definition.get("kind") != "index" or not allow_current:
            raise ValueError("请选择历史成分名单，或确认使用当前成分做历史研究")
        provider = import_module("akshare")
        frame = provider.index_stock_cons_csindex(symbol=definition["code"])
        rows = [
            {"symbol": str(code).zfill(6), "name": str(name)}
            for code, name in zip(frame["成分券代码"], frame["成分券名称"], strict=True)
        ]
        return rows, {"current_membership": True, "observed_at": utc_now_iso(), "membership_source": "CSI via AkShare"}
    raise ValueError("未知股票池")


def load_candidates(market, source, before="", allow_current=False, repo=None):
    rows, evidence = _source_rows(repo or Repository(), market, source, before, allow_current)
    symbols = normalize_pool_symbols((row["symbol"] for row in rows), market)
    if not symbols:
        raise ValueError("当前股票池没有符合条件的证券")
    if len(symbols) > pool_settings()["max_candidates"] and not evidence.get("research_preset"):
        raise ValueError("候选池超出搜索上限，请选择较小的市场范围")
    names = {normalize_pool_symbols([row["symbol"]], market)[0]: row.get("name") or row["symbol"] for row in rows}
    return {
        "source": source,
        "market": market,
        "before": before,
        "rows": [(symbol, names[symbol]) for symbol in symbols],
        "evidence": evidence,
    }


def ranking_history(candidate, before, window, snapshot_id=None, progress=None):
    symbols = [symbol for symbol, _ in candidate["rows"]]
    if snapshot_id:
        store = ResearchDataStore()
        store.describe(snapshot_id)
        archive = json.loads((store.root / (snapshot_id[:24] + ".json")).read_text(encoding="utf-8"))
        if archive["market"] != candidate["market"] or archive["is_mock"]:
            raise ValueError("请为当前市场选择已验证的真实行情快照")
        return {symbol: archive["history"].get(symbol, []) for symbol in symbols}, f"snapshot:{snapshot_id}"
    last = date.fromisoformat(before) - timedelta(days=1)
    begin = last - timedelta(days=window * pool_settings()["calendar_multiplier"])
    if preset := candidate["evidence"].get("research_preset"):
        from .preset_history import PresetHistory

        saved, _ = load_preset_pool(candidate["market"], preset["id"])
        source = PresetHistory(saved, begin.isoformat(), last.isoformat(), "none")
        history = {}
        for number, (symbol, detail) in enumerate(source.prepare(symbols, check), start=1):
            history[symbol] = detail["kline"]
            if progress is not None:
                progress(number / len(symbols), desc=f"读取历史行情 {number}/{len(symbols)}")
        return history, source.source
    data = DataSourceManager(market=candidate["market"])
    if data.is_mock:
        raise ValueError("自动筛选需要真实历史行情或已导入的真实行情快照")
    history = {}
    for index, symbol in enumerate(symbols):
        check()
        if progress is not None:
            progress(index / len(symbols), desc=f"读取历史行情 {index + 1}/{len(symbols)}")
        try:
            history[symbol] = backtest_history.load_history(data, symbol, begin.isoformat(), last.isoformat(), "none")[
                "kline"
            ]
        except PageCancelled:
            raise
        except Exception:
            history[symbol] = []
    return history, data.source_name


def screen_candidates(candidate, before, rule, window, top_n, snapshot_id=None, progress=None, history_loader=None):
    settings = pool_settings()
    if len(candidate["rows"]) > settings["max_candidates"]:
        raise ValueError("候选池超出自动筛选上限，请手动选择标的")
    if not before or date.fromisoformat(before) > date.today():
        raise ValueError("请先填写有效的回测或训练开始日期")
    if candidate["evidence"].get("membership_as_of") and candidate["before"] != before:
        raise ValueError("开始日期已变更，请重新加载历史成分")
    if (
        rule not in settings["rules"]
        or not 1 <= window <= settings["max_window"]
        or not 1 <= top_n <= settings["max_candidates"]
    ):
        raise ValueError("请选择有效的规则、观察窗口和数量")
    if history_loader:
        history, source = history_loader(candidate, before, window)
    else:
        history, source = ranking_history(candidate, before, window, snapshot_id, progress)
    ranks = rank_pool(history, before, rule, window)
    if not ranks:
        raise ValueError("该规则在截止日期前没有足够的可用行情")
    selected = [symbol for symbol, _ in ranks[:top_n]]
    provenance = {
        "rule": rule,
        "window": window,
        "top_n": top_n,
        "history_source": source,
        "eligible_count": len(ranks),
        "candidate_count": len(candidate["rows"]),
    }
    if rule in {"liquidity", "composite"}:
        provenance["liquidity_measure"] = "turnover_or_close_times_volume"
    return selected, dict(ranks), provenance


def freeze_pool(candidate, selected, before, rule=None):
    names = dict(candidate["rows"])
    if any(symbol not in names for symbol in selected) or not selected:
        raise ValueError("请选择至少一个候选证券")
    evidence: dict[str, Any] = {
        "market": candidate["market"],
        "source": candidate["source"],
        "before": before or None,
        "symbols": list(dict.fromkeys(selected)),
        **candidate["evidence"],
    }
    if rule:
        evidence["screen"] = rule
    evidence["sha256"] = hashlib.sha256(json.dumps(evidence, sort_keys=True).encode()).hexdigest()
    return evidence


def verified_pool(payload, market, start_date, end_date=None):
    if payload is None:
        return None
    if not isinstance(payload, dict) or payload.get("market") != market:
        raise ValueError("应用的股票池与运行市场不一致")
    snapshot = dict(payload)
    identity = snapshot.pop("sha256", "")
    if not isinstance(snapshot.get("symbols"), list) or not snapshot["symbols"]:
        raise ValueError("请选择至少一只证券")
    if hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest() != identity:
        raise ValueError("股票池快照校验失败")
    if snapshot.get("before") and snapshot["before"] != start_date:
        raise ValueError("运行起始日期已变化，请重新应用股票池")
    if end_date and snapshot.get("research_preset"):
        preset_dates(snapshot["research_preset"], start_date, end_date)
    return payload
