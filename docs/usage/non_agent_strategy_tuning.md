# Non-Agent Strategy Backtests and Tuning

Experiment date 2026-11-21 (UTC+08:00).

The study covers the 17 registered Strategy Workshop templates without Agent nodes. It exercises each template's existing signals, allocation, and execution logic. The two model ensembles train LightGBM, XGBoost, and MLP locally. Every run used the platform's `agent_mode: off` setting and recorded zero Agent model calls. The experiment preserves the complete candidate grid, including inactive and infeasible runs.

## Data and comparison windows

| Sample | Input | Parameter selection | Held-out evaluation |
| --- | --- | --- | --- |
| Cross-asset ETFs | 510300 equity, 511010 government bonds, 518880 gold, 511880 money-market ETF | 2024 H1 and H2, separate accounts | 2025-01-02 to 2025-12-31 |
| Sector ETFs | 512880 securities, 512010 healthcare, 515030 electric vehicles, 512480 semiconductors | Same ETF folds | Same 2025 holdout |
| Price, factor and model templates | Combined eight-ETF basket as a shared comparison universe | Same ETF folds | Same 2025 holdout |
| Financial, stock breadth and index enhancement | 600519, 000858, 300750, original FY2023 filings, dated valuations and distributions | 2024-05-06 to 2024-06-28 and 2024-07-01 to 2024-08-30 | 2024-09-02 to 2024-12-31 |

Tencent supplied unadjusted daily OHLCV for 2021–2025. The Shanghai Composite supplied 1,212 reference sessions. The healthcare and semiconductor funds each had one missing bar in 2021, outside the evaluated windows. The model input uses aligned dates. Eastmoney supplied ETF distributions. The issuer notices corrected the exchange ex-date and payment date for 511880. The stock sample uses the archived [original filing verification](strategy_backtest_validation.md). Its 2024 data has previously been inspected, so its holdout is chronological relative to this tuning exercise and carries weaker evidence than a newly collected prospective test. [2025 issuer notice](https://www.sse.com.cn/disclosure/fund/announcement/c/new/2025-12-26/511880_20251226_IIQW.pdf)

Each trial starts with CNY 1 million and up to 130 unscored warmup sessions, or 250 for model templates. Signals generated after the close can execute at a later open. The engine uses unadjusted prices for fills, lot and tick constraints, conservative T+1 simulation, and a prior-volume participation cap. The base case uses 3 basis points per side in commission and 5 basis points in adverse price slippage, plus the applicable stock tax, transfer rate, and minimum commission. The cost stress doubles the commission and slippage rates. It leaves statutory rates fixed. Cash earns zero. The ledger tracks distributions separately until payment. The reference is fully invested, cost-free, and uses the same fixed universe. [Exchange fund trading guide](https://www.szse.cn/www/investor/warning/t20210104_584079.html)

## Parameter selection

1. Evaluate the registered default for each template. Compare it with 10-, 20-, and 40-session rebalancing where applicable. Also test Top 1 and Top 3 for ETF rotation, and compare hierarchical risk parity with equal risk contribution and minimum variance for the risk allocation and volatility overlay templates. Change one parameter or portfolio method per candidate.
2. Require each candidate to complete both training folds and record at least three filled orders per fold. Rank eligible candidates by median net daily Sharpe annualized with 252 sessions, then by median net return and lower turnover. Retain the default when it passes the gate and is within 0.05 Sharpe of the highest candidate. When every candidate fails the gate, evaluate the default for reference.
3. For index enhancement, test turnover limits of 50%, 75%, and 100% alongside its 30% default. These variants diagnose the interaction between risk exits, re-entry, and the full-investment constraint. They change the mandate's permitted turnover.
4. Freeze the training choices before calculating held-out metrics. Evaluate the default and the frozen choice on the same dates and run the frozen choice under double commission and slippage. Each fold starts with fresh capital. For model templates, rolling fitting follows the template's own date and matured-label rules.

The first data check attempted earlier ETF scoring dates. The application's ETF cost schedule starts on 2023-08-28, so those attempted windows were excluded before selection. The final study uses a consistent fee profile across all scored ETF dates.

## Held-out performance

Returns are net of modeled execution costs. The ETF holdout contains 243 sessions and the stock holdout contains 80. A dash indicates that the strategy did not complete the full window.

| Template | Chosen from training | Default return | Chosen return | Chosen max drawdown | Chosen Sharpe | 2x costs | Equal-weight reference | Filled orders |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| etf_allocation | 40 sessions | -0.19% | -0.14% | -0.19% | -2.12 | -0.56% | 20.42% | 15 |
| etf_cross_asset_rotation | 40 sessions | 23.76% | 23.25% | -3.00% | 2.60 | 22.69% | 20.42% | 30 |
| etf_risk_allocation | 40 sessions | -0.06% | -0.21% | -0.30% | -1.99 | -0.89% | 20.42% | 15 |
| etf_volatility_overlay | 40 sessions | -0.30% | -0.21% | -0.30% | -1.99 | -0.89% | 20.42% | 15 |
| factor_equal | 10 sessions | 8.14% | 9.67% | -3.40% | 1.39 | 6.09% | 26.60% | 83 |
| factor_icir | 20 sessions | 4.52% | 15.73% | -4.33% | 1.65 | 14.48% | 26.60% | 49 |
| financial_dividend | 40 sessions | 3.43% | 2.56% | -4.94% | 0.70 | 2.45% | 25.15% | 10 |
| financial_quality | 40 sessions | -2.84% | -2.61% | -3.06% | -1.55 | -2.71% | 25.15% | 9 |
| financial_value | Default | 6.77% | 6.77% | -4.74% | 1.48 | 6.61% | 25.15% | 18 |
| index_enhancement | Index turnover 75% | -- | 2.71% | -8.78% | 0.49 | 2.34% | 25.15% | 28 |
| mean_reversion | 40 sessions | 4.24% | 4.65% | -2.07% | 0.88 | 4.53% | 26.60% | 10 |
| multi_sleeve | Default | 1.38% | 1.38% | -0.52% | 1.73 | 1.31% | 26.60% | 12 |
| rule_trend | 40 sessions | 3.97% | 6.03% | -4.54% | 0.92 | 7.22% | 26.60% | 31 |
| sector_breadth_rotation | Default | 9.02% | 9.02% | -4.42% | 2.13 | 8.94% | 25.15% | 11 |
| sector_etf_rotation | Default only (training gate) | 3.19% | 3.19% | -8.25% | 0.38 | 4.58% | 32.77% | 33 |
| factor_model_groups | 10 sessions | 11.20% | 5.81% | -8.16% | 0.63 | 3.24% | 26.60% | 132 |
| parallel_three_model | 20 sessions | 4.58% | 3.11% | -3.39% | 0.75 | 2.43% | 26.60% | 36 |

## Parameter decisions

- Rolling ICIR factors improved from 4.52% to 15.73% at 20 sessions. Sharpe rose from 0.56 to 1.65. Filled orders fell from 126 to 49, and modeled execution costs fell from CNY 22,844 to CNY 8,689. The stressed result was 14.48%, compared with a 26.60% fully invested reference at zero cost.
- The equal-weight factor, rule trend, and mean-reversion templates also improved net return in the holdout. Their training choices were 10, 40, and 40 sessions respectively. The rule-trend return increased in the cost stress as fees and price rounding changed the executed trade path, so this case does not measure the cost of an identical order sequence.
- Cross-asset rotation finished at 23.76% with its 20-session default and 23.25% at 40 sessions. The 40-session choice reduced filled orders from 38 to 30 and came with a slightly higher Sharpe of 2.60 versus 2.59. The default retained the higher net return. The sector ETF candidates had zero fills during the first training fold and no candidate met the gate. Both local model ensembles had lower holdout return at their training-selected frequency.
- The 30% index-enhancement limit halted on 2024-10-09, after 21 sessions. The 75% candidate finished at 2.71% with an 8.78% drawdown against a 25.15% reference. Treat the 75% setting as an execution and mandate diagnostic. Financial strategies use a narrow annual-only sample, so their rankings are exploratory.

The experimental configuration export preserves the tested choices. Changes that failed to improve on the default should be read in that context. The study used a retrospectively selected basket, fixed sector classifications, and no delisting history. The reference carries greater market exposure than several of the templates. Intraday liquidity and order queueing are outside the scope of these daily bars.

## Verification and reproduction

- The engine completed 182 of 185 trials. The three interruptions were index-enhancement constraint failures, two in selection and one in the holdout. Independent replay verified daily cash, positions, NAV, exchange-rounded fills and modeled fees for all 46 completed holdout and cost-stress runs. It also checked the equal-weight benchmark curves for templates that use that reference.
- Two trials were repeated via snapshot import and strategy execution over the application's API. The cross-asset ETF default and the 20-session ICIR variant reproduced the saved equity, cash and metrics exactly. The focused accounting, dated data and CLI regression suite passed 41 cases. The separate workshop browser case is outside this verification. Its expected evidence panel was hidden in the local workshop layout.
- The local experiment bundle contains the frozen inputs, SHA-256 manifests, train and holdout ranges, all candidate definitions, the training choices, full order logs, independent replay results, a plot of each holdout equity curve, and the experiment scripts. The engine source manifest records the local checkout used, which includes research-data and strategy changes in the working tree.

To repeat a trial, import the matching real-data bundle through **Strategy research snapshots**. Pick the template and override from the experiment protocol. For the price, factor, and local model comparisons, use the universe listed in that protocol. Set the market to CN, require real data, set Agent mode to off, and use the documented dates and fees. The scored windows use fresh budgets with the same initial capital. Compare the resulting equity and cash arrays with the stored trial before treating any numerical difference as a strategy change.
