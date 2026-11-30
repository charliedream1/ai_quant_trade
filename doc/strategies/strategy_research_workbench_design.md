# Strategy Research Workbench

Design draft, 2026-11-30 (UTC+08:00).

## Information architecture

Use one Strategy Workbench in the sidebar. Its landing page is a searchable
list of experiments with the market, strategy version, status, last update, and
last completed result. **New Experiment** is the main action. An experiment
opens its last viewed section and keeps the experiment name, market, strategy
version, pool and dataset versions, plus the current task state in a compact
header.

| View | Content | Primary actions |
| --- | --- | --- |
| Configure | Data and universe, strategy and signals, validation and execution | Save draft, check data, start training when required, run backtest |
| Runs and Results | Run history, progress, completed reports, and the exact settings used | Open result, cancel active job, duplicate as a new draft |
| Compare | Saved runs, baseline selection, aligned metrics, and configuration differences | Compare selected runs, save comparison, open supporting evidence |

Open the Strategy Library, stock pools, and datasets from their fields in the
configuration view. Give each asset a picker and a link to manage its versions.
Open Graphical Workshop through **Edit Strategy** on graph-based definitions.
Use existing Qlib and ordinary engines behind the same workbench. Route older
links to the corresponding experiment, strategy editor, or historical run.

## Workflow dependencies and recovery

The workbench uses one saved experiment with an active configuration revision.
Every job binds the revision and the exact input artifacts at submission.
Training, backtesting, reporting, and comparison views resolve those saved
references through the experiment. A completed job publishes its output only
after the output and its references are stored together.

| Step | Required input | Output passed downstream |
| --- | --- | --- |
| Prepare data | Market, source profile, date scope and stock pool version | Verified data snapshot, resolved membership, and coverage report |
| Prepare signals | Verified data snapshot and strategy version. Trainable strategies also require a training specification or a compatible saved model. Agent strategies use the configured model and versioned instructions or an eligible saved decision record. | The referenced strategy and signal inputs, plus saved model or decision artifacts where supported |
| Run backtest | Verified data and signal inputs, evaluation scope, and execution assumptions | Saved backtest record with equity, positions, trades, metrics, and artifact references |
| Analyze results | One saved backtest plus the holdings, benchmark, and other evidence required for the selected analysis | Factor diagnostics, attribution, or improvement findings linked to that run |
| Compare versions | Completed backtest IDs, a baseline, and a comparison benchmark | Saved comparison linked to the original runs and effective dates |

A rule strategy can generate signals inside the backtest using its frozen
rule version and verified data. A trainable strategy can start backtesting as
soon as a compatible model and the required evaluation inputs are ready.
Comparison and result analysis can begin independently once the required
backtest outputs are saved. Detailed attribution becomes available when its
own evidence is ready. An improvement suggestion creates a draft linked to
the original run and follows the same dependency checks.

Show the current revision's step states in the workbench header. The active
step links to its settings or output. A waiting step identifies the missing
or outdated dependency and offers the action that resolves it. Page routes
carry the experiment ID and, where relevant, the selected run or comparison
ID. Refreshing or returning from the strategy editor restores the saved
configuration and job state. A draft save checks the revision the editor
opened, so a second tab can prompt for reload if a newer revision exists.

### Upstream changes

Saving an edit creates a new configuration revision. Reuse an artifact when
its recorded inputs and coverage satisfy the new revision. Mark affected steps
as requiring work and show the reason before the next job is submitted.
Completed runs and comparisons keep their original references. Jobs finishing
after a draft edit still publish to the revision they started with.

| Configuration change | Affected steps |
| --- | --- |
| Market, provider, dataset revision, price basis, or effective stock pool | Recheck data and membership. Revalidate model and signal compatibility, then run a new backtest. A wider data range can reuse existing matching partitions. |
| Training features, target, split, model parameters, or training logic | Reuse compatible prepared data. Retrain or select a matching saved model, then run a new backtest. |
| Rule logic, portfolio construction, fees, slippage, or execution settings | Rerun the earliest affected signal or execution step. An unchanged model stays eligible when the edit only changes portfolio execution. |
| Evaluation dates | Recheck data and signal coverage and confirm the absence of training overlap. Reuse the trained model if it remains compatible with the new evaluation window. |
| Report benchmark or comparison baseline | Recompute the analysis or comparison from saved results. A benchmark consumed by the strategy or allocation rules also requires a new backtest. |

Before enqueueing, the server verifies that the requested step belongs to the
current revision and each prerequisite matches it. Duplicate submissions for
the same step and inputs return the active job. A failure or cancellation
blocks dependent steps and retains the last usable upstream output. Retrying
the failed step uses its recorded inputs. A run from a different revision can
be opened as history or copied to a new draft with its original references.

## Configuration

Start with **Quick Setup**. The user chooses a strategy, market, data profile,
pool, period, and benchmark. Execution uses a market-specific cost profile
with visible defaults. Open **Advanced Settings** within the section that
owns the settings. Show a validation summary and the applicable next action
without requiring the user to scroll through every section.

### Data and stock pool

Choose a registered data source profile, then an available dataset or snapshot.
The first set of profiles uses the existing historical market provider,
registered Qlib datasets, imported research snapshots, and cached historical
presets. Display supported markets and data fields, date and calendar coverage,
price adjustment basis, currency, and the source of constituent membership.
Keep the current grouped pool picker and show the resolved size, missing
symbols and dates, and any engine limit. A dataset can be used by several
stock pool versions, each with its own membership rule or dated list.

**Check Data** reports effective coverage before submitting a job. Show any
date or symbol exclusions for review. Cache missing data within the configured
data directory and record the source and version that supplied each input.
Treat a different provider, data revision, or price basis as a change to the
experiment. Keep credential values in local configuration and persist only
profile identifiers and safe source metadata. Support the provider picker
and per-run data references as separate concepts so operators can update
credentials without changing historical records.

### Strategy and training

Expose supported strategy families and capabilities when selecting a
strategy version. Separate the signal engine from portfolio construction and
execution. This lets a trained model, a rule signal, or an existing factor use
the same allocation policy where supported.

| Capability | Setup and actions |
| --- | --- |
| Rules and fixed signals | Edit rule parameters, signal timing, rebalancing and portfolio constraints. Run a backtest directly. |
| Trainable models | Choose features, target, label horizon, chronological train, validation and test windows, and model settings. Start a training job or select a compatible saved model before backtesting. |
| Agent-based strategies | Expose the supported provider and model, prompt or skill version, allowed inputs, cache and budget. Record the decisions and evidence used by a run so it can be replayed under the engine's supported execution mode. |

Put hyperparameters, random seeds, fixed versus rolling training, and
walk-forward settings in the relevant advanced section. Validate compatibility
between saved models, dataset versions, feature definitions and evaluation scope.
Show the effective split after boundaries have been purged for label overlap.
Fit preprocessing and model selection within their allowed training windows.
Use the test window for evaluation and track its reuse when creating revisions.

### Backtest and portfolio execution

Show the chosen evaluation window, benchmark, capital and currency, and the
effective transaction cost profile. Allow adjusting fees, taxes, spread or
slippage, board lots, liquidity participation, position caps, rebalancing, and
the execution assumptions supported by the selected engine. Display which
settings the engine applies and the missing inputs that prevent higher-fidelity
execution. A confirmed run binds the complete scope and its upstream training
output, where required.

## Runs and results

Use a durable task record with queued, preparing data, training or generating
signals, executing, producing results, and terminal states. Show the current
step, completed work when countable, warnings, and a cancel action. The run
continues during navigation. Reopening it restores task status and any
available artifacts. Load report sections independently and page trades and
logs from storage.

| Report tab | Evidence and interactions |
| --- | --- |
| Overview | Daily equity, benchmark, drawdown, annualized return, excess return, volatility, Sharpe, turnover and costs. Show sample period, currency, observation count, and metric method. |
| Factors and Signals | Coverage and missingness, IC and Rank IC by horizon, rolling stability, quantile returns, turnover and signal lag. When supported, open a factor or prediction by date and security. Report model importance or agent decisions as separate types of evidence. |
| Trades and Holdings | Daily holdings and exposures, fills, partial fills, rejections, slippage and capacity indicators. Filter by security, time, and side. A selected trade opens its signal and execution evidence. |
| Attribution and Improvements | Start with security, sector, execution cost, and unallocated contribution where the holdings and ledger support them. Show benchmark-relative allocation and selection when dated benchmark constituents and returns are available. Show model-based factor attribution when compatible exposures and a risk model are available. Link residuals to reconciliation. |
| Run Configuration | Dataset, stock pool, strategy and optional model versions, benchmark, actual dates, fees, engine version, and artifact digests. Provide a copy-to-draft action and permission-checked CSV or HTML exports. |

Each improvement suggestion contains the measured symptom, a link to its
supporting observation, one proposed change, and the metric and evaluation
window to use for verification. For example, when execution costs explain
most of the drop from gross to net returns, clone the run with lower trading
frequency and compare turnover, cost drag and net excess return with the
same baseline and data. Use the validation period for iterations and reserve
an untouched evaluation period for the final check. An optional model-written
analysis can cite persisted observations, and its proposed changes open a
reviewable draft.

## What is saved

| Object | Content and versioning |
| --- | --- |
| Stock pool | Named market and membership policy or fixed selection. Edits create versions. Each run retains the applied membership evidence or frozen selection with dates. |
| Strategy | Named rule, code or graph definition with parameters and capabilities. Versions are immutable inputs to runs. Training outputs have their own identity and reference the strategy and data used. |
| Data profile and snapshot | A reusable source profile describes capabilities and access. A snapshot records source versions, coverage, price basis and content identity. Large market files use the existing shared data cache when permissible. |
| Experiment | A named research intent with editable drafts, a baseline run and its run history. Cloning an earlier run links the new draft to the original. |
| Run and comparison | Saved input manifest, upstream training and model references, results and logs. A saved comparison references run IDs, benchmark and effective dates, with archived artifacts resolved on demand. |

Use the existing database for searchable metadata and the configured data
directory for larger artifacts. Reuse the ordinary backtest, Graphical
Workshop and Qlib run IDs underneath the workbench. Read older results through
the saved-run adapters and label missing evidence explicitly. Filter access
by the existing workspace or tenant boundary. A run manifest or report
export uses redacted source references and tenant-scoped artifact identifiers.

## Compare saved results

Pin one completed run as the baseline. Let the user choose runs from the
experiment or saved results library, then select a common benchmark. Display
equity and drawdowns on common trading dates, side-by-side metrics and their
differences, actual coverage, and the parameter changes that explain what
was tested. Report original full-period metrics with their own intervals.

Check currency, return convention, calendar, benchmark and actual coverage.
Label a changed universe, provider, modeling method or cost profile and
identify it as an intended variable or a scope difference. A version ranking
requires comparable inputs and metric definitions. A cost stress test keeps
comparable dates and inputs and marks cost as the variable. Runs with
incompatible calendars or missing benchmark observations can be opened in
their own reports with the mismatch visible. Reopening a comparison reads
saved artifacts and performs the alignment without scheduling a strategy job.

## Delivery and acceptance

The first implementation connects frozen market snapshots to ordinary and
graphical backtests and connects registered Qlib datasets to training and
backtest jobs. It stores experiment revisions, engine references, and saved
comparisons in SQLite. Native Qlib runs can use the registered dataset's
universe. The workbench currently uses the engines' existing metrics and
attribution evidence. Further delivery extends the factor studies, graphical
training controls, and richer attribution described above.

1. Add the experiment list, three workbench views, and compatibility with
   ordinary backtest, Qlib and Graphical Workshop. Implement revision and
   prerequisite checks alongside the shared workflow. Connect the existing stock
   pool picker, saved-run comparisons, and per-engine capabilities. Verify
   a rule run, a graphical portfolio run, and a Qlib training-to-backtest
   flow on small real datasets.
2. Add reusable versioned data and pool references, preflight coverage, and
   detailed result tabs. Reopen prior results after restart and compare a
   baseline and a new version without rerunning either. Verify that dates,
   fees, universe and benchmark can be audited from the saved manifests.
3. Add attribution based on available holdings, benchmark constituents and
   exposures. Verify totals against an independent ledger and show residuals.
   Validate rules for improvement suggestions using recorded outcomes and
   test creating a candidate draft that can be evaluated against its baseline.

Primary UI acceptance covers small versus advanced configurations, role and
market changes, resuming a saved experiment, cancellation, and direct result
links. Run scoped checks on Windows and Linux and exercise source
unavailability, partial coverage, permissions and already saved results.

Verify workflow recovery by refreshing between data preparation and training,
then reopening a completed run and its comparison after restart. Change one
training input and confirm that the previous model cannot satisfy the new
revision. Change only slippage and confirm model reuse with a new backtest.
Change the active draft while training is running and confirm that the
finished output remains attached to its original revision. Submit a step
twice and confirm that both requests point to the same active job.

## Research references

- QuantConnect exposes the historical provider as a backtest setting and
  presents statistics, orders, trades, and logs in dedicated result sections.
  This informed the source picker and report drill-downs.
  [LEAN historical data provider](https://www.quantconnect.com/docs/v2/lean-cli/api-reference/lean-backtest)
  [QuantConnect results](https://www.quantconnect.com/docs/v2/cloud-platform/backtesting/results)
- Qlib records model training and signal and portfolio analysis in its
  workflow. This informed separately addressable training and test outputs.
  [Qlib workflow](https://qlib.readthedocs.io/en/latest/component/workflow.html)
- MLflow tracks dataset identity, schema, source, and use within a run.
  This informed the data version and manifest links.
  [MLflow datasets and lineage](https://mlflow.org/docs/latest/ml/dataset/)
- Alphalens groups factor diagnostics around information coefficients,
  quantile returns, and turnover. This informed the Factors and Signals tab.
  [Alphalens documentation](https://quantopian.github.io/alphalens/alphalens.html)
- MSCI documents Brinson and factor-based attribution. CFA Institute
  explains benchmark selection and its effect on interpretation. These
  informed the attribution data requirements and comparison checks.
  [MSCI performance attribution](https://www.msci.com/data-and-analytics/portfolio-management/performance-attribution)
  [CFA Institute performance evaluation](https://www.cfainstitute.org/insights/professional-learning/refresher-readings/2026/portfolio-performance-evaluation)
