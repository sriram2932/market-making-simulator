"""Quote maths: reservation price, spread, and the inventory limit.

The avellaneda strategy follows Avellaneda and Stoikov (2008). The market
maker does not quote around the mid price. It quotes around a reservation
price, which is the mid shifted against whatever it already holds:

    reservation = mid - inventory * gamma * sigma^2 * time_left

Long inventory pulls both quotes down, so selling gets easier and buying
gets harder. Short inventory does the reverse. The quoted spread is:

    spread = gamma * sigma^2 * time_left + (2 / gamma) * ln(1 + gamma / k)

The first term charges for holding risk over the time left. The second
term is the price of getting filled at all, where k is how fast the fill
intensity decays as the quote moves away from the mid.

Time here is counted in steps, and sigma is the volatility per step, so
the numbers stay in the same units as the simulator.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from .model import Scenario, Strategy


@dataclass
class Quote:
    bid: float | None  # None means that side is pulled
    ask: float | None
    reservation: float
    spread: float


def reservation_price(mid: float, inventory: int, strategy: Strategy,
                      scenario: Scenario, steps_left: int) -> float:
    if strategy.kind == "naive":
        return mid
    if strategy.kind == "skewed":
        return mid - inventory * strategy.skew_per_unit
    # avellaneda
    return mid - inventory * strategy.gamma * scenario.volatility ** 2 * steps_left


def quoted_spread(strategy: Strategy, scenario: Scenario, steps_left: int) -> float:
    if strategy.kind in ("naive", "skewed"):
        return 2.0 * strategy.half_spread
    gamma = strategy.gamma
    risk_term = gamma * scenario.volatility ** 2 * steps_left
    fill_term = (2.0 / gamma) * math.log(1.0 + gamma / scenario.decay)
    return risk_term + fill_term


def make_quote(mid: float, inventory: int, strategy: Strategy,
               scenario: Scenario, steps_left: int) -> Quote:
    """Build both quotes, pulling a side that would breach the limit."""
    reservation = reservation_price(mid, inventory, strategy, scenario, steps_left)
    spread = quoted_spread(strategy, scenario, steps_left)
    bid = reservation - spread / 2.0
    ask = reservation + spread / 2.0
    # A fill must not push inventory past the limit. Pull that side early,
    # so the worst case after one fill is exactly the limit.
    if inventory + strategy.lot_size > strategy.inventory_limit:
        bid = None
    if inventory - strategy.lot_size < -strategy.inventory_limit:
        ask = None
    return Quote(bid=bid, ask=ask, reservation=reservation, spread=spread)


def fill_probability(distance: float, scenario: Scenario) -> float:
    """Chance of a fill this step at a quote `distance` from the mid.

    Intensity decays exponentially with distance, the standard assumption
    in this family of models. The probability is 1 - exp(-intensity), so it
    stays below 1 even for a quote through the mid.
    """
    intensity = scenario.base_intensity * math.exp(-scenario.decay * distance)
    # Capped so a quote far through the mid does not round up to exactly 1.
    return min(1.0 - math.exp(-intensity), 1.0 - 1e-12)
