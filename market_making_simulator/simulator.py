"""The simulation loop.

Each step, in order:

1. The strategy quotes a bid and an ask around the current mid.
2. Uninformed flow may hit either side. The fill chance falls off
   exponentially with the distance from the mid.
3. In jumpy markets, an informed trader may hit the side that is about
   to be wrong, just before the price jumps. That is adverse selection.
4. The mid moves: drift plus a random shock, plus the jump if there was
   one.

Profit and loss is split into two parts that add up exactly:

- Spread capture: what each fill earned against the mid at fill time.
  Buying below the mid or selling above it earns this.
- Inventory mark: what holding the position earned or lost as the mid
  moved after the fills.

Final PnL is cash plus inventory valued at the final mid. The tests check
that capture plus inventory mark equals final PnL to the cent, so the
split is accounting, not a story.
"""
from __future__ import annotations

import math
import random
import statistics
from dataclasses import dataclass, field

from .model import Scenario, Strategy
from .quoting import fill_probability, make_quote

MARKOUT_STEPS = 10  # how far ahead a fill is marked to judge adverse selection


@dataclass
class Fill:
    step: int
    side: str  # "buy" means the market maker bought, "sell" means it sold
    price: float
    quantity: int
    mid_at_fill: float
    informed: bool = False

    @property
    def capture(self) -> float:
        if self.side == "buy":
            return (self.mid_at_fill - self.price) * self.quantity
        return (self.price - self.mid_at_fill) * self.quantity


@dataclass
class Result:
    scenario: str
    strategy: str
    seed: int
    steps: int
    final_mid: float
    cash: float
    inventory: int
    pnl: float
    spread_capture: float
    inventory_mark: float
    fills: list[Fill] = field(default_factory=list)
    max_inventory: int = 0  # largest absolute position seen
    max_drawdown: float = 0.0  # worst peak to trough fall in marked PnL
    pnl_path: list[float] = field(default_factory=list)
    inventory_path: list[int] = field(default_factory=list)
    mid_path: list[float] = field(default_factory=list)
    markout_per_share: float = 0.0  # average mid move against fills, 10 steps on

    @property
    def buys(self) -> int:
        return sum(1 for f in self.fills if f.side == "buy")

    @property
    def sells(self) -> int:
        return sum(1 for f in self.fills if f.side == "sell")

    @property
    def informed_fills(self) -> int:
        return sum(1 for f in self.fills if f.informed)

    @property
    def volume(self) -> int:
        return sum(f.quantity for f in self.fills)

    @property
    def capture_per_share(self) -> float:
        return self.spread_capture / self.volume if self.volume else 0.0


def run_simulation(scenario: Scenario, strategy: Strategy, seed: int = 7) -> Result:
    rng = random.Random(seed)
    mid = scenario.start_price
    cash = 0.0
    inventory = 0
    spread_capture = 0.0
    inventory_mark = 0.0
    fills: list[Fill] = []
    pnl_path: list[float] = []
    inventory_path: list[int] = []
    mid_path: list[float] = [mid]
    max_inventory = 0

    for step in range(scenario.steps):
        steps_left = scenario.steps - step
        quote = make_quote(mid, inventory, strategy, scenario, steps_left)

        # Informed flow first: it knows a jump is coming this step.
        jump = 0.0
        if rng.random() < scenario.jump_probability:
            jump = scenario.jump_size if rng.random() < 0.5 else -scenario.jump_size
            # Buy from our ask before an up jump, sell to our bid before a
            # down jump. If that side is pulled, there is no fill.
            if jump > 0 and quote.ask is not None:
                fill = Fill(step, "sell", quote.ask, strategy.lot_size, mid, informed=True)
                fills.append(fill)
                cash += fill.price * fill.quantity
                inventory -= fill.quantity
                spread_capture += fill.capture
            elif jump < 0 and quote.bid is not None:
                fill = Fill(step, "buy", quote.bid, strategy.lot_size, mid, informed=True)
                fills.append(fill)
                cash -= fill.price * fill.quantity
                inventory += fill.quantity
                spread_capture += fill.capture

        # Uninformed flow on both sides, rechecking the limit after the
        # informed fill so inventory can never pass it.
        if quote.bid is not None and inventory + strategy.lot_size <= strategy.inventory_limit:
            if rng.random() < fill_probability(mid - quote.bid, scenario):
                fill = Fill(step, "buy", quote.bid, strategy.lot_size, mid)
                fills.append(fill)
                cash -= fill.price * fill.quantity
                inventory += fill.quantity
                spread_capture += fill.capture
        if quote.ask is not None and inventory - strategy.lot_size >= -strategy.inventory_limit:
            if rng.random() < fill_probability(quote.ask - mid, scenario):
                fill = Fill(step, "sell", quote.ask, strategy.lot_size, mid)
                fills.append(fill)
                cash += fill.price * fill.quantity
                inventory -= fill.quantity
                spread_capture += fill.capture

        max_inventory = max(max_inventory, abs(inventory))

        # The mid moves after trading. Holding inventory through the move
        # is the inventory mark.
        move = scenario.drift + rng.gauss(0.0, scenario.volatility) + jump
        new_mid = max(0.01, mid + move)
        inventory_mark += inventory * (new_mid - mid)
        mid = new_mid
        mid_path.append(mid)
        inventory_path.append(inventory)
        pnl_path.append(cash + inventory * mid)

    pnl = cash + inventory * mid

    # Drawdown on the marked-to-mid PnL path.
    peak = 0.0
    max_drawdown = 0.0
    for value in pnl_path:
        peak = max(peak, value)
        max_drawdown = max(max_drawdown, peak - value)

    # Markout: for each fill, how far the mid moved against the market
    # maker over the next MARKOUT_STEPS steps, per share. Positive means
    # adverse selection: the price kept going the way the trader wanted.
    markouts = []
    for fill in fills:
        ahead = min(fill.step + 1 + MARKOUT_STEPS, len(mid_path) - 1)
        move = mid_path[ahead] - fill.mid_at_fill
        adverse = move if fill.side == "sell" else -move
        markouts.append(adverse * fill.quantity)
    volume = sum(f.quantity for f in fills)
    markout_per_share = sum(markouts) / volume if volume else 0.0

    return Result(
        scenario=scenario.name,
        strategy=strategy.name,
        seed=seed,
        steps=scenario.steps,
        final_mid=mid,
        cash=cash,
        inventory=inventory,
        pnl=pnl,
        spread_capture=spread_capture,
        inventory_mark=inventory_mark,
        fills=fills,
        max_inventory=max_inventory,
        max_drawdown=max_drawdown,
        pnl_path=pnl_path,
        inventory_path=inventory_path,
        mid_path=mid_path,
        markout_per_share=markout_per_share,
    )


@dataclass
class Summary:
    """One strategy in one scenario, averaged over many seeds."""

    scenario: str
    strategy: str
    runs: int
    mean_pnl: float
    stdev_pnl: float
    worst_pnl: float
    best_pnl: float
    mean_capture: float
    mean_inventory_mark: float
    mean_fills: float
    mean_max_inventory: float
    mean_drawdown: float
    mean_markout_per_share: float
    profitable_share: float  # fraction of runs that made money


def summarise(scenario: Scenario, strategy: Strategy, seeds: list[int]) -> Summary:
    results = [run_simulation(scenario, strategy, seed) for seed in seeds]
    pnls = [r.pnl for r in results]
    return Summary(
        scenario=scenario.name,
        strategy=strategy.name,
        runs=len(results),
        mean_pnl=statistics.fmean(pnls),
        stdev_pnl=statistics.pstdev(pnls) if len(pnls) > 1 else 0.0,
        worst_pnl=min(pnls),
        best_pnl=max(pnls),
        mean_capture=statistics.fmean(r.spread_capture for r in results),
        mean_inventory_mark=statistics.fmean(r.inventory_mark for r in results),
        mean_fills=statistics.fmean(len(r.fills) for r in results),
        mean_max_inventory=statistics.fmean(r.max_inventory for r in results),
        mean_drawdown=statistics.fmean(r.max_drawdown for r in results),
        mean_markout_per_share=statistics.fmean(r.markout_per_share for r in results),
        profitable_share=sum(1 for p in pnls if p > 0) / len(pnls),
    )


def sparkline(values: list[float], width: int = 60) -> str:
    """A tiny text chart. Buckets the series down to `width` points."""
    if not values:
        return ""
    blocks = " .:-=+*#%@"
    if len(values) > width:
        bucket = len(values) / width
        values = [
            statistics.fmean(values[int(i * bucket):max(int((i + 1) * bucket), int(i * bucket) + 1)])
            for i in range(width)
        ]
    low, high = min(values), max(values)
    if math.isclose(low, high):
        return blocks[len(blocks) // 2] * len(values)
    return "".join(
        blocks[min(len(blocks) - 1, int((v - low) / (high - low) * len(blocks)))]
        for v in values
    )
