"""Reconcile simulated portfolio P&L to positions, fills, and cash movements."""

from collections import defaultdict


class Attribution:
    def __init__(self, initial):
        self.initial = initial
        self.security = defaultdict(float)
        self.sleeves = defaultdict(float)
        self.interest = 0.0
        self.reserve = 0.0
        self.costs = 0.0

    def record(self, before, before_prices, after, after_prices, fills, flows):
        symbols = set(before["positions"]) | set(after["positions"])
        for symbol in symbols:
            self.security[symbol] += after["positions"].get(symbol, 0) * after_prices.get(symbol, 0) - before[
                "positions"
            ].get(symbol, 0) * before_prices.get(symbol, 0)
        for order in fills["orders"]:
            if order.get("quantity", 0):
                direction = -1 if order["side"] == "buy" else 1
                fees = (order.get("costs") or {}).get("total", order.get("commission", 0))
                self.security[order["symbol"]] += direction * order["quantity"] * order["price"] - fees
                self.costs += fees + order.get("slippage_cost", 0)
        for flow in flows:
            if "cash_income" in flow:
                self.security[flow["symbol"]] += flow["cash_income"]
            if flow["type"] == "cash_interest":
                self.interest += flow["amount"]
        transfers = {flow["sleeve"]: flow["capital_flow"] for flow in fills["capital_flows"]}
        for key, sleeve in after["sleeves"].items():
            self.sleeves[key] += sleeve["nav"] - before["sleeves"][key]["nav"] - transfers.get(key, 0)
        self.reserve += (
            (after["nav"] - before["nav"])
            - sum(sleeve["nav"] - before["sleeves"][key]["nav"] for key, sleeve in after["sleeves"].items())
            + sum(transfers.values())
        )

    def report(self, equity, benchmark):
        pnl = equity - self.initial
        benchmark_return = benchmark / self.initial - 1
        return {
            "basis": "initial_capital",
            "net_return": pnl / self.initial,
            "gross_before_execution_costs": (pnl + self.costs) / self.initial,
            "benchmark_return": benchmark_return,
            "net_excess_return": pnl / self.initial - benchmark_return,
            "execution_cost_drag": self.costs / self.initial,
            "security_pnl": dict(sorted(self.security.items())),
            "sleeve_pnl": dict(sorted(self.sleeves.items())),
            "cash_interest": self.interest,
            "reserve_pnl": self.reserve,
            "security_residual": pnl - sum(self.security.values()) - self.interest,
            "sleeve_residual": pnl - sum(self.sleeves.values()) - self.reserve,
        }
