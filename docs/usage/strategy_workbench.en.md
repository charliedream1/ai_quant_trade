# Strategy Research Workbench

Open **Strategy Construction → Strategy Research Workbench** and create a named experiment. Data preparation, training, backtesting and comparison refer to a saved experiment version. Reopen the same experiment after refreshing to recover its configuration and run history.

## Configure and run

1. Choose the market, engine and data source. Ordinary and graphical backtests can use public prices, historical presets or an imported research snapshot. Qlib uses a registered dataset and can filter its own universe.
2. Select a saved strategy or choose a Qlib signal and portfolio rule. Set the evaluation dates, initial capital and applicable costs. For Qlib models that require training, enter separate training, validation and test periods.
3. Select **Save Configuration**, then **Check and Prepare Data**. Review actual price and symbol coverage, missing data, adjustment basis and market limits before running.
4. Follow the available action to train or backtest. Rule-based signals skip training. **Runs and Results** shows progress, cancellation and saved runs.

## Versions and reuse

Saving an edited configuration creates a new version. A change to the source or universe requires a data check and a compatibility check for existing model artifacts. A fee or slippage change can reuse compatible price snapshots and Qlib models. Earlier runs retain their original data, universe and execution settings.

## Read and compare results

Start with equity, drawdown and headline metrics. Expand trades, available factor or training evidence, attribution and recorded settings as needed. Evidence varies by engine. The [Graphical Workshop](strategy_composition.md) also has its own training entry point.

Under **Compare Versions**, select a completed baseline and other runs. The workbench aligns shared trading dates and presents changed settings and full-period evidence alongside shared-period metrics. Save the comparison to reopen it later. Check source coverage if a requested benchmark lacks observations.

## Choose a historical stock pool

Choose a category before picking a specific pool. Use the workflow test pool to check the workflow, a small pool for quick self-tests, a medium pool to evaluate a strategy, or a large pool for longer studies and capacity checks. Self-test presets offer full, bull, bear and mixed windows. Paper presets group runs by paper and index and disclose dates, benchmark and data limitations.

Presets use the workspace's `research_presets` cache. The first run fetches missing partitions. Subsequent runs reuse available partitions. The public reference ends on August 22, 2025. Some Hong Kong presets require an imported archive. Paper presets show partial replication where the available inputs differ from the published protocol.
