# Strategy Workshop Quick Build

## Entry and draft behavior

Place four Quick Build buttons beside the canvas in **Strategy Construction → Graphical Strategy Workshop**. Stack the button panel above the canvas on narrow screens. Each button loads an existing pipeline into the editor, selects its baseline parameter variant, and clears the previous temporary overrides and preview. The workshop's save and backtest controls manage version creation and execution.

| Starter | Existing template | Method |
| --- | --- | --- |
| Trend following | `rule_trend` | Combines trend, Donchian breakout and momentum with volume before equal weighting and risk checks. |
| Mean reversion | `mean_reversion` | Selects a ranging regime and combines RSI and Bollinger Bands before allocation. |
| Sector ETF rotation | `sector_etf_rotation` | Ranks eligible sector ETFs by momentum and periodically rebalances the leading positions. |
| Fixed stock and bond weights | `portfolio_strategic_weights` | Assigns target allocations to stock and bond ETFs with limits on exposure and position weights. |

## Skill references

The curated trading collection's `08_trend-following`, `technical-basic`, `sector-rotation`, and `asset-allocation` were used as references for the four families.

On the local WorkBuddy installation, `quant-trading` provides common signal and risk concepts. The installed `stock-analysis-23` explains RSI and Bollinger Bands. The installed `backtrader` explains commission and execution settings useful when reviewing a backtest. The Quick Build buttons reuse the shipped YAML strategy pipelines. The design relies on the project's graph editor, validator and backtest engine.

Verify all four selectors in Chromium, including their position relative to the canvas and a narrow viewport. Check that the template identity, parameters, nodes, and saved version stay linked through a small backtest.
