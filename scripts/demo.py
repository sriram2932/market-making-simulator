"""Demo: compare the three strategies, then vary the risk aversion.

Run from the repo root:  python3 scripts/demo.py
"""
import sys
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from market_making_simulator.model import SCENARIOS, STRATEGIES
from market_making_simulator.report import summaries_text
from market_making_simulator.simulator import summarise


def main() -> None:
    seeds = list(range(1, 51))
    print("Three strategies, four made up markets, 50 seeds each.\n")
    summaries = [
        summarise(scenario, strategy, seeds)
        for scenario in SCENARIOS.values()
        for strategy in STRATEGIES.values()
    ]
    print(summaries_text(summaries))

    print("\nWhat the risk aversion gamma does to the avellaneda strategy.")
    print("Bigger gamma: quotes shift harder against inventory and the")
    print("spread widens when volatility is high. Safer, but fewer fills.\n")
    for gamma in (0.002, 0.005, 0.01, 0.02):
        strategy = replace(STRATEGIES["avellaneda"], gamma=gamma)
        cells = []
        for scenario in SCENARIOS.values():
            s = summarise(scenario, strategy, seeds)
            cells.append(f"{scenario.name} {s.mean_pnl:6.2f} (sd {s.stdev_pnl:4.2f})")
        print(f"gamma {gamma:<6} " + "  ".join(cells))
    print("\nThe shipped default is gamma 0.005, picked as a middle setting,")
    print("not because it won on these seeds. Tuning on the same seeds you")
    print("report would flatter the result.")


if __name__ == "__main__":
    main()
