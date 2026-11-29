# Portfolio Allocation and Factor Mining Presets

Date 2026-11-29 (UTC+08:00).

## Portfolio construction

Add a portfolio preset selector to the Strategy Workshop. The selector shows
required inputs, editable bounds, and the effective research configuration
before a version is saved. Existing equal weight, inverse volatility, equal
risk contribution, hierarchical risk parity, minimum variance, benchmark
enhancement, and core-satellite portfolios serve as comparison baselines.

| Preset | Inputs and objective |
| --- | --- |
| Fixed strategic weights | User-specified equity, bond, cash, or other sleeve budgets with calendar or drift-band rebalancing. |
| Shrinkage mean–variance | Dated expected returns, a shrinkage covariance estimate, and weight and turnover constraints. Include a risk-aversion setting and an efficient-frontier comparison. |
| Maximum diversification | Asset volatilities and covariance, with the same portfolio constraints. |
| Black–Litterman | Benchmark weights, dated relative or absolute return views, and view confidence. Display the equilibrium prior and the posterior before optimization. |
| Historical CVaR | Dated return scenarios, a tail probability, and an optional expected-return target. Report the number of observed tail scenarios. |
| Cost-aware multi-period allocation | Receding-horizon targets with estimated costs, current holdings, caps, and a turnover budget. Submit only the first allocation of each rebalance. |
| Distributionally robust allocation | A bounded scenario-based CVaR preset with uncertainty selected on validation data. Record the ambiguity assumptions and diagnostics. |

Reuse the allocation, risk, execution, and attribution interfaces. All presets
record the input cutoff, estimates, effective constraints, weights, cash,
solver state, and rebalance decisions. Distinguish infeasible constraints from
missing input data. Use the existing execution ledger for trade rounding, taxes,
fees, slippage, and orders that cannot fill. Run comparable presets against a
common benchmark and date schedule.

Technical references include the original [Black–Litterman paper](https://rpc.cfainstitute.org/research/financial-analysts-journal/1992/faj-v48-n5-28),
[CVaR optimization](https://sites.math.washington.edu/~rtr/papers/rtr179-CVaR1.pdf),
[Cvxportfolio and multi-period optimization](https://web.stanford.edu/~boyd/papers/cvx_portfolio.html),
and the 2026 [Wasserstein robust portfolio research](https://arxiv.org/abs/2608.07032).
The 2026 [cooperative transaction-cost paper](https://web.stanford.edu/~boyd/papers/pdf/coop_t_cost.pdf)
documents a related multi-sleeve optimization direction for later comparison.

## Factor mining

Add a Quick Configuration panel under Factor Research and Mining. A user
chooses a saved dataset or stock pool, date range, prediction horizon,
cost assumptions, and preset. A preview shows eligible features, data
coverage, splits, eligible models, candidate budget, and model-call budget.
Start Mining registers and freezes the study and starts discovery. The
existing event stream shows progress, candidates, and cancellation status.

| Preset family | Discovery and scoring |
| --- | --- |
| Traditional factor screening | Scan registered momentum, reversal, volatility, liquidity, and available dated fundamental factors. Rank by RankIC, stability, coverage, turnover, and redundancy. |
| Symbolic search | Search bounded combinations of registered factor operators, with deterministic grid and genetic-programming presets. Record complexity and train-only search fitness. |
| Small local models | Add Ridge, Lasso, and Elastic Net for sparse or regularized combinations. Add LightGBM and XGBoost for interactions and a compact MLP for nonlinear combinations. Fit and choose hyperparameters with chronological windows. |
| RD-Agent Quant | Use the existing provider service for hypothesis, construction, and feedback stages. Coordinate factor discovery and a local predictive model under one budget. |
| AlphaAgent | Apply expression originality, hypothesis alignment, and complexity controls using the existing expression parser and candidate comparison logic. |
| QuantaAlpha | Evolve research candidates with bounded mutation and crossover and score them with a common experiment protocol. |
| FactorMiner | Use registered research tools and dated evidence from previous trials to guide a bounded discovery loop. |

The Agent presets adapt the described methods to the platform's registered
factor operators and existing execution environment. Record the chosen
API or CLI model, optional local estimator, and observed call usage. The
traditional and local-model presets run with a zero LLM budget. Route candidate
expressions through the existing validator and numerical evaluator. Use
discovery-only evidence for iterative feedback. Seal candidates before
validation and use the existing once-only holdout and review gates.

On 2026-11-29 the GitHub pages displayed roughly 15,500 stars for
[RD-Agent](https://github.com/microsoft/RD-Agent), 1,700 for
[QuantaAlpha](https://github.com/QuantaAlpha/QuantaAlpha), 443 for
[AlphaAgent](https://github.com/RndmVariableQ/AlphaAgent), and 133 for
[FactorMiner](https://github.com/minihellboy/factorminer). These counts reflect
the full repositories. The [Qlib benchmark catalogue](https://github.com/microsoft/qlib/blob/main/examples/benchmarks/README.md)
and [AlphaGen source](https://github.com/ICT-FinD-Lab/alphagen) provide local-model
and symbolic-search references.

## Verification and initial run

Check portfolio solvers against independent small cases and validate bounds
before routing targets through the execution ledger. Use the same costs,
benchmarks, data, and dates across the portfolio comparisons. Include
missing-data, degenerate covariance, and infeasible constraint tests.

Run the quick configuration flow through submission, progress, cancellation,
and reopening saved results. Check that zero-budget runs make zero model
calls, future observations cannot change discovery output, and validation
and holdout results do not flow back to the generator. Use a bounded real-data
trial per mining family. Start the first traditional and local-model discovery
runs on a dated archived equity universe. For the Agent verification, use a
configured provider with a bounded budget.

## Acceptance results

All seven presets completed an ordinary graphical-workshop backtest on
archived prices for the 510300 equity ETF and 511010 bond ETF from January
through March 2025. Each had between four and seven fills. Attribution
reconciled at the security level within CNY 0.000001.

The mining run used eight archived ETFs over January 2022 through June
2025. Traditional screening, grid search, and genetic search each produced
four candidates. The six local-model presets each fitted 3,832 matured
observations and generated one frozen candidate. The nine studies issued
zero language-model requests. The frozen Ridge candidate completed formal
validation with mean RankIC 0.128 and net excess return of 4.55 percentage
points against the paired reference. It failed the adjusted significance
and execution capability gates, so the holdout stayed unused.

Chromium exercised configuration preview, direct submission, and the saved
Ridge result. Controlled provider responses exercised the four Agent paths,
including evolutionary discovery and local training after Agent proposals.
The multi-period preset uses a constant rolling estimate within each
planning horizon and charges a turnover penalty between proposed weights.
The robust preset uses an empirical CVaR objective with an order-one
Wasserstein penalty under the L1 ground metric and calibrates its radius on
a trailing chronological validation block.
