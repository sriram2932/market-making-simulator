"""Market making simulator: quoting, inventory limits, adverse selection."""

from .model import SCENARIOS, STRATEGIES, Scenario, Strategy, load_scenarios
from .quoting import Quote, fill_probability, make_quote
from .simulator import Result, Summary, run_simulation, summarise

__all__ = [
    "SCENARIOS", "STRATEGIES", "Scenario", "Strategy", "load_scenarios",
    "Quote", "fill_probability", "make_quote",
    "Result", "Summary", "run_simulation", "summarise",
]
