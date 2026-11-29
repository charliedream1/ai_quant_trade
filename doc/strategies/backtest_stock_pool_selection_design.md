# Backtest Stock Pool Selection

## Current workflow

Standard and quick backtests accept a list of symbols. The graphical workshop
also accepts an existing resource pool and resolves its complete membership at
submission. Qlib Lab exposes the instrument files of the selected dataset. The
factor-monitoring service already has a mainland index catalogue and a versioned
membership store. Existing ETF baskets and resource pools supply additional
candidate lists.

## Selection workflow

Place the stock pool selector next to market and dates in standard backtests,
quick backtests, the graphical workshop, and Qlib Lab.

| Source | Selection |
| --- | --- |
| Public pools | Offer CSI 300, CSI 500, CSI 1000, and the existing broad-market and sector ETF baskets where compatible. Offer Hang Seng or US index pools when an approved provider or the selected dataset supplies their member lists. |
| Saved pools | Load the current market's watchlist or a named resource pool. Allow users to start from all members and narrow the selection. |
| Manual selection | Search by code or name, select rows with checkboxes, select the visible page, and clear the selection. Keep the selected rows and an explicit count as the user searches or changes page. Preserve pasted symbol lists as an input path. |
| Rule-based selection | Rank a chosen candidate pool using high liquidity, positive momentum, low volatility, or a composite of those measures. Use the existing historical data and factor calculations where suitable. Provide a date, observation window, and maximum member count. Show ranking values and allow editing the resulting list. |
| Workflow test pool | Preselect two or three configured securities per market for a quick check of submission, execution, and result retrieval. Qlib takes up to three instruments from the selected dataset or frozen predictions in symbol order. Record the workflow-validation purpose in the saved pool. |

Use 20 trading sessions and the top 20 securities as the initial rule defaults.
The liquidity rule uses average traded value where available. The momentum rule
uses a trailing price return. The low-volatility rule uses the dispersion of
daily returns. The composite ranks the available measures across the same
candidate set. Deterministic symbol ordering resolves ties. Report missing data
and insufficient history in the preview.

## Historical coverage and reproducibility

For fixed-pool backtests, select public members and compute rules using data
available before the first evaluated session. When the same list defines
training, use the cutoff before the first training session. Save the source,
market, cutoff, rule settings, coverage, and exact selected symbols with the
run. A public provider with only a current list supports a visibly marked
current-membership research mode with explicit opt-in. Offer historically
verified membership as the standard index backtest path.

Qlib uses the selected dataset's instrument coverage and native membership
intervals. Apply explicit user selections as a subset of eligible instruments
and persist the resolved subset. Frozen predictions remain linked to their
training pool. Evaluation may use a subset of its covered securities. A
different training universe needs a new training run. [Qlib instrument storage](https://github.com/microsoft/qlib/blob/main/qlib/data/storage/file_storage.py)

Respect each engine's market and symbol limits. A complete index may exceed the
workshop's current limit. In that case show the count and support a user-selected
or rule-selected subset. Keep checked selections stable at submission, with a
validation message for incompatible markets, removed members, empty selections,
and missing price coverage.

## Verification

Check index membership against dated evidence and compare automatic ranks
with a calculation restricted to the selected cutoff. In browser tests, change
sources, search, select rows across pages, and verify that the submitted
experiment uses those exact symbols. Run a real small-sample backtest and
confirm that its reports and saved artifacts retain the pool and provenance.
Repeat the checks for a selected Qlib subset using frozen signals.

Historical source references include the [CSI sample adjustment rules](https://www.sse.com.cn/market/sseindex/calculation/c/10798408/files/b23afc2067304f9393e17bd06b253ced.pdf)
and the [Hang Seng index methodology guide](https://www.hsi.com.hk/static/uploads/contents/en/dl_centre/methodologies/index_methodology_guide_e.pdf).

## Acceptance results

The Windows browser run loaded a named resource pool in ordinary backtesting
and retained checked securities across two pages in the strategy library. The
workshop screened four archived mainland ETFs by 20-session momentum before
April 1, 2025. It ran the selected two ETFs through June 30 and recorded the
exact symbols and archived data reference. Qlib trained on three selected ETFs
and backtested one of their frozen signals. A live CSI 300 current-membership
lookup returned 300 securities.

The built-in public provider supplies current CSI memberships. Historical
membership requires a dated registered list or provider instrument file.
Other markets can use saved pools, registered histories, and native dataset
memberships where the engine and dataset support the market.
