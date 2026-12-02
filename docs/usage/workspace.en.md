# Workspace Walkthrough

The Web interface, API and CLI share the same application services. Start with a first backtest, then add market research, models and a local knowledge library as needed.

### Start the application {#startup}

Install the pinned requirements and run `python start.py --host 127.0.0.1 --port 8000`. The workspace opens at `/app/`, the interactive API at `/docs`, and help at `/help-docs/`. Stop the server from its terminal. Configure authorization and HTTPS before allowing remote access. [Installation](installation.md) · [Access and execution](access_and_execution.md)

### Run a first experiment {#navigation}

Import an example strategy in the Strategy Library. Open **Strategy Research Workbench**, select the market and stock pool, set historical dates, fees and capital, then save and prepare the data. Rule-based strategies can run without training. Trainable Qlib models require separate chronological splits. Save an evaluation and use it as a baseline for comparison. [Strategy workbench](strategy_workbench.md)

| Goal | Interface |
| --- | --- |
| Review accounts and current markets | Dashboard and Market Research |
| Build, run and compare strategies | Strategy Construction and Simulation |
| Investigate factors | Factor Mining, Factor Monitoring and Qlib Lab |
| Ask questions over originals | AI Workspace and Knowledge |
| Inspect deployment, alerts and configuration | Live Trading, notifications and System Settings |

Check labels for mock data, missing prices, partial archive coverage and model availability. Use the [module map](modules.md) to locate specific tools.
