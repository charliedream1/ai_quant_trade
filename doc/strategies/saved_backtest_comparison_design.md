# Saved Backtest Comparison

The backtest comparison panel loads completed ordinary backtests, Strategy
Workshop runs, and Qlib experiments. The catalogue shows the strategy,
version, engine, market, dates, and run identifier. Existing backtests
already have persistent database records or filesystem artifacts.

Compare normalized net equity, drawdown, cumulative and annualized return,
volatility, Sharpe, and benchmark-relative metrics on common observation
dates. Rebase at the first common closing value. Full-run trading and
execution metrics remain available alongside the common-window results.
Display the dates, observation count, and scope differences.

Use a benchmark saved with each run or select a public index for the market.
The public series uses historical closing prices and a date-keyed local
cache. A coverage warning identifies missing observations. Limit the public
benchmark to the same market as the selected strategies.

Verify that older saved results reopen, same-name strategy versions stay
distinct, unavailable metrics remain blank, and the comparison uses saved
results without submitting new strategy jobs.

## Acceptance

Chromium selected two saved versions of the same allocation strategy and
the CSI 300 using archived ETF prices. The result aligned 21 observations
from March 3 through March 31, 2025. The comparison left both run records
intact and issued no new strategy job.

A subsequent Windows check ran one ordinary stock backtest, two versions of
the workshop portfolio, and one Qlib rule backtest on historical market data.
After restarting the web service, Chromium loaded all four records and
switched from each run's saved benchmark to the CSI 300. The common window
contained ten closes from April 14 through April 25, 2025. Independent
calculations matched the displayed return, maximum drawdown, and excess
return for each run. The CSI 300 rose 0.74% over the window. The saved run
counts stayed at one ordinary, two workshop, and one Qlib record.
