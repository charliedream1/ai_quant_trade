# Factor Monitoring and Qlib

Find **Strategy Construction → Factor Research → Factor Monitoring**. The monitor evaluates existing price and volume factors on a selected security universe.

Select a built-in index, a resource pool, a watchlist, current simulated holdings or custom symbols. Provide the required ID for resource pools or holdings. Set the observation date and optional history membership version or comparison universe. Run monitoring with either the built-in backend or Qlib.

Read the requested and loaded counts first, then inspect Rank IC, rolling ICIR, quantile returns and coverage alerts. An expired membership leaves the latest cross-section empty and retains earlier valid observations. Repeating the same query can reuse its cache. Qlib operates in an isolated interpreter and reports setup failures when explicitly selected.

## Guided Qlib experiments {#guided-qlib-experiments}

In the Qlib Lab, register a supported dataset, apply its native universe and review the suggested trading-day splits. Choose a model, train it, then evaluate the completed signal within its test period. A rule signal can run without training. The Strategy Research Workbench saves the stages and comparisons under one experiment. [Workbench](strategy_workbench.md) · [Monitoring principles](../principles/factor_monitoring.md)
