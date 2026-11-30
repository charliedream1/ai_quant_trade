# Research and Execution Workflow Usability

Date 2026-11-27 (UTC+08:00). Task 8 implementation and acceptance.

## Market Research

Use the sidebar for Market Analysis, Stock Analysis, Watchlist Pools, and
Stock Screening. Repair embedded navigation so the market and stock links
appear only where a standalone page needs navigation. Keep Quotes and
Sectors, Macroeconomics, and Market News as Market Analysis tabs. Move
watchlist group and pool controls into Watchlist Pools. Let the user open
a pool in Stock Screening and open a candidate in Stock Analysis.

Keep one page-header AI analysis action. Move access to historical
macroeconomic model reports into the Report Library and retain links to
saved results. Map old screening and resource-pool tab URLs to their new
sidebar views and preserve the applicable route context, browser history,
and cancellation behavior.

Show the source-provided summary and a visible original-source link in
each news result. Indicate when the provider omitted either field. Keep
geography and topic filters and keyword strength tied to the same result
scope. Use existing summary, source, and publication fields, escape
provider text, and validate external links.

## Strategy Construction

Use one **Factor Research** entry with **Monitoring** and **Mining**.
Monitoring checks configured factors on the selected universe and time
window. Mining produces candidates and tests them through the existing
Alpha research process. Give mining a guided sequence for loading data,
choosing a research method, reviewing candidates, freezing the candidate
set, running validation, and opening results. Place theme refinement and
market-regime experiments under clearly labeled research modes. Show the
input needed and the next available action at each stage. Retain old
Alpha links and research IDs, and keep the existing evidence, review, and
holdout rules active.

Use one **Strategy Library** with **My Strategies** and **Preset Templates**
as views. A preset can be inspected, configured, or saved as a named strategy.
Keep existing strategy identifiers and links to Edit and Backtest, and
resolve previous preset and strategy-management links to the appropriate
view.

Reproduce the graphical workshop error through the button and compare the
submitted version, market, symbols, dates, and data snapshot with the
engine request and the durable run. The current service regression can save
two versions and backtest the earlier one with controlled data. Browser
reproduction and data-dependent error cases are acceptance items. Make
the saved-version selection explicit and report invalid inputs, missing
history, or execution failures next to the run controls. Verify the
resulting metrics, trades, and report against the selected version.

## Qlib Lab

The current lab exposes YAML and provider paths and a run registry. The
current probe found Qlib and its runner in the existing isolated Qlib
environment, while the Web process reports Qlib missing. The configured
recipe and local provider directory were unavailable to the probe.

Have the Web app probe the configured isolated runtime and present a guided
selector for a registered dataset, strategy, model, date range, and
benchmark. Generate a reproducible run configuration from supported recipes
and use the existing runner and run records. Show the missing setup item
next to the run button. Run a selected experiment with progress, cancellation
and run history. Expose training metrics, portfolio performance, return and
drawdown curves, and the result artifacts that the run produced. Provide
dataset registration and verify a real Qlib training and backtest on a small
documented dataset.

## AI Workbench and Workflow Center

Resolve WorkBuddy model availability and launch readiness independently.
The current WorkBuddy probe found the installation and login files. The
configured product catalogue file was missing, so discovery returned zero
models and launch validation failed. Display actionable status for each
check. Reuse the shared daily
catalogue and explicit refresh across the workbench, floating assistant,
and reports. Verify provider switching and an actual text run through the
configured WorkBuddy profile when available.

Make the Workflow Center an editor and runner for supported research
workflows. Start from registered templates and let the user create a draft,
configure or reorder supported steps, validate inputs, save a version, and
run that version. Show step status, dependencies, failures, cancellation,
history, and links to outputs. Reuse existing Skill and research services for
execution. Keep read-only evidence and attribution views available from run
results. Use the existing authorization and confirmation flows for operations
that affect live accounts.

## Acceptance

- In Chromium, verify the sidebar, old routes, back and forward navigation,
  narrow layouts, and page-scoped loading and cancellation. Check summaries
  and source links using records with and without provider metadata.
- Exercise watchlist selection through screening into stock analysis, preset
  selection through saving into the library, and graph editing through saved
  version backtest. Verify progress and errors with a controlled failure.
- Verify factor monitoring and the guided mining stages against the existing
  study results and gate events. View a completed Qlib run with actual metrics.
- Test the WorkBuddy catalogue using configured, unavailable, and failed
  conditions. Edit, save, run, reopen, and cancel a Workflow Center recipe.
  Reopen persisted results from a fresh browser tab.
- Run focused Python, browser, and documentation checks. Check both project
  and configured local runtime startup and stop test-owned services after
  verification.

## Verification record

The Windows verification passed 62 focused cases, including navigation and
pool transfer, news summaries and links, model selection, saving and opening a
workflow version, executing through the browser, and backtesting a saved
workshop version. WorkBuddy returned a live response through its free model.
An isolated pyqlib 0.9.7 run trained the linear recipe and completed a
100-session portfolio backtest on generated Qlib-format bars. It exported
training and portfolio metrics and an equity and drawdown curve. The local
installation lacked a configured production Qlib dataset.
