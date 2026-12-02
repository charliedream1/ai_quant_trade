# ETF, Sector and Fundamental Strategy Methods

This document records the exact independent methods added to the platform, their public research sources and their implementation boundaries. Public references inform the method families; they do not license or reproduce unpublished institutional models. Parameters are frozen by each published strategy version. Strategies do not call a language model unless a separate Agent stage is explicitly added.

## Data and decision timing

The initial research-data contract supports Chinese securities and CNY, with raw executable OHLCV prices. Instrument rules, listings, sector history, original financial observations and benchmark weights are supplied with source descriptions and timezone-aware availability. Financial observations additionally require publication, original-vintage and report-period fields and an explicit historical-eligibility assertion.

Each close decision uses records available by 15:30 Asia/Shanghai, with effective-date selection applied separately. Orders derived from that decision are considered at a later session's open. Corporate actions require evidence available before the ex-date open. Current revised economic-analysis snapshots remain unsuitable for historical factor backtests. The importer checks the declared chronology, identity and units; it does not independently authenticate a supplier's historical source claims.

Raw prices are used for execution. Signal histories use only corporate actions already observable by the decision date: splits adjust historical prices and volumes into current share units; net cash distributions enter the total-return adjustment. Future events cannot alter an earlier decision. Corporate-action evidence coverage must be explicit, including an empty list when no event occurred.

## Cross-asset ETF momentum

Preset: `etf_cross_asset_rotation`. Component: `etf_momentum`.

The default score is a weighted average of trailing 20-, 60- and 120-session returns, with weights 0.2, 0.3 and 0.5. Eligibility additionally requires a nonnegative weighted return and a nonnegative gap to the declared trend average. All comparisons use the completed snapshot. Missing/stale histories produce unknown observations rather than zero scores.

The portfolio selects the declared number of eligible leaders and creates target capital weights. A rank buffer can retain an existing eligible holding while it remains within the extended ranking band; remaining slots go to the strongest candidates. Empty eligibility leaves cash. Existing trade bands, participation limits, fees, settlement rules and risk caps still apply. Risk clipping leaves residual cash.

The current reviewed product pool includes equity, government-bond, gold and a money-market cash alternative. Product identity alone does not certify historical availability, fees or settlement rules. An ETF holding's distributions/returns and residual cash interest are separate, so cash-fund yield is not credited twice.

This is a project multi-horizon tactical allocation recipe. It is not an exact reproduction of a named commercial dual-momentum product. Institutional context: [MSCI factor families](https://www.msci.com/indexes/factor-indexes). Product references: [GT fund bond ETF](https://e.gtfund.com/etrade/Jijin/view/id/511010), [HuaAn gold ETF](https://www.huaan.com.cn/funds/518880/index.shtml), with current identities and unverified metadata explicitly recorded in the ETF configuration.

## Sector ETF strength and stock-sector breadth

Presets: `sector_etf_rotation` and `sector_breadth_rotation`.

The ETF recipe ranks sector/theme ETF returns directly. It does not infer a company's industry from the ETF name. The stock-sector recipe uses dated company classifications, computes each group's average trailing return, and requires a declared proportion of members above their trend average. It retains the strongest eligible groups and then uses the declared portfolio estimator.

Sector breadth is calculated from the supplied eligible sample, not automatically the whole industry. Sample coverage and dated classification matter. Group averages and breadth do not establish causal macroeconomic transmission. Historical macro/earnings rotation requires additional qualified evidence; the present recipes remain price-based baselines.

The legacy `IndustryRotationStrategy` example now freezes the completed prior-date cross-section before processing the next date. Its signals are invariant to within-day arrival order and duplicate callbacks do not append duplicate bars. Stale securities are excluded from the frozen comparison.

Method context: [Fidelity's business-cycle approach to sector investing](https://institutional.fidelity.com/advisors/insights/topics/portfolio-construction/the-business-cycle-approach-to-equity-sector-investing). Fidelity's probabilistic cycle/fundamental framework motivates a separate future overlay; this project's price/breadth rules are not claimed as Fidelity's model.

## Cross-asset risk allocation

Preset: `etf_risk_allocation`, with HRP, ERC and shrinkage minimum-variance variants.

These recipes reuse the existing estimators. ERC seeks equal contributions to portfolio variance; inverse-volatility weights do not in general achieve that when correlations differ. HRP clusters the correlation structure and allocates recursively. Minimum variance minimizes the declared covariance objective. Historical windows must align; degeneracy or solver failure remains explicit unless the user declares a supported fallback.

The strategy uses real target weights and the existing market ledger, with declared per-security and asset-class limits. It does not reproduce Bridgewater holdings, leverage or a proprietary growth/inflation exposure model. Source context: [Bridgewater's All Weather history](https://www.bridgewater.com/research-and-insights/the-all-weather-story).

## Unlevered volatility target and cash

Preset: `etf_volatility_overlay`.

At a rebalance, the selected allocation is subject to a covariance-based annual risk ceiling. Exposure may be reduced to satisfy the target and is never levered above the maximum declared capital fraction. Later fresh decisions can allocate more again when their estimated risk permits it. Diagnostics preserve estimated volatility before scaling, the target and resulting exposure. Forecast volatility is not realized volatility or a guaranteed drawdown bound.

Residual cash earns simple interest only where a documented annual-rate observation was already available at the preceding decision. Accrual uses actual elapsed calendar days divided by 365. It changes cash/NAV, not portfolio units. Missing rates imply no invented yield. Funding, leverage and derivative collateral are outside this unlevered contract.

Source: [S&P risk-control research](https://www.spglobal.com/spdji/en/documents/research/research-limiting-risk-exposure-with-sp-risk-control-indices.pdf). The project's cap, dates and accounting are defined by its own frozen configuration.

## Financial quality, value and dividend sustainability

Presets: `financial_quality`, `financial_value` and `financial_dividend`. Component: `financial_score`.

Every input is a dated original observation, with fractional ratio units rather than percentages. The default quality weights are ROE 0.4, operating cash flow/assets 0.4 and liabilities/assets 0.2, with lower leverage preferred. Value uses trailing earnings/market value and book equity/market value at equal weights. Dividend scoring uses trailing cash-dividend yield 0.5, earnings/dividends coverage 0.3 and leverage 0.2; nonpositive dividends and coverage below the declared threshold are rejected.

Each field is ranked within the actual supplied cross-section, with average ranks for ties; direction-adjusted ranks are combined using the declared weights. This is a transparent project recipe, not calibrated expected returns, an industry percentile or automatic factor neutrality. Sector constraints in the portfolio control exposure but do not by themselves neutralize the scores. Suppliers must establish comparable reporting, currency and metric definitions; specialized financial-institution accounting needs its own appropriate evidence and recipe.

Published nodes retain the financial weights and metric directions as part of their compiled contract. Later catalog edits do not change that frozen recipe. Imported snapshots retain a digest of their decision-timing/accounting policy; a changed policy requires explicit reimport rather than silently changing historical replay.

Missing required values produce unavailable observations. If minimum asset count or coverage fails, the strategy stops rather than using today's revised financial data, a price proxy or model-generated numbers. Financials for a fund are not treated as corporate statements for its underlying companies.

Source context: [MSCI factor indexes](https://www.msci.com/indexes/factor-indexes), especially quality, value and high-dividend families. The project weights, coverage rules and input contract remain independently specified in `egs/config/strategies/strategy_research.yaml`.

## Benchmark-relative index enhancement

Preset: `index_enhancement`. Portfolio method: `index_enhancement`.

The optimizer requires scores and a complete dated constituent-weight vector for the declared benchmark. Missing constituents are not silently removed and the remaining weights are not renormalized. Each weight record includes the supplied beta and size exposure needed for active constraints, alongside dated sector classifications.

The project objective favors relative scores while penalizing active covariance risk and turnover. Constraints include long-only full investment, absolute/active security-weight limits, active sector/beta/size bounds, an annual tracking-error ceiling and an L1 turnover limit. Initial cash deployment has a separate declared transition budget. Scores are allocation preferences, not claimed expected returns. Daily-risk annualization cannot be changed through strategy tuning.

Solver feasibility and residuals are checked. Infeasible caps or missing covariance produce failure, not an equal-weight portfolio disguised as an optimum. Independent hard risk controls remain authoritative. Reports recalculate active exposures after risk reduction and state whether the original mandate still holds; pre-risk diagnostics cannot be used to claim post-risk feasibility.

The declared comparison is a theoretical constituent total-return ledger with explicit reconstitution timing and fractional reference holdings. It is not automatically the provider's published official index return. Additional official index-level data and a validated replication policy are required for that claim. The optimizer and later realized account tracking differences are separate measures.

Sources: [E Fund's explanation of enhanced ETFs](https://edu.efunds.com.cn/c/27/27047.shtml) and [MSCI on factor-index capacity and turnover](https://www.msci.com/research-and-insights/blog-post/what-drives-the-capacity-of-factor-index-strategies). No proprietary risk model or optimizer source was copied.

## Corporate actions and reference accounting

Supported actions are a sourced net cash distribution per pre-event share or an unambiguous split ratio. Simultaneous composite events, fractional-share entitlements without a cash-in-lieu policy and unknown event types are rejected. Action identifiers survive saved state and prevent duplicate application. Eligibility is based on holdings before the ex-date trade, not a purchase executed afterward.

Distributions with a supplied payment date create an ex-date receivable. NAV includes it, but order capacity and interest use available cash only. Date-only payments become cash after that session's execution; non-session payments settle before the following observed open. Entitlements survive sales, year boundaries and account restoration. Omitting the payment date retains the legacy same-day cash assumption and requires explicit source review. Splits change share counts and nominal lot prices while preserving total cost basis. Risk reference prices and peaks are adjusted to avoid mechanical ex-action stops. These flows are not market orders. Closed-trade P&L remains trade-only; portfolio NAV includes separately reported distributions and cash interest.

Financial data coverage is evaluated before dividend-sustainability screening. A complete observation that fails the sustainability rule is a rejected candidate. It remains part of the ranking reference cross-section, while a fully rejected selection leaves cash. A rejection does not become a missing-data error.

Forward research accounts resume across every unprocessed market session. They apply saved intents according to each session's own validity, process intervening economic events once and generate a fresh decision only at the requested endpoint. They do not reconstruct missing historical model decisions. Interest accrues on cash held before the interval, so a dividend paid at the endpoint does not receive retroactive interest. Quantity rounding uses the declared numerical tolerance at whole-lot boundaries to avoid spurious trades caused by floating-point noise.

The comparison ledger starts at the first evaluated close. It reinvests net distributions at the ex-date opening reference price, permits theoretical fractional shares and records declared benchmark revisions for later-open implementation. A new dated revision also triggers retargeting when numeric weights are unchanged. It charges no broker costs and must be labeled as a reference. Its immediate theoretical reinvestment differs from an actual account's payment-date cash availability. Actual strategy fills continue to obey all trading frictions. Raw prices, signal histories, actual portfolio return and comparison return remain distinguishable.

## Scope and validation records

The initial import contract is CN/CNY. This does not remove existing platform paths for other markets; their tax, session and instrument contracts require separate validation. No futures leverage, opening shorts, ETF primary-market creation/redemption or option settlement is implied by the added recipes.

Unit/integration records cover chronology, source revisions, legacy arrival order, total-return adjustments, economic-flow conservation, duplicate actions, allocation constraints and shared REST/CLI/browser snapshot use. Synthetic PIT evidence verifies mechanics only. Real source/profitability and forward-performance claims require separately retained evidence. See the implementation design and local acceptance reports for the executed test scope and remaining gaps.
