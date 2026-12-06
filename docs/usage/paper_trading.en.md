# Paper Accounts and Simulated Orders

Open **Simulation → Paper Accounts** to create a manual account or manage a portfolio account from the strategy workshop. Select an account in the overview and open its management page to inspect the same ledger.

Under **Configuration and monitoring**, select a shared resource pool and a strategy. The account shows the strategy description and trigger. You can add bundled examples as usable strategies. Set the polling interval for quote-driven strategies. Its default is 15 minutes. Enable scheduled monitoring or run a check on demand. A separate control enables strategy-generated paper orders. The scheduler skips markets without a covered trading calendar.

An unused account can switch markets. Once the account has trading or decision records, it keeps its market and currency. Manual accounts can set buy and sell commission, minimum commission, and percentage slippage for future fills. **Fills and fees** shows the time, symbol, side, quantity, price, and fee across pages.

Manual order entry resolves symbols in the account's saved market. Hong Kong fills require dated board-lot metadata for the security in the account's execution configuration.

Switching accounts or saving a different market clears the symbol field and shows the account's market. The order form appears for manual accounts. Portfolio accounts show their portfolio ledger.

Create one account per experiment to set independent capital, pools, strategy parameters, and monitoring intervals. Each account has its own scheduler job and ledger. Pausing one account leaves the other accounts on their own schedules.

Manual paper accounts check open orders and update valuation. When automated orders are enabled, daily strategies evaluate prior completed bars once per trading session. Quote strategies evaluate an eligible quote at each configured interval. The paper engine prices submitted orders using the available quote and account execution rules. Portfolio accounts update after the close and use the daily open to model fills for pending targets from the prior session.

APScheduler handles scheduling. The in-project engine calculates fills from quotes or daily bars using the account's limit price, lot size, fees, and slippage rules. Under real-data mode, A-share quotes use Tencent with optional TDX, Sina, and Eastmoney fallbacks. Hong Kong quotes use Tencent. US quotes currently use simulated data. Public quotes can be delayed.

Inspect pending orders and fills. Compare positions, cash and transaction costs against the order details. The dashboard refreshes the selected account when the ledger changes. [Execution settings](backtest_execution.md)
