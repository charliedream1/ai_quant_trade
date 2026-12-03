# Backtest and Verify Results

Use the Strategy Research Workbench to keep a run linked to a saved strategy, a data snapshot and a stock-pool version. The Simulation page also opens ordinary backtests and their saved comparisons.

### Run and inspect

1. Select an enabled strategy and a compatible engine. Set market, historical dates, starting capital and costs.
2. Select or build a universe. Inspect the effective period and price coverage after data preparation.
3. Run the backtest and read net equity, drawdown, benchmark, annualized metrics and execution costs.
4. Open the trade and attribution views. Verify zero-fill runs, price limits, participation assumptions and rejected orders before interpreting returns.
5. Save a baseline, change one configuration variable and compare results over common trading dates.

A workflow test pool is sized for checking execution and reporting. Choose longer dated samples for robustness studies. [Workbench](strategy_workbench.md) · [Execution settings](backtest_execution.md) · [Metric definitions](../principles/backtest_metrics.md)
### Background execution

Select **Start backtest** in Simulation to submit the job and receive its task ID. You can visit another page while it runs. Return to see the selected task's status, progress and saved results. The task list also lets you reopen earlier runs.
