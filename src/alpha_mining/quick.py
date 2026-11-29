"""Preview a bounded mining run and start it through the existing research lifecycle."""

from datetime import date
from importlib.util import find_spec

from src.data import DataSourceManager
from src.data.backtest_history import load_history
from src.engine.backtest.pools import verified_pool
from src.engine.execution.config import resolve_costs

from .config import config, invalid, policy
from .factors import historical_financial
from .research import split_dates


def quick_config(service, dataset_id, preset, first, last, horizon, costs, market, selection=None):
    cfg = config()
    profile = cfg["mining_presets"].get(preset)
    if not profile:
        raise invalid("请选择已登记的挖掘预设")
    who = int(dataset_id) if dataset_id else None
    source = service.store.get("alpha_datasets", who) if who else None
    if source and source["kind"] != "market":
        raise invalid("因子挖掘需要行情数据")
    market = source["payload"]["market"] if source else market
    if market not in {"CN", "US"}:
        raise invalid("因子研究支持 CN 或 US 行情")
    first = date.fromisoformat(first).isoformat() if first else None
    last = date.fromisoformat(last).isoformat() if last else None
    if last and last > date.today().isoformat():
        raise invalid("研究结束日期不能晚于今天")
    if first and last and first > last:
        raise invalid("研究结束日期不能早于开始日期")
    selection = verified_pool(selection, market, first)
    if not source and not (selection and first and last):
        raise invalid("请选择行情数据集，或应用股票池并填写历史起止日")
    horizon = int(horizon)
    overrides = {
        "horizon": horizon,
        "embargo_sessions": max(cfg["policy"]["embargo_sessions"], horizon),
        "block_sessions": max(cfg["policy"]["block_sessions"], horizon),
    }
    rules = policy(overrides)
    dependencies = {"lightgbm": "lightgbm", "xgboost": "xgboost"}
    dependency = dependencies.get(preset) if profile["kind"] == "local" or profile.get("local_model") else None
    if preset in {"lasso", "elastic_net", "mlp"}:
        dependency = "sklearn"
    if dependency and find_spec(dependency) is None:
        raise invalid(f"该预设需要 {dependency} 依赖")
    history = {}
    if source:
        raw = source["payload"]["history"]
        symbols = selection["symbols"] if selection else sorted(raw)
        if set(symbols) - raw.keys():
            raise invalid("股票池包含当前归档没有覆盖的证券")
        history = {
            symbol: [
                row for row in raw[symbol] if (not first or first <= row["date"]) and (not last or row["date"] <= last)
            ]
            for symbol in symbols
        }
        if any(len(rows) < 2 for rows in history.values()):
            raise invalid("选择的区间中有标的缺少行情")
    else:
        symbols = selection["symbols"]
    if len(symbols) > cfg["limits"]["max_assets"]:
        raise invalid("股票池超出研究证券数量上限")
    if len(symbols) < rules["min_assets"]:
        raise invalid(f"该研究需要至少 {rules['min_assets']} 只证券")
    dates = sorted({row["date"] for rows in history.values() for row in rows})
    splits = split_dates(dates, rules) if dates else {}
    fees = resolve_costs({"profile": costs})
    preview = {
        "preset": profile["label"],
        "market": market,
        "symbols": symbols,
        "data_source": source["payload"]["source"] if source else "dated market provider",
        "splits": {key: {"start": days[0], "end": days[-1], "sessions": len(days)} for key, days in splits.items()},
        "horizon": horizon,
        "fields": [
            field
            for field in cfg["fields"]
            if field not in cfg["fundamental_fields"]
            or (
                source
                and any(
                    historical_financial(row, field)
                    for name in symbols
                    for row in source["payload"]["metadata"].get(name, {}).get("financials", [])
                )
            )
        ],
        "model_dependency": dependency,
        "costs": {
            key: fees[key] for key in ("profile", "buy_commission_rate", "sell_commission_rate", "slippage_rate")
        },
        "requires_model": profile["kind"] == "agent",
    }
    return preview, source, history, overrides, selection


def start_quick(service, *, dataset_id, preset, first, last, horizon, costs, market, selection, slots, budget, model):
    preview, source, history, overrides, selection = quick_config(
        service, dataset_id, preset, first, last, horizon, costs, market, selection
    )
    market = preview["market"]
    if source:
        data = {**source["payload"], "history": history}
        provenance = {**source["provenance"], "parent_dataset_digest": source["digest"]}
    else:
        provider = DataSourceManager(market=market)
        if provider.is_mock:
            raise invalid("股票池下载研究需要真实行情模式")
        data = {
            "market": market,
            "source": provider.source_name,
            "is_mock": False,
            "history": {
                symbol: load_history(provider, symbol, first, last, "none")["kline"] for symbol in preview["symbols"]
            },
        }
        provenance = {"verified": False, "method": "dated_market_provider_import"}
    if selection:
        provenance["pool_snapshot"] = selection
    split_dates(sorted({row["date"] for rows in data["history"].values() for row in rows}), policy(overrides))
    category = preview["requires_model"]
    if category and (not model or int(budget or 0) < 1):
        raise invalid("请选择大模型和调用预算")
    dataset = service.register_dataset(preview["preset"], "market", data, provenance)
    study = service.create(
        {
            "name": preview["preset"],
            "mode": "alpha",
            "dataset_id": dataset["id"],
            "market": market,
            "batch_size": int(slots),
            "policy": overrides,
            "mining_preset": preset,
            "execution_costs": {"profile": costs},
            "model_call_budget": int(budget) if category else 0,
            "models": {"default": model} if category else {},
        }
    )
    return service.start(study["id"], "discover")
