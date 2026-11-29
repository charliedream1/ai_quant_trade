# Strategy Experiment Lifecycle and Attribution

Date 2026-11-29 (UTC+08:00).

## Experiment scope

Expose market, dataset or saved data snapshot, named stock pool or eligible
symbols, dates, benchmark, and execution costs before a run in the graphical
workshop and Qlib Lab. Filter markets and pools by the selected provider and
engine capabilities. Record the resolved universe, data version, dates, fees,
and strategy version. Existing runs retain their recorded scope. Validate
calendar coverage, market membership, and price history before submitting.

Supervised and reinforcement learning runs use ordered train, validation,
and test periods. Fit preprocessing and parameters on training observations.
Account for label horizons at split boundaries. Use validation for model or
policy selection, then evaluate a frozen artifact on the test period. Preserve
the current rolling training mode in the workshop as an explicit option with
its own dates and fit evidence. Training and backtest records should link to
the artifact and show actual fit, cache reuse, progress, and cancellation.

## Strategy families

| Family | First implementation and entry points |
| --- | --- |
| Statistical and rules | Expose existing momentum, trend, mean reversion, and multi-factor strategies. Run without a training step. Add a Qlib rule-signal path using dated historical prices. |
| Machine learning | Reuse Ridge and LightGBM, with model fit, frozen signal, and replay where supported. Display dependency and data requirements for optional models. |
| Deep learning | Expose the existing MLP in both workflows where its runtime passes. Record fitted artifact, feature contract, and sample counts. |
| Reinforcement learning | Add a research-only discrete allocation policy with state from past prices and current holdings, a bounded action set, after-cost rewards, and a frozen policy for the test period. Compare with a fixed allocation baseline. |
| Large model Agent | Reuse the existing Agent research and decision replay contracts. Historical evaluations bind to saved, dated decisions and evidence. Display coverage and contribution, including dates with no valid decision. |
| Portfolio construction | Expose equal weight, inverse volatility, risk parity, HRP, and minimum variance where inputs suffice. Add a core-satellite portfolio template with explicit budgets and turnover limits. |

Qlib Lab uses its own dataset and strategy contracts. The workshop retains its
composition engine for rule graphs, Agent stages, and multi-sleeve portfolios.
Show which features each engine can execute and link to the appropriate entry
point from both pages. [Qlib portfolio strategy](https://qlib.readthedocs.io/en/latest/component/strategy.html)

## Backtest results and attribution

Provide a result view with net and gross return, benchmark and excess return,
drawdown, turnover, costs, and available exposure. Use the same date interval
and benchmark convention throughout. Derive contributions by security and
sleeve from executed holdings, fills, and relevant cash flows. Show any
reconciliation residual and label unavailable evidence. Qlib can show
benchmark-relative results and fee drag from its daily report. Security
attribution requires its position history and matching prices. Persist the
metrics and calculation inputs as downloadable artifacts.

## Acceptance

Exercise the normal browser paths on Windows. Select different datasets,
markets and pools, and verify the resolved scope in persisted records. Run
rule-only, supervised, deep, reinforcement learning, Agent replay, and
combined portfolio cases with inspectable inputs. Check out-of-sample
boundaries and reconcile return and cost to an independent calculation. Test
empty coverage, incompatible artifacts, missing dependencies, and cancellation.
Verify real market data paths separately from deterministic test fixtures and
record the source and conditions for each. [Qlib experiment records](https://qlib.readthedocs.io/en/latest/component/recorder.html)

## Real data portfolio check

The baseline core-satellite template ran on mainland Chinese ETFs from
January 2 through June 30, 2025. Its archived input combined unadjusted
Tencent and Eastmoney daily observations, public distribution histories,
and dated exchange notices. The portfolio returned −0.68% net against
+6.62% for the fixed initial-universe total-return benchmark. Estimated
execution costs reduced return by 0.12 percentage points. The core sleeve
earned CNY 3,927.31 and the satellite lost CNY 10,702.53. Both security and
sleeve P&L reconciled to account equity within CNY 0.000001.

## Windows browser acceptance

The workshop trained LightGBM, XGBoost, and MLP on a six-stock fixture.
Each model used 354 mature training observations and 174 validation
observations. The test run reused all three fitted artifacts and
reconciled its security P&L within CNY 0.000001.

The Qlib Lab browser runs used a deterministic Qlib dataset
registered as a mainland China market with a selected instrument
pool. They covered direct momentum, Ridge, PyTorch MLP, and Q-learning,
with separate out-of-sample portfolio runs for the trained signals.
Qlib attribution reports benchmark and fee effects. The workshop
provides security and sleeve attribution. Historical Agent coverage
was checked against archived replay fixtures.

## Small real-data acceptance

The Windows run used four mainland Chinese ETFs (510300, 512010, 512480,
and 515030). The 1,932 unadjusted OHLCV observations from July 3, 2023
through June 30, 2025 matched 12 archived source files. The run used the
2024 sessions for training, the first quarter of 2025 for validation, and
the 60 sessions of the second quarter of 2025 for the out-of-sample
backtest.

The graphical workshop trained the three-model ranking ensemble on the
four-ETF pool. Each model used 964 mature training and 224 validation
observations. The browser backtest reused all three artifacts and executed
20 fills, returning −0.96% net. The core-satellite template executed two
fills and returned −0.44% net on the same snapshot. Both runs used a
fixed initial-universe total-return benchmark of +0.06%, and the security
and sleeve P&L reconciled within CNY 0.000001.

Qlib used raw closing prices and the 510300 price return as the benchmark.
The conversion used close as the VWAP proxy because the archive lacked
traded amount. Qlib 0.9.7 raised a calendar index error when the input ended
on the requested last backtest day. The repeat run included July 1 and
July 2 in the provider calendar and kept the evaluation through June 30.

| Qlib workflow | Net return | Fee drag in percentage points |
| --- | ---: | ---: |
| Momentum, equal-weight | −0.005% | 0.081 |
| Ridge, rank-weight | −0.362% | 1.701 |
| PyTorch MLP, rank-weight | −3.175% | 1.532 |
| Q-learning, positive-score rank-weight | −1.512% | 1.145 |

All four runs exported 60 daily rows. Independent compounding matched the
exported net returns within 0.000000001 and the 510300 price benchmark
within 0.000001. The benchmark returned −0.050%. The Q-learning run used
240 training rewards and 55 validation rewards.
