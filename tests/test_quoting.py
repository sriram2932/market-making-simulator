import math
import unittest
from dataclasses import replace

from market_making_simulator.model import SCENARIOS, STRATEGIES
from market_making_simulator.quoting import (
    fill_probability,
    make_quote,
    quoted_spread,
    reservation_price,
)

CALM = SCENARIOS["calm"]
VOLATILE = SCENARIOS["volatile"]


class ReservationPriceTests(unittest.TestCase):
    def test_naive_quotes_around_mid(self):
        strategy = STRATEGIES["naive"]
        self.assertEqual(reservation_price(100.0, 30, strategy, CALM, 500), 100.0)
        self.assertEqual(reservation_price(100.0, -30, strategy, CALM, 500), 100.0)

    def test_skewed_shifts_against_inventory(self):
        strategy = STRATEGIES["skewed"]
        self.assertAlmostEqual(
            reservation_price(100.0, 10, strategy, CALM, 500), 99.90)
        self.assertAlmostEqual(
            reservation_price(100.0, -10, strategy, CALM, 500), 100.10)
        self.assertEqual(reservation_price(100.0, 0, strategy, CALM, 500), 100.0)

    def test_avellaneda_matches_formula(self):
        strategy = STRATEGIES["avellaneda"]
        expected = 100.0 - 20 * strategy.gamma * CALM.volatility ** 2 * 1000
        self.assertAlmostEqual(
            reservation_price(100.0, 20, strategy, CALM, 1000), expected)

    def test_avellaneda_shift_grows_with_volatility_and_time(self):
        strategy = STRATEGIES["avellaneda"]
        calm = 100.0 - reservation_price(100.0, 10, strategy, CALM, 1000)
        volatile = 100.0 - reservation_price(100.0, 10, strategy, VOLATILE, 1000)
        late = 100.0 - reservation_price(100.0, 10, strategy, CALM, 100)
        self.assertGreater(volatile, calm)
        self.assertGreater(calm, late)

    def test_avellaneda_shift_vanishes_at_the_end(self):
        strategy = STRATEGIES["avellaneda"]
        self.assertEqual(reservation_price(100.0, 25, strategy, CALM, 0), 100.0)


class SpreadTests(unittest.TestCase):
    def test_fixed_spread_strategies(self):
        for name in ("naive", "skewed"):
            strategy = STRATEGIES[name]
            self.assertAlmostEqual(
                quoted_spread(strategy, CALM, 1000), 2 * strategy.half_spread)

    def test_avellaneda_matches_formula(self):
        strategy = STRATEGIES["avellaneda"]
        gamma = strategy.gamma
        expected = (gamma * CALM.volatility ** 2 * 1000
                    + (2.0 / gamma) * math.log(1.0 + gamma / CALM.decay))
        self.assertAlmostEqual(quoted_spread(strategy, CALM, 1000), expected)

    def test_avellaneda_spread_widens_with_volatility(self):
        strategy = STRATEGIES["avellaneda"]
        self.assertGreater(quoted_spread(strategy, VOLATILE, 1000),
                           quoted_spread(strategy, CALM, 1000))

    def test_avellaneda_spread_narrows_as_time_runs_out(self):
        strategy = STRATEGIES["avellaneda"]
        self.assertGreater(quoted_spread(strategy, CALM, 1000),
                           quoted_spread(strategy, CALM, 10))


class QuoteTests(unittest.TestCase):
    def test_bid_below_ask_and_centred_on_reservation(self):
        quote = make_quote(100.0, 5, STRATEGIES["avellaneda"], CALM, 800)
        self.assertLess(quote.bid, quote.ask)
        self.assertAlmostEqual((quote.bid + quote.ask) / 2, quote.reservation)
        self.assertAlmostEqual(quote.ask - quote.bid, quote.spread)

    def test_long_inventory_pulls_bid_at_limit(self):
        strategy = STRATEGIES["skewed"]  # limit 40, lot 2
        quote = make_quote(100.0, 39, strategy, CALM, 500)
        self.assertIsNone(quote.bid)
        self.assertIsNotNone(quote.ask)

    def test_short_inventory_pulls_ask_at_limit(self):
        strategy = STRATEGIES["skewed"]
        quote = make_quote(100.0, -39, strategy, CALM, 500)
        self.assertIsNone(quote.ask)
        self.assertIsNotNone(quote.bid)

    def test_one_lot_of_room_still_quotes(self):
        strategy = STRATEGIES["skewed"]
        quote = make_quote(100.0, 38, strategy, CALM, 500)
        self.assertIsNotNone(quote.bid)

    def test_naive_has_no_practical_limit(self):
        quote = make_quote(100.0, 500, STRATEGIES["naive"], CALM, 500)
        self.assertIsNotNone(quote.bid)
        self.assertIsNotNone(quote.ask)

    def test_long_inventory_makes_ask_more_aggressive_than_bid(self):
        quote = make_quote(100.0, 20, STRATEGIES["avellaneda"], CALM, 1000)
        self.assertLess(abs(quote.ask - 100.0), abs(quote.bid - 100.0))


class FillProbabilityTests(unittest.TestCase):
    def test_at_mid_matches_intensity_formula(self):
        expected = 1.0 - math.exp(-CALM.base_intensity)
        self.assertAlmostEqual(fill_probability(0.0, CALM), expected)

    def test_falls_with_distance(self):
        chances = [fill_probability(d, CALM) for d in (0.0, 0.03, 0.06, 0.12, 0.30)]
        self.assertEqual(chances, sorted(chances, reverse=True))

    def test_always_a_probability(self):
        for distance in (-0.50, -0.05, 0.0, 0.05, 1.0):
            chance = fill_probability(distance, CALM)
            self.assertGreaterEqual(chance, 0.0)
            self.assertLess(chance, 1.0)

    def test_crossing_the_mid_raises_fill_chance(self):
        self.assertGreater(fill_probability(-0.05, CALM),
                           fill_probability(0.05, CALM))

    def test_no_flow_no_fills(self):
        quiet = replace(CALM, base_intensity=0.0)
        self.assertEqual(fill_probability(0.0, quiet), 0.0)


if __name__ == "__main__":
    unittest.main()
