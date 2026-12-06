# Live Skill Feedback and Stock Research Reliability

## Live CLI feedback

Give each CLI-based Skill report view a live, bounded log. Route native process and generation events through the shared report event store. Display time, provider, process stage, visible feedback, and terminal outcome. Keep the report preview independent from its log, preserve the log on reopening a run, and suppress stale updates after navigation. Redact credentials and private paths before storing or displaying events. Keep tool arguments, prompts, and private model reasoning outside the public log.

The embedded report status endpoint currently filters out the `message` events produced by Codex commentary. WorkBuddy commentary publishes a start marker and final usage, while its shared transport can observe live provider events. Add a shared public event mapping for both provider paths and use it in the inline report panel and the embedded report page. For a silent provider, show its last observed stage and elapsed time.

## Stock search and technical indicators

Reuse the market-scoped security master and its exact and partial search. Place a combobox directly under the stock input, rank exact identifiers and names first, and update partial code, name, pinyin, and alias suggestions after a short debounce. Cancel stale lookups and show loading, empty, and unavailable states. Support mouse selection, arrow keys, Enter, and Chinese IME composition. Requests and selections use the current market and navigation revision.

The current interface already includes a suggestion request, but it closes the list before requests and silently clears it on errors. Baseline verification covers the existing alias path and will be extended to successive queries, errors, exact codes, and market changes.

Make the technical indicator table publish as soon as valid bars arrive. Explain each computed indicator with its observed values, direction, and decision thresholds. Show the bars needed when warm-up is insufficient. Keep optional benchmark, news, and report fetching independent of the core indicator results. Show an explicit unavailable state when the selected market or provider has no usable bars.

## Balance sheet

Show balance-sheet readiness and data source beside the table. The current financial view builds a full company snapshot for three statements, then processes any requested peers before publishing the first financial payload. Format only the selected statement on each tab change. Publish a balance-sheet slice as soon as the primary statement yields a valid, matching reporting period. Use bounded source waits with clear failure, incomplete, and dated cache states. Complete peer comparisons and the frozen combined snapshot independently while retaining provenance and matching report periods. Leaving the tab must release its page-owned work.

## Risk footer and Skill graph

Attach the bilingual risk notice to the visible content boundary for each user-facing view, including lazy Gradio panels, standalone views, and embedded report pages. Keep one notice in each reading flow and verify it at the actual bottom of the scroll container across desktop and narrow layouts. Inspect shared shell footer selectors that can hide the application notice along with framework chrome.

Give Skill graph submission an immediate visible status before source validation. Display provider and model readiness, the run identifier, stage-based progress, and the same sanitized CLI feedback used for reports. Show the actual reason when a provider cannot launch or a request is invalid. Reuse the current task ownership for cancellation, avoid duplicate jobs, and keep navigation available while the graph runs. Show a clear terminal state for completion, partial evidence, failure, or cancellation. An unavailable WorkBuddy login should surface an actionable state, with any other verified graph provider available for selection.

## Acceptance

- Verify all market and stock report presets expose sanitized feedback before completion. Use browser simulations for provider failure and delayed responses, and a real CLI when its runtime is available.
- Type progressively longer codes and names in Chromium. Assert candidate updates, exact-result ordering, keyboard selection, and rejection of stale responses after market changes.
- Verify indicator rows from known bars, insufficient warm-up, and a slow optional source. Verify balance-sheet rows render while another statement or peer request is delayed, and show a useful terminal error when the balance source fails.
- Open every primary workspace and its routed subviews. Scroll to the bottom and verify the visible bilingual risk notice on desktop and narrow layouts.
- Generate a Skill graph with controlled evidence, inspect early feedback and the final graph, and verify blocked provider, cancellation, and historical reopening.
