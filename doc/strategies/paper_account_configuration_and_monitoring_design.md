# Paper Account Configuration and Monitoring

## Account workspace

Add **Paper Accounts** under **Simulation**, alongside the backtest and attribution views. Promote the existing simulated-account controls to this view. Keep existing backtest links working and carry the selected account identifier when opening an account from a completed backtest.

The account list shows account name, market, strategy version, monitoring state, last successful update, and next scheduled run. Selecting an account opens three sections.

| Section | Contents |
| --- | --- |
| Overview | Cash, holdings, valuation and timestamp, NAV, daily and cumulative P&L, and open orders |
| Configuration and monitoring | Market, resource pool, strategy and parameter snapshot, monitoring interval, execution policy, start, pause, and run history |
| Orders and fills | Manual order entry, order state, fills, fees, and reconciliation details |

The dashboard displays the selected simulated account and links directly to its account workspace. Include an account selector, last update, and current monitoring state. Opening the dashboard reads the latest recorded ledger snapshot. The strategy workshop and resource pool pages can link to the account configuration with a selection prefilled. The automation workspace can show account monitoring executions through the shared scheduler history.

## Configuration

Allow the user to select an existing or new account, its market, and a compatible resource pool. Show the constituent count and use a dated membership snapshot for each execution. Reject empty pools when enabling strategy execution. Capture the selected strategy and its executable version and parameter snapshot. Strategy and pool updates take effect when the user saves them. Record which settings each run used.

Offer separate monitoring and simulated strategy execution controls. Monitoring can update quotes, pending order matching, and valuation at a configurable interval during the account market's trading sessions. The proposed default is 15 minutes. Simulated strategy execution can be enabled explicitly with the same account configuration. Run each strategy on its supported bar frequency. A daily strategy evaluates completed daily bars and uses its existing execution timing. Support on-demand runs and display the scheduled next run and last outcome. Skip unsupported market or capability combinations at configuration time.

The manual paper account and portfolio workshop account currently use distinct ledgers. The account workspace can list both and dispatch each through its existing execution path. Links and task records identify the account type and identifier together. Existing manual accounts remain usable after migration. Unconfigured accounts can continue manual trading and start with automated strategy execution paused.

An account can change markets before it has orders, holdings, or recorded strategy decisions. The change applies the new market currency and execution defaults. Accounts with trading history use one market for the life of the ledger. The account page links to the shared resource-pool manager and strategy library. It displays the selected strategy's description and detected trigger, and offers explicit registration of bundled strategy examples.

Daily bar strategies evaluate once per trading session. Quote-driven strategies expose a polling interval and receive an eligible quote through the tick interface. The account snapshots the decision and its orders by polling interval for idempotency. Quote rules that remain true can issue another order on the next interval. Portfolio strategy decisions stay on the daily accounting schedule.

Manual accounts can edit buy and sell commission, minimum commission and percentage slippage. These settings apply to future fills. Historic fills retain the policy values used at execution. The fill ledger shows transaction time, symbol, side, quantity, price, and fee across pages.

## Ledger updates

Use the existing paper execution services for order validation, fees, lot size and settlement. Commit the fill, order status, cash, and position changes together. Give each automated decision a stable execution identity so repeated dispatch, reload, or restart cannot book it twice. Apply the same position and cash checks to manual and automatic orders.

Revalue positions against eligible quotes and preserve the valuation timestamp and source. Make the fill and updated ledger immediately readable after a successful write. Publish a fresh account snapshot and refresh the corresponding account view and dashboard card without requiring a manual search or refreshing unrelated dashboard sections. Record the latest valid market value and data status when a provider is unavailable. Compute daily P&L against the prior market-session close snapshot under the same account's valuation policy. Use each account's own market calendar and currency.

## Acceptance

- In the browser, create and open an account from the dashboard and from a completed backtest. Choose a market, resource pool, strategy version, and monitoring frequency. Save the configuration and verify it reloads after service restart.
- Use a small, controlled market replay to confirm monitor-only and strategy execution behavior, manual orders, scheduled runs, pause and resume, and rejected orders. Verify the next scheduled time under the relevant market calendar.
- Reconcile fills, cash, fees, holdings, daily P&L, and NAV against the event sequence. Verify that opening the dashboard shows the selected account's latest snapshot. Check duplicate scheduling, delayed quotes, and two accounts running independently.
