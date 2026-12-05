# Paper Accounts and Simulated Orders

Open **Simulation → Paper Accounts** to create a manual account or manage a portfolio account from the strategy workshop. Select an account in the overview and open its management page to inspect the same ledger.

Under **Configuration and monitoring**, select a market-compatible resource pool and a strategy. Save the parameters and monitoring interval. The default interval is 15 minutes. Enable scheduled monitoring or run a check on demand. Strategy-generated paper orders have a separate control. Daily Python strategies use completed bars from before the current trading session. Portfolio strategies use the strategy workshop's daily execution rules. The scheduler skips markets without a covered trading calendar.

Create one account per experiment to set independent capital, pools, strategy parameters, and monitoring intervals. Each account has its own scheduler job and ledger. Pausing one account leaves the other accounts on their own schedules.

Manual paper accounts poll quotes during the configured session, check open orders, and update valuation. When automated orders are enabled, Python strategies use prior completed daily bars once per trading session. The paper engine prices submitted orders using the available quote and account execution rules. Portfolio accounts update from daily bars after the close and use the daily open to model fills for pending targets from the prior session.

APScheduler handles scheduling. The in-project engine calculates fills from quotes or daily bars using the account's limit price, lot size, fees, and slippage rules. Under real-data mode, A-share quotes use Tencent with optional TDX, Sina, and Eastmoney fallbacks. Hong Kong quotes use Tencent. US quotes currently use simulated data. Public quotes can be delayed.

Inspect pending orders and fills. Compare positions, cash and transaction costs against the order details. The dashboard refreshes the selected account when the ledger changes. [Execution settings](backtest_execution.md)
