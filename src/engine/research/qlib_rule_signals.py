"""Point-in-time Qlib signals for rule and discrete allocation experiments."""

import pandas as pd
from qlib.data import D  # type: ignore[import-not-found]

from src.engine.research.allocation_learning import allocations, fit_policy


def build_signals(recipe):
    pool, study = recipe["pool"], recipe["signal"]
    lookback = int(study["lookback"])
    expression = f"$close/Ref($close,{lookback})-1"
    panel = D.features(
        recipe.get("instruments") or D.instruments(pool),
        ["$close", expression],
        start_time=recipe["start"],
        end_time=recipe["end"],
    ).rename(columns={"$close": "close", expression: "trend"})
    panel = panel.dropna().sort_index()
    days = panel.index.get_level_values("datetime")
    if panel.empty:
        raise ValueError("The selected universe has no usable signal history")
    if study["kind"] == "rule":
        sign = -1 if study["method"] == "reversion" else 1
        return panel[["trend"]].rename(columns={"trend": "score"}) * sign, None

    benchmark = (
        D.features([recipe["benchmark"]], ["$close", expression], start_time=recipe["start"], end_time=recipe["end"])
        .droplevel("instrument")
        .sort_index()
        .dropna()
    )
    # Qlib executes a signal on the following close. The newly chosen position earns
    # the return from that close to the close after it, with fees at the first close.
    target = benchmark["$close"].shift(-2) / benchmark["$close"].shift(-1) - 1

    def samples(period):
        first, last = period
        scope = pd.DataFrame({"trend": benchmark[expression], "reward": target}).loc[first:last].iloc[:-2].dropna()
        if len(scope) < study["min_samples"]:
            raise ValueError("The training or validation period has too few mature rewards")
        return scope["trend"].to_numpy(), scope["reward"].to_numpy()

    train, validation = (samples(recipe["periods"][phase]) for phase in ("train", "validation"))
    table, policy = fit_policy(train, validation, study, recipe["switch_cost"])
    first, last = recipe["periods"]["test"]
    test = benchmark.loc[first:last, expression]
    if test.empty:
        raise ValueError("The test period has no benchmark observations")
    signals = panel.loc[(days >= first) & (days <= last), ["trend"]].rename(columns={"trend": "score"})
    actions = pd.Series(allocations(test, table), index=test.index)
    invested = signals.index.get_level_values("datetime").map(actions).fillna(0).to_numpy(dtype=bool)
    # Keep ranking monotonic on invested dates and put the complete portfolio in cash otherwise.
    signals["score"] = (signals["score"].groupby(level="datetime").rank(pct=True)).where(invested, 0)
    return signals, {**policy, "training_samples": len(train[0]), "validation_samples": len(validation[0])}
