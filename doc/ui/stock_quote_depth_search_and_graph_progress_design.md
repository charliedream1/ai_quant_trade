# Stock Quote Depth, Security Search, and Graph Progress

Date 2026-11-28 (UTC+08:00).

## Five-level quote depth

Add a compact five-level order book to the current security above the stock
research tabs. Display bid and ask prices and sizes at each level with the
quote source, currency, size unit, and provider timestamp. Give it an
independent refresh action. Reuse the existing quote request and cache where
the provider supplies depth. Keep unknown size, unavailable levels, and
delayed quotes visible as distinct states.

The November 27 Tencent snapshots for Shanghai 600519 and Shenzhen 000001
contained five bid and five ask levels. The snapshot for Hong Kong 00700
returned prices at the top of book with zero size and empty deeper levels.
Validate the size units and fallback adapters before displaying them. Use the
current quote entitlement and field availability to determine coverage.
[AKShare quote and depth reference](https://akshare.akfamily.xyz/data/stock/stock_quote.html)

## Quote and sector action

Label the action **查询** in Chinese and **Query** in English. Keep the action
beside the board controls and retain its independent index, trend, and sector
updates. Keep the benchmark-only action separately identifiable.

## Security selection

Reuse the market-scoped securities search endpoint and local security master.
Suggest names and codes as the user types, with the exchange visible for each
match. Handle Chinese input composition and offer mouse and keyboard selection.
Debounce requests, cancel superseded searches, and discard results from a prior
query or market. The lookup and selection should complete independently of
market data, financial statements, and graphs. Inspect the local catalogue's
coverage and support direct entry for valid codes outside the catalogue.

The current input handler marks the entire stock view as pending on every
edit. Its stylesheet hides the analysis panels until a Gradio callback resolves
the input and resets more than two dozen outputs. Keep tabs and controls mounted
while editing. On selection, update the security label and page revision
immediately, clear stale results against that revision, and cancel previous
work. A failed or slow section read should affect only that section.

A Chromium baseline confirmed that typing hides the active analysis panel
before the user commits a symbol. In that isolated run, the local search
request took 809 ms and the graph controls appeared 762 ms after clicking the
tab with an edited code. Measure first worker progress separately, because
the tab can render before any graph job begins.

## Relationship graph

Trace tab entry, graph submission, first progress, and rendering separately.
Keep the controls and current status visible during security changes. On tab
entry show whether a graph is ready or awaits a query. On submission show an
immediate acknowledgement and then the reported worker stage and elapsed time.
Use indeterminate progress while a provider is working. Surface completion,
partial coverage, failure, and cancellation beside the query controls. Deliver
the final graph separately from progress updates. Tie rule and CLI tasks to
the current security and page revision so switching mode, security, or tab
can stop the previous task and suppress its later output.

## Acceptance

Compare five-level results with public A-share provider snapshots. Exercise
partial or missing depth on Hong Kong and US feeds and verify size units.
Measure cold and warm suggestions, commit a stock by keyboard, switch markets,
and change symbols rapidly with deliberately delayed responses. Verify the
browser remains responsive during a stalled rule query and a stalled CLI graph,
reports progress, renders the correct result, and stops work on navigation.
Recheck the existing query and technical controls, record timings and browser
screenshots, and run focused tests and both strict MkDocs builds.

Chromium verified complete bids and asks for 600519 and unavailable deep
levels for 00700. The stalled rule worker exposed its checkpoint stage while
the health endpoint and stock tabs remained responsive. Switching tabs or
construction mode stopped the owned rule worker. The stalled CLI fixture
displayed the extraction stage and elapsed time and responded to cancellation.
The saved-result tests verified automatic rendering and exact export bytes.
