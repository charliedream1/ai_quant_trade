"""Declared ETF, sector-breadth and dated financial research methods."""

import numpy as np

from src.strategy.composition.contracts import Frame, Observation
from src.strategy.research_data.config import research_config

COMPONENTS = {"etf_momentum", "sector_breadth", "financial_score"}


def validate(component: str, params: dict) -> None:
    if component == "etf_momentum":
        windows, weights = params["windows"], params["weights"]
        if (
            not windows
            or len(windows) != len(weights)
            or any(type(w) is not int or w < 2 or w > research_config()["limits"]["max_bars"] for w in windows)
            or any(type(w) not in {int, float} or not np.isfinite(w) or w < 0 for w in weights)
            or sum(weights) <= 0
            or params["trend_window"] < 2
        ):
            raise ValueError("ETF momentum needs aligned positive windows and finite weights")
    elif component == "financial_score":
        if (
            params["style"] not in research_config()["styles"]
            or not 0 < params["min_coverage"] <= 1
            or params["min_assets"] < 2
        ):
            raise ValueError("Unknown financial style or coverage policy")
    elif component == "sector_breadth":
        if not 0 <= params["minimum_breadth"] <= 1 or params["window"] < 2:
            raise ValueError("Invalid sector breadth policy")


def evaluate(
    component: str, symbols: list[str], frame: Frame, params: dict, contract: dict | None = None
) -> dict[str, Observation]:
    if component == "financial_score":
        return _financial(symbols, frame, params, contract)
    result = {}
    for symbol in symbols:
        rows = frame.history.get(symbol, ())
        close = np.asarray([float(row["close"]) for row in rows])
        meta = frame.metadata.get(symbol, {})
        required = (
            max([params["trend_window"], *params["windows"]]) + 1
            if component == "etf_momentum"
            else params["window"] + 1
        )
        if len(close) < required or not rows or rows[-1]["date"] != frame.as_of or np.any(close <= 0):
            result[symbol] = Observation(symbol, None, "unknown", "history")
            continue
        if component == "etf_momentum":
            returns = [float(close[-1] / close[-window - 1] - 1) for window in params["windows"]]
            value = float(np.average(returns, weights=params["weights"]))
            trend = float(close[-1] / np.mean(close[-params["trend_window"] :]) - 1)
            passed = value >= params["min_return"] and trend >= params["min_trend"]
            result[symbol] = Observation(
                symbol,
                value,
                "pass" if passed else "reject",
                "multi_horizon_momentum",
                {
                    "returns": returns,
                    "windows": params["windows"],
                    "trend_gap": trend,
                    "asset_class": meta.get("asset_class"),
                    "timing": "completed_close_next_open",
                },
            )
        else:
            if not meta.get("sector"):
                result[symbol] = Observation(symbol, None, "unknown", "unknown_sector")
                continue
            value = float(close[-1] / close[-params["window"] - 1] - 1)
            result[symbol] = Observation(
                symbol,
                value,
                evidence={"sector": meta["sector"], "above_trend": bool(close[-1] > close[-params["window"] :].mean())},
            )
    if component == "sector_breadth":
        groups: dict[str, list[Observation]] = {}
        for row in result.values():
            if row.status == "pass":
                groups.setdefault(row.evidence["sector"], []).append(row)
        score = {key: float(np.mean([r.value for r in members])) for key, members in groups.items()}
        breadth = {
            key: sum(r.evidence["above_trend"] for r in members) / len(members) for key, members in groups.items()
        }
        keep = set(
            sorted(
                [key for key in groups if breadth[key] >= params["minimum_breadth"]], key=lambda key: (-score[key], key)
            )[: params["top_groups"]]
        )
        result = {
            s: Observation(
                s,
                r.value,
                r.status if r.status != "pass" else "pass" if r.evidence["sector"] in keep else "reject",
                r.reason,
                {**r.evidence, "sector_breadth": breadth.get(str(r.evidence.get("sector") or ""))},
            )
            for s, r in result.items()
        }
    return result


def _financial(symbols: list[str], frame: Frame, params: dict, contract: dict | None = None) -> dict:
    cfg = research_config()
    weights = contract["weights"] if contract else cfg["styles"][params["style"]]
    metrics = contract["metrics"] if contract else cfg["financial_metrics"]
    available, missing = {}, {}
    for symbol in symbols:
        record = frame.metadata.get(symbol, {}).get("financial")
        values = (record or {}).get("values", {})
        if (
            not record
            or record.get("historical_pit_eligible") is not True
            or any(values.get(key) is None for key in weights)
        ):
            missing[symbol] = Observation(symbol, None, "unknown", "missing_pit_financials")
            continue
        if any(not np.isfinite(values[key]) for key in weights):
            raise ValueError("Financial scoring rejects nonfinite inputs")
        available[symbol] = record
    if len(available) < params["min_assets"] or len(available) / max(len(symbols), 1) < params["min_coverage"]:
        raise ValueError("Insufficient dated financial coverage; current financial snapshots cannot substitute")
    scores = dict.fromkeys(available, 0.0)
    for key, weight in weights.items():
        values = {s: r["values"][key] * metrics[key]["direction"] for s, r in available.items()}
        for symbol, value in values.items():
            rank = (sum(v < value for v in values.values()) + (sum(v == value for v in values.values()) - 1) / 2) / (
                len(values) - 1
            )
            scores[symbol] += rank * weight
    rejected = {
        s
        for s, record in available.items()
        if params["style"] == "dividend"
        and (
            record["values"]["dividend_yield"] <= 0
            or record["values"]["dividend_coverage"] < params["minimum_dividend_coverage"]
        )
    }
    return {
        **missing,
        **{
            s: Observation(
                s,
                float(score),
                status="reject" if s in rejected else "pass",
                reason="dividend_sustainability" if s in rejected else "pit_financial_score",
                evidence={
                    "style": params["style"],
                    "financial_id": available[s]["id"],
                    "available_at": available[s]["available_at"],
                    "source": available[s]["source"],
                    "report_period": available[s]["report_period"],
                    "metric_weights": weights,
                },
                family="fundamental",
            )
            for s, score in scores.items()
        },
    }
