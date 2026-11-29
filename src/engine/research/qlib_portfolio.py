"""Long-only Qlib portfolio presets driven by recorded prediction scores."""

import numpy as np
import pandas as pd
from qlib.backtest.decision import TradeDecisionWO  # type: ignore[import-not-found]
from qlib.contrib.strategy import WeightStrategyBase  # type: ignore[import-not-found]


class RankedPortfolioStrategy(WeightStrategyBase):
    """Allocate to the strongest finite scores using equal or rank weights."""

    def __init__(self, *, topk, weighting="equal", frequency="daily", minimum_score=None, **kwargs):
        super().__init__(**kwargs)
        if isinstance(topk, bool) or not isinstance(topk, int) or topk < 1:
            raise ValueError("topk must be a positive integer")
        if weighting not in {"equal", "rank"} or frequency not in {"daily", "weekly"}:
            raise ValueError("Unknown ranking weights or rebalance frequency")
        self.topk = topk
        self.weighting = weighting
        self.frequency = frequency
        self.minimum_score = minimum_score
        self._last_rebalance_week = None

    def generate_target_weight_position(self, score, current, trade_start_time, trade_end_time):
        values = score.iloc[:, 0] if isinstance(score, pd.DataFrame) else score
        values = values[np.isfinite(values)]
        if self.minimum_score is not None:
            values = values[values > self.minimum_score]
        selected = values.sort_index().sort_values(ascending=False, kind="stable").head(self.topk)
        count = len(selected)
        if not count:
            return {}
        weights = np.arange(count, 0, -1) if self.weighting == "rank" else np.ones(count)
        return dict(zip(selected.index, weights / weights.sum(), strict=True))

    def generate_trade_decision(self, execute_result=None):
        if self.frequency == "daily":
            return super().generate_trade_decision(execute_result)
        trade_start, _ = self.trade_calendar.get_step_time(self.trade_calendar.get_trade_step())
        year, week, _ = trade_start.isocalendar()
        key = (year, week)
        if self._last_rebalance_week == key:
            return TradeDecisionWO([], self)
        decision = super().generate_trade_decision(execute_result)
        if decision.get_decision():
            self._last_rebalance_week = key
        return decision
