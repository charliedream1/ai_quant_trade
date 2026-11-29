# Simulation Execution Assumptions

## Account and order behavior

Use one fee resolver for daily backtests and new manual accounts. A mainland
stock account starts with 3 basis points of commission on each side, a CNY 5
minimum per order, 5 basis points of adverse slippage, and the dated
tax and transfer schedules. A newly bought A-share position is unavailable for
sale on the same market date. The market or product determines settlement
assumptions for other accounts. Keep the resolved configuration with the
account and record the reference price, fees by category, and slip for every
new fill. Existing manual accounts with an empty fee snapshot retain their
original execution assumptions.

Use the latest eligible quote for manual orders and keep the limit price as
an execution constraint. Expire remaining day orders when matching runs on a
later market date. Daily workshop runs continue to model partial fills and
apply the exchange constraint known at execution time. Report incomplete
order counts and the unfilled amount whenever orders have a reference price
and remaining quantity.

## Qlib and scenario comparison

Expose fees, minimum per-fill cost, adverse price slippage, fill timing, and
volume participation in the guided Qlib Lab. The default volume cap is 1%
of the previous 20 trading sessions' average volume. Calculate opening price
thresholds from the previous close and the current opening price. The
Q-learning policy uses the following close to match its training reward.
Qlib requires a trading session in the registered calendar after the last
backtest date. Validate the date before starting a worker.

Compare 5, 10, and 20 basis points at fixed fees, portfolio settings, and data.
The workshop provides scenario presets. Qlib applies slippage in the fill
price and reports explicit fees in the daily series.

## Model coverage

Archive-backed workshop research uses observed prices and dated corporate
actions when available. Cash proceeds are immediately available in the
current book. A broker-specific cash release schedule, queue simulation, and
market impact estimated from real order-level observations require separate
execution data and validation.

## Windows acceptance

The sensitivity check used four archived ETFs over the 60 sessions in the
second quarter of 2025. It kept each engine's fee, data, and portfolio
settings fixed while varying slippage.

| Engine and strategy | 5 bps | 10 bps | 20 bps |
| --- | ---: | ---: | ---: |
| Qlib momentum, next close | +0.8542% | +0.7892% | +0.6600% |
| Workshop core-satellite, next open | −0.4413% | −0.4801% | −0.5561% |

The Qlib next-open case also ran at 5 basis points and returned +0.2513%.
The workshop recorded 27 incomplete orders at each setting and reconciled
security and sleeve P&L within CNY 0.000001. A separate browser simulation
created a paper account with custom costs, placed a buy order, and checked
its recorded fees, slippage, and sale eligibility.
