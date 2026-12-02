# Quick Start

Run the application locally before connecting external providers.

1. Activate the environment and install `requirements.txt`, or use `uv sync --locked`.
2. Start with `python start.py --host 127.0.0.1 --port 8000` and open `http://127.0.0.1:8000/app/`.
3. Open the Strategy Library and import a trusted example.
4. In the Strategy Research Workbench, choose a small pool and historical dates. Save, prepare the data and run.
5. Inspect actual data coverage, benchmark, fees, drawdown and trades. Save the result and reopen it from the run history.

Set `ALL_IN_ONE_DATA_MODE=mock` only for a local workflow rehearsal. Use real prices and available dated membership to evaluate a strategy. [Workspace walkthrough](workspace.md) · [Backtest checks](backtest.md)
