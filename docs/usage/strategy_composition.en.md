# Graphical Strategy Workshop

The workshop assembles selection, scoring, allocation and risk nodes into a versioned strategy. Open **Strategy Construction → Graphical Strategy Workshop**.

The **Quick Build** buttons beside the canvas load editable drafts for trend following, mean reversion, sector ETF rotation, and fixed stock and bond weights. Each button clears the previous template's temporary overrides. Save the draft as a version before backtesting it.

### Write a strategy with AI

Open **Write Strategy with AI** beside the canvas. Describe the market, universe, entry and exit rules, position sizing, and risk limits. You can also edit an example prompt. **Write with WorkBuddy** starts a background job using the configured free model. The panel shows progress and supports cancellation. Reopen prior results from the generation history in the same browser.

- Choose **Visual strategy** for an editable graph. After validation, select **Load into canvas**, review its components and parameters, and use the usual save and backtest controls. The graph uses components and markets supported by the workshop. The notes identify missing inputs and rules the available components cannot represent.
- Choose **Python source** to review and download code for the project's `StrategyBase` interface. Use the strategy library's upload flow to import the reviewed file. The authoring job performs static validation.

The server uses its configured WorkBuddy desktop CLI and free model. The model receives the strategy requirement, and the server saves results in its configured data directory. The strategy library's **CLI Workbench** provides the same generator and lists historical simulation sessions.

The curated trading skills provide background for trend, rotation, and allocation. WorkBuddy's `stock-analysis-23` describes RSI and Bollinger Bands, `quant-trading` covers signal and position checks, and `backtrader` describes backtest costs. The platform's strategy components and backtest engine execute the templates. [Composition principles](../principles/strategy_composition.md)

1. Load a maintained template or open a saved version.
2. Select **Edit**, then add and connect nodes and set their parameters in the side panel. Inspect source, signal and allocation inputs.
3. Save the draft as a version. Use the saved version when training or evaluating the strategy.
4. Select a market, stock pool, dates and data source. Where the strategy supports training, use defined training, validation and test windows.
5. Read fills, contribution, warnings and the report. Preserve the version before publishing to a simulated account.

The template collection includes rule workflows, factor scoring, learned models and portfolio allocation. Agent inputs have their own approved research scope and execution budget. [Composition principles](../principles/strategy_composition.md) · [Workbench](strategy_workbench.md)
