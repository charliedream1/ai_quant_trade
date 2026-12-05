# Action Guards and Market Research Responsiveness

## Submit an action once

Track pending work for each action and browser view. A button that starts a query, refresh, generation, export or mutation shows a busy state immediately and accepts the next click after success, failure or cancellation. Group actions that would start the same work. Keep the guard for queued callbacks until the terminal event arrives and for background generation until the job reaches a terminal state. Apply the same rules to keyboard and programmatic form submission. Navigation and cancellation controls remain available during work.

Use the shared browser request lifecycle for Gradio and explicit request state in standalone panels. Add server-side deduplication where repeated submissions can create persisted tasks or duplicate writes. Scope identity to the user, view or session and normalized action inputs as appropriate. Keep automatic filter inputs responsive and discard results belonging to obsolete view revisions.

## News dates and categories

The news service already queries a seven-day window, but the interface offers no date inputs. Show presets for today, the past seven days, and the past thirty days, plus an inclusive custom start and end date. Default to the past seven calendar days using the configured news time zone. Apply the range to both the list and keyword strength. Validate dates before contacting a provider and include the resolved date range in the query cache key.

Present the rules-based geography using labels that describe the detected evidence. Use “Domestic and overseas” when the title or summary matches both sets of region terms. Use “No region identified” when neither set matches. Explain the two cases next to the filter and apply the same labels to rows and other surfaces that display these categories. Retain the current stored category identifiers and the separate topic and company filters.

## Embedded AI analysis

Match the market workspace's typography, spacing, colors and light or dark theme. Use the same theme preference as the application when switching themes. Keep the four analysis actions visible near the report configuration, with a clear status beside any action that is unavailable.

The current page disables all four buttons together when the output volume, CLI runtime or selected model fails its readiness check. Local diagnostics confirmed that output storage, WorkBuddy model discovery, and Codex runtime discovery passed. WorkBuddy runtime discovery failed because its adapter could not find the expected resources bundle in the configured installation. Resolve supported CLI installations using the platform's existing profiles and verify the authenticated runtime. Surface actionable readiness messages for the CLI, model and output volume separately. Provide model refresh and another verified CLI when available. Each of the four actions should submit its own report preset in the embedded page.

Initialize report history, the remembered report, and CLI selection independently. Recover a remembered run using its server-side job status and lease. An orphaned run releases the generation controls. A failed or timed-out default WorkBuddy check can switch to Codex, and report history errors appear within the history panel. Serve the report script with a version derived from its content so browsers reload it after an update.

## Relation graph progress and cancellation

Render the graph controls before fetching evidence and show a compact progress card centered over the graph area while work is active. Use completed worker stages for the percentage and show the current stage, elapsed time and a cancel action. Give graph rendering its own stage and complete the indicator once the result is ready. Keep the workspace navigation available and allow market, symbol and view changes to take effect immediately.

Use the existing page owner to cancel work created by that view when the user leaves. Stop the worker or CLI and the polling subscription, release the task lease, and drop late results. A viewer of a saved run only owns the subscription. Distinct browser windows keep their own work. Use a bounded worker or bounded graph rendering payload for work that could otherwise block unrelated navigation.

## Acceptance

- Rapid-click real query, refresh and generation controls and compare accepted requests and jobs. Cover successful completion, errors and cancellation.
- Verify the default news window, inclusive date boundaries, keyword strength, and bilingual geography labels. Cover empty ranges and an invalid start and end date.
- In Chromium, inspect the embedded analysis in light and dark themes and submit all four presets through the browser. Exercise both missing and available CLI states and validate at least one report with a working CLI.
- Test both rule and CLI graphs with an intentionally blocked source. Check that the percentage and stage appear, another page opens immediately, and the previous task reaches cancellation without consuming further capacity. Check that a second window remains independent.
