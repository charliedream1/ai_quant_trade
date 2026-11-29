"""Rank a bounded universe from observations available before a cutoff."""

from math import isfinite
from statistics import fmean, pstdev


def _scores(rows, before, window):
    prices = {str(row["date"])[:10]: row for row in rows if row.get("date") and str(row["date"])[:10] < before}
    sample = [prices[day] for day in sorted(prices)[-window - 1 :]]
    if len(sample) <= window:
        return {}
    closes = [float(row.get("close") or 0) for row in sample]
    if any(not isfinite(close) or close <= 0 for close in closes):
        return {}
    returns = [current / prior - 1 for prior, current in zip(closes, closes[1:], strict=False)]
    traded_values = [
        float(row.get("amount") or 0) or close * float(row.get("volume") or 0)
        for row, close in zip(sample[1:], closes[1:], strict=True)
    ]
    result = {"momentum": closes[-1] / closes[0] - 1, "low_volatility": pstdev(returns)}
    if all(isfinite(amount) and amount > 0 for amount in traded_values):
        result["liquidity"] = fmean(traded_values)
    return result


def rank_pool(history, before, rule, window):
    rows = {symbol: _scores(values, before, window) for symbol, values in history.items()}
    if rule != "composite":
        ranked = [
            (symbol, scores[rule])
            for symbol, scores in rows.items()
            if rule in scores and (rule != "momentum" or scores[rule] > 0)
        ]
        return sorted(ranked, key=lambda row: (row[1] if rule == "low_volatility" else -row[1], row[0]))
    eligible = {symbol: scores for symbol, scores in rows.items() if len(scores) == 3}
    ranks: dict[str, int] = dict.fromkeys(eligible, 0)
    for key in ("liquidity", "momentum", "low_volatility"):
        direction = 1 if key == "low_volatility" else -1
        ordered = sorted(eligible, key=lambda symbol: (direction * eligible[symbol][key], symbol))
        for index, symbol in enumerate(ordered):
            ranks[symbol] += index
    return sorted(ranks.items(), key=lambda row: (row[1], row[0]))
