# Background Backtests and AI Workbench Tasks

## Lifecycle

Submitting a backtest from Simulation or the screening page returns a task ID from the shared backtest queue. The queue runs the task independently of the page. The selected task ID identifies the row used for status and progress. The page loads saved charts and metrics after completion.

The AI Workbench submits a conversation turn to a bounded worker and records the final reply in the session history. The session accepts one running turn at a time. An inactive page pauses its status updates. Returning to the page reloads the selected session and displays any active progress or saved answer. Insight reports use their saved report ID and Workflow Center jobs use their existing run records.

Page navigation continues to release transient page queries and subscriptions. Submitted work has its own deadline and execution state. The background work covered here runs during the service lifetime.

Keep the shared Gradio response feed available across navigation revisions. When a direct callback finishes for an inactive view, clear its pending state without rendering stale outputs. Store the selected conversation ID in the browser session so recovery also works from the collapsed session settings.

## Verification

Use an isolated workspace and a controlled slow model response to verify that navigation leaves the producer running and that the original session receives its reply. Start a small backtest, visit a different module during execution, finish the run there, and return to verify the same ID and saved metrics.

The December 3 Chromium run used three A-share securities from January 5 through June 30, 2026, with 116 daily observations per symbol. The WorkBuddy CLI run used `hy4flash-free`. Both jobs were active after switching away, both finished in the background, and returning restored the original results.
