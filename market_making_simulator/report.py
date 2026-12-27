"""Text, Markdown, CSV and JSON reports."""
from __future__ import annotations

import csv
import io
import json
from dataclasses import asdict

from .model import SCENARIOS, STRATEGIES
from .simulator import MARKOUT_STEPS, Result, Summary, sparkline


def money(value: float) -> str:
    sign = "-" if value < 0 else ""
    return f"{sign}SGD {abs(value):,.2f}"


def result_text(result: Result) -> str:
    lines = [
        f"Market making simulation: {result.strategy} in the {result.scenario} market",
        f"Seed {result.seed}, {result.steps} steps, final mid SGD {result.final_mid:,.2f}",
        "",
        f"Fills: {len(result.fills)} ({result.buys} buys, {result.sells} sells, "
        f"{result.informed_fills} informed), {result.volume} shares",
        f"Spread capture:      {money(result.spread_capture)} "
        f"({result.capture_per_share:+.4f} per share)",
        f"Inventory mark:      {money(result.inventory_mark)}",
        f"Final PnL:           {money(result.pnl)} "
        f"(cash {money(result.cash)}, inventory {result.inventory:+d} shares)",
        f"Largest position:    {result.max_inventory} shares",
        f"Worst drawdown:      {money(result.max_drawdown)}",
        f"Markout ({MARKOUT_STEPS} steps):  {result.markout_per_share:+.4f} SGD per share "
        "against the maker",
        "",
        f"PnL path:  {sparkline(result.pnl_path)}",
        f"Mid path:  {sparkline(result.mid_path)}",
        "",
        "Simulated only. Sample settings, no live prices, not financial advice.",
    ]
    return "\n".join(lines)


def result_markdown(result: Result) -> str:
    rows = [
        ("Fills", f"{len(result.fills)} ({result.buys} buys, {result.sells} sells, "
                  f"{result.informed_fills} informed)"),
        ("Shares traded", str(result.volume)),
        ("Spread capture", f"{money(result.spread_capture)} "
                           f"({result.capture_per_share:+.4f} per share)"),
        ("Inventory mark", money(result.inventory_mark)),
        ("Final PnL", money(result.pnl)),
        ("Final inventory", f"{result.inventory:+d} shares"),
        ("Largest position", f"{result.max_inventory} shares"),
        ("Worst drawdown", money(result.max_drawdown)),
        (f"Markout, {MARKOUT_STEPS} steps", f"{result.markout_per_share:+.4f} SGD per share"),
    ]
    lines = [
        f"# {result.strategy} in the {result.scenario} market",
        "",
        f"Seed {result.seed}, {result.steps} steps, final mid SGD {result.final_mid:,.2f}.",
        "",
        "| Measure | Value |",
        "|---|---|",
    ]
    lines += [f"| {name} | {value} |" for name, value in rows]
    lines += ["", "Simulated only. Sample settings, no live prices, not financial advice."]
    return "\n".join(lines)


def result_dict(result: Result) -> dict:
    data = {k: v for k, v in asdict(result).items()
            if k not in ("fills", "pnl_path", "inventory_path", "mid_path")}
    data["fills"] = len(result.fills)
    data["buys"] = result.buys
    data["sells"] = result.sells
    data["informed_fills"] = result.informed_fills
    data["volume"] = result.volume
    data["capture_per_share"] = result.capture_per_share
    return data


SUMMARY_COLUMNS = [
    "scenario", "strategy", "runs", "mean_pnl", "stdev_pnl", "worst_pnl",
    "best_pnl", "mean_capture", "mean_inventory_mark", "mean_fills",
    "mean_max_inventory", "mean_drawdown", "mean_markout_per_share",
    "profitable_share",
]


def summaries_text(summaries: list[Summary]) -> str:
    header = (f"{'Scenario':<10} {'Strategy':<12} {'Mean PnL':>10} {'Std dev':>9} "
              f"{'Worst':>10} {'Capture':>10} {'Inv mark':>10} {'Fills':>6} "
              f"{'Max pos':>8} {'Drawdown':>9} {'Markout':>9} {'Win %':>6}")
    lines = [header, "-" * len(header)]
    for s in summaries:
        lines.append(
            f"{s.scenario:<10} {s.strategy:<12} {s.mean_pnl:>10,.2f} "
            f"{s.stdev_pnl:>9,.2f} {s.worst_pnl:>10,.2f} {s.mean_capture:>10,.2f} "
            f"{s.mean_inventory_mark:>10,.2f} {s.mean_fills:>6,.1f} "
            f"{s.mean_max_inventory:>8,.1f} {s.mean_drawdown:>9,.2f} "
            f"{s.mean_markout_per_share:>+9.4f} {s.profitable_share * 100:>5.0f}%"
        )
    lines += ["", "Money in SGD. Simulated only, sample settings, not financial advice."]
    return "\n".join(lines)


def summaries_markdown(summaries: list[Summary]) -> str:
    lines = [
        "| Scenario | Strategy | Mean PnL | Std dev | Worst | Capture | Inv mark | "
        "Fills | Max pos | Drawdown | Markout | Win % |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in summaries:
        lines.append(
            f"| {s.scenario} | {s.strategy} | {s.mean_pnl:,.2f} | {s.stdev_pnl:,.2f} | "
            f"{s.worst_pnl:,.2f} | {s.mean_capture:,.2f} | {s.mean_inventory_mark:,.2f} | "
            f"{s.mean_fills:,.1f} | {s.mean_max_inventory:,.1f} | {s.mean_drawdown:,.2f} | "
            f"{s.mean_markout_per_share:+.4f} | {s.profitable_share * 100:.0f}% |"
        )
    lines += ["", "Money in SGD. Simulated only, sample settings, not financial advice."]
    return "\n".join(lines)


def summaries_csv(summaries: list[Summary]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=SUMMARY_COLUMNS)
    writer.writeheader()
    for s in summaries:
        row = asdict(s)
        writer.writerow({k: (round(row[k], 4) if isinstance(row[k], float) else row[k])
                         for k in SUMMARY_COLUMNS})
    return buffer.getvalue().strip()


def summaries_json(summaries: list[Summary]) -> str:
    return json.dumps([asdict(s) for s in summaries], indent=2)


def catalogue_text(scenarios=None, strategies=None) -> str:
    scenarios = scenarios or SCENARIOS
    strategies = strategies or STRATEGIES
    lines = ["Scenarios (all made up):"]
    for s in scenarios.values():
        lines.append(
            f"  {s.name:<10} vol {s.volatility:.2f}/step, drift {s.drift:+.3f}/step, "
            f"jump chance {s.jump_probability:.1%}, jump size SGD {s.jump_size:.2f}"
        )
        lines.append(f"             {s.description}")
    lines += ["", "Strategies:"]
    for s in strategies.values():
        limit = "no limit" if s.inventory_limit >= 10_000 else f"limit {s.inventory_limit}"
        lines.append(f"  {s.name:<12} {s.kind}, {limit}, lot {s.lot_size}")
        lines.append(f"               {s.description}")
    return "\n".join(lines)
