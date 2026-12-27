"""Command line interface.

Exit codes: 0 fine, 1 a check failed (validate problems, or mean PnL below
--min-pnl), 2 bad input.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .model import SCENARIOS, STRATEGIES, load_scenarios
from .quoting import fill_probability, make_quote
from .report import (
    catalogue_text,
    result_dict,
    result_markdown,
    result_text,
    summaries_csv,
    summaries_json,
    summaries_markdown,
    summaries_text,
)
from .simulator import run_simulation, summarise

DEFAULT_DATA = Path(__file__).resolve().parent.parent / "data" / "scenarios.json"


def _scenarios(args) -> dict:
    if getattr(args, "data", None):
        return load_scenarios(args.data)
    return SCENARIOS


def _pick(table: dict, name: str, what: str):
    if name not in table:
        raise ValueError(f"unknown {what} {name!r}; choose from {', '.join(table)}")
    return table[name]


def cmd_run(args) -> int:
    scenario = _pick(_scenarios(args), args.scenario, "scenario")
    strategy = _pick(STRATEGIES, args.strategy, "strategy")
    result = run_simulation(scenario, strategy, seed=args.seed)
    if args.format == "json":
        print(json.dumps(result_dict(result), indent=2))
    elif args.format == "markdown":
        print(result_markdown(result))
    else:
        print(result_text(result))
    return 0


def cmd_compare(args) -> int:
    scenarios = _scenarios(args)
    chosen_scenarios = (
        [_pick(scenarios, name, "scenario") for name in args.scenario]
        if args.scenario else list(scenarios.values())
    )
    chosen_strategies = (
        [_pick(STRATEGIES, name, "strategy") for name in args.strategy]
        if args.strategy else list(STRATEGIES.values())
    )
    seeds = list(range(args.seed, args.seed + args.runs))
    summaries = [
        summarise(scenario, strategy, seeds)
        for scenario in chosen_scenarios
        for strategy in chosen_strategies
    ]
    if args.format == "json":
        print(summaries_json(summaries))
    elif args.format == "csv":
        print(summaries_csv(summaries))
    elif args.format == "markdown":
        print(summaries_markdown(summaries))
    else:
        print(summaries_text(summaries))
    if args.min_pnl is not None and any(s.mean_pnl < args.min_pnl for s in summaries):
        print(f"check failed: a mean PnL is below {args.min_pnl:,.2f}", file=sys.stderr)
        return 1
    return 0


def cmd_quote(args) -> int:
    scenario = _pick(_scenarios(args), args.scenario, "scenario")
    strategy = _pick(STRATEGIES, args.strategy, "strategy")
    quote = make_quote(args.mid, args.inventory, strategy, scenario, args.steps_left)
    print(f"Strategy {strategy.name}, scenario {scenario.name}")
    print(f"Mid SGD {args.mid:,.2f}, inventory {args.inventory:+d}, "
          f"{args.steps_left} steps left")
    print(f"Reservation price SGD {quote.reservation:,.4f}, "
          f"quoted spread SGD {quote.spread:,.4f}")
    for label, price in (("Bid", quote.bid), ("Ask", quote.ask)):
        if price is None:
            print(f"{label}: pulled, inventory limit reached")
        else:
            chance = fill_probability(abs(price - args.mid), scenario)
            print(f"{label}: SGD {price:,.4f} "
                  f"({price - args.mid:+.4f} from mid, fill chance {chance:.1%} this step)")
    return 0


def cmd_scenarios(args) -> int:
    print(catalogue_text(_scenarios(args)))
    return 0


def cmd_validate(args) -> int:
    problems: list[str] = []
    try:
        scenarios = _scenarios(args)
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"invalid: {exc}")
        return 1
    for scenario in scenarios.values():
        problems += scenario.validate()
    for strategy in STRATEGIES.values():
        problems += strategy.validate()
    # The shipped JSON must agree with the built-in scenarios, so the
    # sample file can never quietly drift from the code.
    if not args.data and DEFAULT_DATA.exists():
        try:
            from_file = load_scenarios(DEFAULT_DATA)
            if set(from_file) != set(SCENARIOS):
                problems.append("data/scenarios.json names differ from the built-in scenarios")
            else:
                for name, scenario in SCENARIOS.items():
                    if from_file[name] != scenario:
                        problems.append(f"data/scenarios.json differs for {name}")
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            problems.append(f"data/scenarios.json: {exc}")
    if problems:
        for problem in problems:
            print(f"invalid: {problem}")
        return 1
    print(f"ok: {len(scenarios)} scenarios and {len(STRATEGIES)} strategies are valid")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="market_making_simulator",
        description="Simulate bid and ask quoting with inventory limits. "
                    "Sample settings only, never connected to a live account.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="one simulated session")
    run.add_argument("--scenario", default="calm")
    run.add_argument("--strategy", default="avellaneda")
    run.add_argument("--seed", type=int, default=7)
    run.add_argument("--data", help="scenario JSON file instead of the built-ins")
    run.add_argument("--format", choices=("text", "markdown", "json"), default="text")
    run.set_defaults(func=cmd_run)

    compare = sub.add_parser("compare", help="strategies across scenarios, many seeds")
    compare.add_argument("--scenario", action="append",
                         help="repeat to pick several; default is all")
    compare.add_argument("--strategy", action="append",
                         help="repeat to pick several; default is all")
    compare.add_argument("--runs", type=int, default=20, help="seeds per cell")
    compare.add_argument("--seed", type=int, default=1, help="first seed")
    compare.add_argument("--data", help="scenario JSON file instead of the built-ins")
    compare.add_argument("--format", choices=("text", "markdown", "csv", "json"),
                         default="text")
    compare.add_argument("--min-pnl", type=float,
                         help="exit 1 if any mean PnL is below this")
    compare.set_defaults(func=cmd_compare)

    quote = sub.add_parser("quote", help="price one quote, no simulation")
    quote.add_argument("--scenario", default="calm")
    quote.add_argument("--strategy", default="avellaneda")
    quote.add_argument("--mid", type=float, default=100.0)
    quote.add_argument("--inventory", type=int, default=0)
    quote.add_argument("--steps-left", type=int, default=1000)
    quote.add_argument("--data", help="scenario JSON file instead of the built-ins")
    quote.set_defaults(func=cmd_quote)

    scenarios = sub.add_parser("scenarios", help="list scenarios and strategies")
    scenarios.add_argument("--data", help="scenario JSON file instead of the built-ins")
    scenarios.set_defaults(func=cmd_scenarios)

    validate = sub.add_parser("validate", help="check settings and the sample file")
    validate.add_argument("--data", help="scenario JSON file instead of the built-ins")
    validate.set_defaults(func=cmd_validate)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "runs", 1) < 1:
        parser.error("--runs must be at least 1")
    if getattr(args, "steps_left", 1) < 0:
        parser.error("--steps-left cannot be negative")
    try:
        return args.func(args)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
