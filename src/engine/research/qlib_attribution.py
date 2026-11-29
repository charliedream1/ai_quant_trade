"""Reconcile Qlib's daily strategy, fee, and benchmark series."""

import pandas as pd


def portfolio_attribution(report):
    daily = (
        report[["return", "cost", "bench", "turnover"]]
        .astype(float)
        .rename(columns={"return": "gross_return", "cost": "fee_rate", "bench": "benchmark_return"})
    )
    if daily.empty or daily[["gross_return", "fee_rate", "benchmark_return"]].isna().any().any():
        raise ValueError("Portfolio report has incomplete strategy or benchmark returns")
    daily["net_return"] = daily["gross_return"] - daily["fee_rate"]
    daily["gross_equity"] = (1 + daily["gross_return"]).cumprod()
    daily["equity"] = (1 + daily["net_return"]).cumprod()
    daily["benchmark_equity"] = (1 + daily["benchmark_return"]).cumprod()
    daily["drawdown"] = daily["equity"] / daily["equity"].cummax().clip(lower=1) - 1
    last = daily.iloc[-1]
    gross, net, benchmark = (float(last[name] - 1) for name in ("gross_equity", "equity", "benchmark_equity"))
    summary = pd.DataFrame(
        [
            ("gross_return", gross),
            ("net_return", net),
            ("benchmark_return", benchmark),
            ("net_excess_return", net - benchmark),
            ("fee_drag", gross - net),
            ("reconciliation_residual", net - (benchmark + (gross - benchmark) - (gross - net))),
            ("max_drawdown", float(daily["drawdown"].min())),
            ("turnover", float(daily["turnover"].sum())),
        ],
        columns=["measure", "value"],
    )
    daily.index.name = "date"
    return summary, daily
