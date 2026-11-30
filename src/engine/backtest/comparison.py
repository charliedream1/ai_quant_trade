"""Compute comparable metrics from existing, independently saved curves."""

from math import isfinite, sqrt
from statistics import mean, stdev

import requests

from src.core.logger import get_logger

from .benchmark_history import index_choices, index_closes
from .config import backtest_config
from .saved_runs import load_saved_run

LOG = get_logger("backtest.comparison")


def _values(curve, field):
    values = curve.get(field) or []
    dates = curve.get("dates") or []
    if len(dates) != len(values):
        return {}
    return {
        str(day)[:10]: float(value)
        for day, value in zip(dates, values, strict=True)
        if isinstance(value, (int, float)) and isfinite(value) and value > 0
    }


def _rebase(curve, dates):
    base = curve[dates[0]]
    return [curve[day] / base for day in dates]


def _returns(levels):
    return [right / left - 1 for left, right in zip(levels, levels[1:], strict=False)]


def _deviation(values):
    return stdev(values) if len(values) > 1 else None


def _drawdown(levels):
    peak = levels[0]
    result = []
    for level in levels:
        peak = max(peak, level)
        result.append(level / peak - 1)
    return result


def _metrics(levels, drawdown, benchmark, annual_sessions):
    returns = _returns(levels)
    cumulative = levels[-1] - 1
    sigma = _deviation(returns)
    metrics = {
        "return": cumulative,
        "annual_return": levels[-1] ** (annual_sessions / len(returns)) - 1,
        "drawdown": min(drawdown),
        "volatility": sigma * sqrt(annual_sessions) if sigma is not None else None,
        "sharpe": mean(returns) / sigma * sqrt(annual_sessions) if sigma else None,
    }
    if benchmark:
        active = [a - b for a, b in zip(returns, _returns(benchmark), strict=True)]
        active_sigma = _deviation(active)
        metrics.update(
            benchmark_return=benchmark[-1] - 1,
            excess_return=cumulative - (benchmark[-1] - 1),
            tracking_error=active_sigma * sqrt(annual_sessions) if active_sigma is not None else None,
            information_ratio=mean(active) / active_sigma * sqrt(annual_sessions) if active_sigma else None,
        )
    return metrics


def _benchmark_choice(market, key, dates):
    if not key:
        return "", {}, ""
    label = index_choices(market).get(key, "")
    if not label:
        raise ValueError("请选择同一市场的有效大盘基准")
    try:
        closes = index_closes(market, key, dates)
    except (requests.RequestException, OSError, ValueError, KeyError, TypeError) as exc:
        LOG.warning("Benchmark history unavailable | market={} index={} error_type={}", market, key, type(exc).__name__)
        return label, {}, f"{label}历史行情暂不可用，仍可对比策略"
    if set(dates) - closes.keys():
        missing = len(set(dates) - closes.keys())
        return label, {}, f"{label}缺少 {missing} 个共同交易日的收盘价，仍可对比策略"
    return label, closes, ""


def _full_run_metrics(metrics):
    return {
        "trades": metrics.get("trade_count"),
        "turnover": metrics.get("turnover_rate", metrics.get("turnover_ratio", metrics.get("turnover"))),
        "fees": metrics.get("total_execution_cost", metrics.get("commission_paid")),
        "fee_drag": metrics.get("fee_drag"),
        "win_rate": metrics.get("win_rate"),
        "profit_factor": metrics.get("profit_factor"),
        "unfilled": metrics.get("unfilled_order_count"),
    }


def compare_saved_runs(keys, market, benchmark=""):
    config = backtest_config()["comparison"]
    keys = list(dict.fromkeys(keys or []))
    if not 1 <= len(keys) <= config["max_runs"]:
        raise ValueError(f"请选择 1 至 {config['max_runs']} 个已完成记录")
    runs = [load_saved_run(key) for key in keys]
    if any(run.market and run.market != market for run in runs):
        raise ValueError("所选回测包含不同市场")
    if benchmark and any(not run.market for run in runs):
        raise ValueError("部分旧回测缺少市场信息，请使用记录中保存的基准")
    curves = [_values(run.curve, "equity") for run in runs]
    dates = sorted(set.intersection(*(set(curve) for curve in curves)))
    if len(dates) < 2:
        raise ValueError("所选回测至少需要两个共同交易日")
    common_set = set(dates)
    for curve in curves:
        if common_set != {day for day in curve if dates[0] <= day <= dates[-1]}:
            raise ValueError("所选回测在共同区间内的交易日期不一致")
    label, public, warning = _benchmark_choice(market, benchmark, dates)
    if not benchmark and len({run.benchmark_label for run in runs}) > 1:
        warning = "所选记录保存的基准不同，各行超额收益使用对应基准"
    common_benchmark = _rebase(public, dates) if public else []
    summaries = []
    for run, curve in zip(runs, curves, strict=True):
        levels = _rebase(curve, dates)
        drawdown = _drawdown(levels)
        local = _values(run.curve, "benchmark") if not benchmark else {}
        local_benchmark = _rebase(local, dates) if local and common_set <= local.keys() else []
        summaries.append(
            {
                "label": run.label,
                "version": run.version,
                "engine": run.engine,
                "scope": run.scope,
                "equity": levels,
                "drawdown": drawdown,
                "saved_benchmark": local_benchmark,
                "benchmark_label": label if benchmark else run.benchmark_label,
                "metrics": _metrics(levels, drawdown, common_benchmark or local_benchmark, config["annual_sessions"]),
                "full_run": _full_run_metrics(run.metrics),
            }
        )
    return {
        "dates": dates,
        "runs": summaries,
        "benchmark": common_benchmark,
        "benchmark_label": label,
        "warning": warning,
    }
