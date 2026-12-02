# Real Strategy Backtest Validation

The 2026-11-04 acceptance uses actual archived daily prices and original issuer filings. Eight of nine default recipes complete the fixed interval after accounting and screening corrections. Default index enhancement stops when its full-investment requirement conflicts with its turnover budget after risk exits. This is an unresolved configuration finding, not a successful full-period result.

## Fixed sample and assumptions

The interval is 2024-05-06 through 2024-12-31, covering 164 trading sessions, with warmup from 2023-09-01. Initial capital is CNY 1,000,000. Twelve actual market histories, including the Shanghai index calendar, have 322 aligned sessions each. No parameters were selected to maximize the observed return.

| Input | Actual sample and boundary |
| --- | --- |
| Cross-asset ETFs | 510300 equity, 511010 government bonds, 518880 gold, 511880 money-market ETF |
| Sector/theme ETFs | 512880 securities, 512010 medical, 515030 electric vehicles, 512480 semiconductors |
| Stock and sector-breadth sample | 600519, 000858, 300750; two declared business groups, not a full industry-membership history |
| Financial evidence | Frozen FY2023 annual-only values from original PDFs; availability follows publication; valuation uses the preceding completed close and original annual shares |
| Comparison return | Fixed-start, equal-weight theoretical total-return reference for the supplied sample; no official CSI constituent replication |
| Trading assumptions | 0.03% commission per side, adverse 0.05% slippage rounded to tick, 100-unit lots, conservative T+1 and prior-volume capacity checks |
| Stock-specific costs | CNY 5 minimum commission, 0.05% sell stamp tax and 0.001% transfer fees |
| Cash and distributions | Zero uninvested-cash interest; gross distributions without investor-specific dividend withholding; explicit receivables until payment |

The annual source values are verified against original reported units, including conversion from ten-thousand CNY for CATL. The sample is selected retrospectively and does not include delisted securities or a survivorship-free broad universe. Financial values are intentionally held at the original FY2023 vintage; this does not establish a complete evolving quarterly PIT feed.

## Results

The retained acceptance report supplies the numerical matrix, order-level audit, curves and separately labeled diagnostic variants. The results table below is generated from that actual run. Net returns include the stated execution costs; drawdown is measured on daily marked NAV including receivables. Comparisons are fully invested, cost-free references and do not match the strategies' changing exposure.

| Default recipe | Net return | Maximum drawdown | Reference return | Status |
| --- | ---: | ---: | ---: | --- |
| `etf_cross_asset_rotation` | 2.56% | -3.93% | 7.05% | Completed |
| `sector_etf_rotation` | 5.82% | -4.67% | 18.67% | Completed |
| `sector_breadth_rotation` | 4.50% | -5.71% | 3.98% | Completed |
| `etf_risk_allocation` | -0.56% | -0.56% | 7.05% | Completed |
| `etf_volatility_overlay` | -0.57% | -0.83% | 7.05% | Completed |
| `financial_quality` | 2.00% | -3.35% | 3.98% | Completed |
| `financial_value` | 7.26% | -5.55% | 3.98% | Completed |
| `financial_dividend` | 3.80% | -5.38% | 3.98% | Completed |
| `index_enhancement` | Unavailable | Unavailable | Partial only | Blocked 2024-06-03 |

| Additional run | Net return | Maximum drawdown | Status |
| --- | ---: | ---: | --- |
| `etf_risk_allocation_erc` | -2.01% | -2.61% | completed |
| `etf_risk_allocation_minimum_variance` | -0.53% | -0.54% | completed |
| `index_enhancement_reentry_diagnostic` | -3.67% | -8.77% | completed |

The registered ERC and minimum-variance alternatives receive separate actual runs. The index reentry diagnostic raises only the L1 turnover budget from 0.3 to 1.0 after discovering infeasibility. This is a post-discovery diagnostic, not the default recipe, an optimized recommendation or an out-of-sample result. It still suffers post-risk benchmark deviations.

## Correctness findings

- A dividend entitlement must remain in NAV while waiting for payment and cannot fund orders or earn cash interest. The ledger now persists receivables across sales, year boundaries and account restoration. Day-only payment dates become spendable after that observed session's execution. Omitting `pay_date` retains the explicitly reviewed legacy same-day cash assumption.
- Valid dividend-sustainability exclusions previously reduced the data-coverage count and stopped a valid financial cross-section. Coverage now checks complete evidence before economic filtering; rejection remains an ordinary selection result. An entirely rejected selection leaves cash.
- A dated benchmark revision now triggers the following-open reconstitution even when target weights are numerically unchanged. Restart does not create a spurious additional rebalance.
- Original notices override incomplete third-party summaries. CATL's ordinary plus special distribution is CNY 5.028 per share, while an annual-summary endpoint reports only 2.011. Moutai's 2023 special distribution is also needed for trailing dividend arithmetic. Yinhua Rili's exchange ex-date is 2024-12-31, distinct from the 2024-12-30 registration date; its 2023 warmup event requires the same distinction.
- Default index enhancement rejects on 2024-06-03: previous risk exits leave about 73% cash, but a 30% turnover budget cannot reach the required fully invested benchmark-relative portfolio. Its partial run must not be presented as a full-period performance result. A future mandate decision must reconcile protective exits, reentry turnover and permitted cash.

An independent replay uses raw bars, executed orders, source events and separately implemented arithmetic to verify every daily cash/NAV point, costs, delayed fill timing, benchmark return and drawdown. Source-stage observations are checked against causal total returns and dated financial ranks. API, independent CLI execution and browser import/execution reproduce the same financial-quality equity/cash curves.

## What remains unverified

Actual per-session suspension/limit flags and a certified historical security master were not available; research mode explicitly reports that gap. Daily bars cannot prove queue execution. Gross-dividend assumptions do not model personal holding-period withholding. The theoretical comparison reinvests at the ex-date open, while the actual ledger waits for cash payment. This difference is intentional and visible.

The isolated application's screenshot contains a global-calendar initialization warning. The imported sample dates were independently checked against actual Shanghai index dates; the warning does not certify or invalidate unrelated platform calendars. Windows was exercised directly; Linux execution was not exercised in this acceptance.

These checks establish accounting and execution behavior on the stated small historical sample. They do not demonstrate durable alpha, official-index replication, broad-market sector performance or readiness for live trading.

## Reproduce and inspect

The opt-in suite is `tests/strategy/extensions/test_real_backtest.py`; fixed inputs and explicitly labeled diagnostics are in `tests/strategy/extensions/fixtures/real_backtest.yaml`. Set `RUN_REAL_STRATEGY_BACKTEST=1` in the project environment and run that suite with a new project-local pytest temporary directory. It archives source data, imports it through REST, executes the recipes and independently replays their results. The suite uses no model generation or broker orders.

Private acceptance artifacts remain under the ignored `docs/audit/strategy_real_backtest_2026-11-04` directory. They include the portable HTML report, CSV matrix, original/failed attempts, raw responses, snapshot hashes and browser evidence. They are excluded from both documentation publications. Temporary files are retained until explicit deletion authorization.

## Original references

- [Moutai FY2023 annual report](https://static.cninfo.com.cn/finalpage/2024-04-03/1219506510.PDF).
- [Wuliangye FY2023 annual report](https://static.cninfo.com.cn/finalpage/2024-04-29/1219873658.PDF).
- [CATL FY2023 annual report](https://static.cninfo.com.cn/finalpage/2024-03-16/1219313047.PDF) and [2024 distribution implementation notice](https://static.cninfo.com.cn/finalpage/2024-04-23/1219767154.PDF).
- [Moutai special distribution notice](https://static.cninfo.com.cn/finalpage/2023-12-14/1218606528.PDF).
- [Yinhua Rili 2024 distribution notice](https://static.cninfo.com.cn/finalpage/2024-12-26/1222146837.PDF) and [2023 distribution notice](https://www.sse.com.cn/disclosure/fund/announcement/c/new/2023-12-26/511880_20231226_116U.pdf).
- [Huatai-PineBridge CSI300 ETF distribution notice](https://www.sse.com.cn/disclosure/fund/announcement/c/new/2024-01-11/510300_20240111_QQFV.pdf).

The exact project methods and institutional research references are described separately in [Strategy methods and sources](../principles/strategy_methods.md).
