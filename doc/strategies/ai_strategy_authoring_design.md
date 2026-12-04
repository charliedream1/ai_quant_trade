# AI Strategy Authoring

The workshop adds an **AI Strategy Authoring** action beside the existing quick-start buttons. Users can describe their entry and exit rules, market and universe, position sizing, and risk limits. A few example prompts provide starting points. The editor displays the assumptions used to translate the request into a strategy and asks for clarification when a missing input would change its behavior.

## Skill and execution

Use `strategy-generate` from the local Money Maker skill collection as the workflow reference. Its requirements, signal, allocation, and validation steps fit this feature. Its Vibe-Trading `SignalEngine` and backtest tool depend on a different platform, so the project skill defines its outputs against the contracts in this repository. The installed WorkBuddy `backtrader` skill provides engine-specific implementation examples. `quant-trading` and `stock-analysis-23` provide supporting research material.

Use the existing WorkBuddy runner and the configured free model by default. Run generation as a background job with progress, cancellation, and recoverable results. Store each result under its job identifier. The old CLI Workbench action currently routes to a simulator that returns fixed Python. Route the user-facing generation action to the real job and label historical simulation artifacts accordingly.

## Strategy outputs

- **Graph draft** is the workshop default. Generate a pipeline from the available component catalogue, validate the full definition with the composition compiler, and open it as an editable draft. The user can save a version, run the existing backtest, and export the definition. Show unsupported rules or a validation error before applying any changes to the current draft.
- **Python source** is available when a rule needs custom logic or the user explicitly chooses code. Generate source against the project's `StrategyBase` contract. Show the source, syntax and strategy validation results, and a download action. Import follows the existing strategy review and execution flow after the user inspects the file.

## Acceptance

Run two materially different requests with WorkBuddy and check that the output implements the requested differences in indicators, parameters, and risk settings. Load the graph output into the canvas, save a version, and verify signals and orders against a small controlled replay. Check that unsupported rules and cancelled jobs leave the current draft intact. Verify a Python output against the existing strategy contract, including the case where an invalid result is returned.
