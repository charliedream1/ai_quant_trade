# Stock Research, Watchlist Pools, and Qlib Workflows

Date 2026-11-28 (UTC+08:00).

## Stock research

Filter available company news by publication date. Default to the latest 30
calendar days in the application market timezone. Allow shorter, longer, and
custom windows. Retain recent research reports as a separate list. Show the
applied dates, result count, and lack of coverage when appropriate.

Use the same financial snapshot for statements and disclosure records. Group
each reporting period by statement and source announcement date. Show coverage,
available indicators, and source details. Leave unknown announcement dates
explicit. Keep the risk view focused on price and liquidity measures.

## Watchlist pools and screening

Use one market research page with Current Watchlists, Strategy Screening, and
Excel Import and Export tabs. Keep pool selection visible above the tabs. Show
watchlist groups by name. Move the existing preview and confirmation workflow
into the transfer tab and export the selected pool for the current market.
Preserve market filters, leading zeroes on security codes, and literal cell
text. Forward earlier resource and screening links to their corresponding tabs.

## Relationship graph and workshop

Add a fast preview of direct, sourced relationships from the latest saved rule
result for the selected security and market. Show the observation date and
whether the underlying run was partial. A cache miss offers a rule query to
populate the preview. Rule and CLI modes retain page-owned tasks, separate
progress, and cancellation. Validate the recovered preview against saved graph
evidence.

If an embedded module URL resolves to the root workspace, recover the intended
module and current page lifetime before the inner shell initializes navigation.
Verify normal entry, indirect entry, and return from older links in Chromium.

## Qlib experiments

Use separate training and backtesting views. Training records retain model
metrics, out-of-sample forecasts, dates, and artifact integrity metadata. A
backtest selects a finished training run and a portfolio policy. It consumes
the recorded prediction window and records its source training ID. The
historical combined API remains available for existing callers.

List upstream model profiles with dependency status from the isolated runtime.
Validate runnable profiles on reproducible data with nonoverlapping train,
validation, and prediction windows. Keep optional runtime dependencies visible
in the catalogue when they are unavailable. [Qlib model benchmarks](https://github.com/microsoft/qlib/blob/main/examples/benchmarks/README.md)
