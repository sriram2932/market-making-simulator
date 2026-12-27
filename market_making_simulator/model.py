"""Settings for the simulator: scenarios, strategies and validation.

Everything here is made up for learning. No live prices, no real orders.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass
class Scenario:
    """One made up market to quote into."""

    name: str
    description: str
    start_price: float = 100.0
    steps: int = 1000
    volatility: float = 0.05  # standard deviation of the mid move per step, in SGD
    drift: float = 0.0  # average mid move per step, in SGD
    jump_probability: float = 0.0  # chance per step of an informed jump
    jump_size: float = 0.0  # size of that jump, in SGD
    base_intensity: float = 0.9  # fill intensity at the mid, per side per step
    decay: float = 30.0  # how fast fill intensity falls as quotes move away

    def validate(self) -> list[str]:
        problems = []
        if not self.name:
            problems.append("scenario name is empty")
        if self.start_price <= 0:
            problems.append(f"{self.name}: start_price must be positive")
        if self.steps < 10:
            problems.append(f"{self.name}: steps must be at least 10")
        if self.volatility < 0:
            problems.append(f"{self.name}: volatility cannot be negative")
        if not 0.0 <= self.jump_probability <= 1.0:
            problems.append(f"{self.name}: jump_probability must be between 0 and 1")
        if self.jump_size < 0:
            problems.append(f"{self.name}: jump_size cannot be negative")
        if self.base_intensity < 0:
            problems.append(f"{self.name}: base_intensity cannot be negative")
        if self.decay <= 0:
            problems.append(f"{self.name}: decay must be positive")
        return problems


@dataclass
class Strategy:
    """How the market maker sets its two quotes."""

    name: str
    description: str
    kind: str = "avellaneda"  # naive, skewed or avellaneda
    half_spread: float = 0.06  # used by naive and skewed, in SGD
    skew_per_unit: float = 0.01  # skewed only: reservation shift per unit held
    gamma: float = 0.01  # avellaneda only: risk aversion
    inventory_limit: int = 40  # stop quoting the side that adds to a full position
    lot_size: int = 2  # shares per fill

    def validate(self) -> list[str]:
        problems = []
        if self.kind not in ("naive", "skewed", "avellaneda"):
            problems.append(f"{self.name}: unknown kind {self.kind!r}")
        if self.half_spread <= 0:
            problems.append(f"{self.name}: half_spread must be positive")
        if self.skew_per_unit < 0:
            problems.append(f"{self.name}: skew_per_unit cannot be negative")
        if self.gamma <= 0:
            problems.append(f"{self.name}: gamma must be positive")
        if self.inventory_limit <= 0:
            problems.append(f"{self.name}: inventory_limit must be positive")
        if self.lot_size <= 0:
            problems.append(f"{self.name}: lot_size must be positive")
        return problems


SCENARIOS: dict[str, Scenario] = {
    "calm": Scenario(
        name="calm",
        description="Quiet market. Small random moves, no jumps, no trend.",
        volatility=0.04,
    ),
    "volatile": Scenario(
        name="volatile",
        description="Same quoting problem with moves more than twice as big.",
        volatility=0.10,
    ),
    "trending": Scenario(
        name="trending",
        description="Price drifts up all session. Selling into a rise hurts.",
        volatility=0.05,
        drift=0.01,
    ),
    "jumpy": Scenario(
        name="jumpy",
        description="Informed traders hit stale quotes just before jumps.",
        volatility=0.04,
        jump_probability=0.01,
        jump_size=0.60,
    ),
}

STRATEGIES: dict[str, Strategy] = {
    "naive": Strategy(
        name="naive",
        description="Fixed half spread around the mid. No inventory view at all.",
        kind="naive",
        half_spread=0.06,
        inventory_limit=10_000,  # effectively no limit, on purpose
    ),
    "skewed": Strategy(
        name="skewed",
        description="Fixed spread, but both quotes shift away from a growing position.",
        kind="skewed",
        half_spread=0.06,
        skew_per_unit=0.01,
        inventory_limit=40,
    ),
    "avellaneda": Strategy(
        name="avellaneda",
        description="Avellaneda and Stoikov reservation price and spread, plus a hard limit.",
        kind="avellaneda",
        gamma=0.005,
        inventory_limit=40,
    ),
}


def scenarios_as_dict() -> dict:
    return {name: asdict(s) for name, s in SCENARIOS.items()}


def load_scenarios(path: str | Path) -> dict[str, Scenario]:
    """Load scenarios from a JSON file shaped like data/scenarios.json."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not raw:
        raise ValueError("scenario file must be a non-empty JSON object")
    loaded: dict[str, Scenario] = {}
    for name, fields in raw.items():
        if not isinstance(fields, dict):
            raise ValueError(f"scenario {name!r} must be an object")
        fields = dict(fields)
        fields.setdefault("name", name)
        try:
            scenario = Scenario(**fields)
        except TypeError as exc:
            raise ValueError(f"scenario {name!r}: {exc}") from exc
        problems = scenario.validate()
        if problems:
            raise ValueError("; ".join(problems))
        loaded[name] = scenario
    return loaded
