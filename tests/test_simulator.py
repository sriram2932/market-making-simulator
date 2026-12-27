import unittest
from dataclasses import replace

from market_making_simulator.model import SCENARIOS, STRATEGIES
from market_making_simulator.simulator import run_simulation, sparkline, summarise


class AccountingTests(unittest.TestCase):
    def test_pnl_split_adds_up_exactly(self):
        for scenario in SCENARIOS.values():
            for strategy in STRATEGIES.values():
                result = run_simulation(scenario, strategy, seed=11)
                self.assertAlmostEqual(
                    result.spread_capture + result.inventory_mark,
                    result.pnl, places=6,
                    msg=f"{scenario.name}/{strategy.name}")

    def test_pnl_is_cash_plus_inventory_at_final_mid(self):
        result = run_simulation(SCENARIOS["jumpy"], STRATEGIES["naive"], seed=3)
        self.assertAlmostEqual(
            result.cash + result.inventory * result.final_mid, result.pnl, places=6)

    def test_capture_is_sum_of_fill_capture(self):
        result = run_simulation(SCENARIOS["calm"], STRATEGIES["avellaneda"], seed=7)
        self.assertAlmostEqual(
            sum(f.capture for f in result.fills), result.spread_capture, places=6)

    def test_inventory_is_buys_minus_sells(self):
        result = run_simulation(SCENARIOS["volatile"], STRATEGIES["skewed"], seed=5)
        bought = sum(f.quantity for f in result.fills if f.side == "buy")
        sold = sum(f.quantity for f in result.fills if f.side == "sell")
        self.assertEqual(result.inventory, bought - sold)
        self.assertEqual(result.volume, bought + sold)

    def test_same_seed_same_result(self):
        first = run_simulation(SCENARIOS["calm"], STRATEGIES["avellaneda"], seed=42)
        second = run_simulation(SCENARIOS["calm"], STRATEGIES["avellaneda"], seed=42)
        self.assertEqual(first.pnl, second.pnl)
        self.assertEqual(len(first.fills), len(second.fills))
        self.assertEqual(first.mid_path, second.mid_path)

    def test_different_seed_different_path(self):
        first = run_simulation(SCENARIOS["calm"], STRATEGIES["avellaneda"], seed=1)
        second = run_simulation(SCENARIOS["calm"], STRATEGIES["avellaneda"], seed=2)
        self.assertNotEqual(first.mid_path, second.mid_path)


class InventoryLimitTests(unittest.TestCase):
    def test_limit_never_breached(self):
        for scenario in SCENARIOS.values():
            for name in ("skewed", "avellaneda"):
                strategy = STRATEGIES[name]
                for seed in range(1, 11):
                    result = run_simulation(scenario, strategy, seed=seed)
                    self.assertLessEqual(result.max_inventory,
                                         strategy.inventory_limit)
                    self.assertTrue(all(
                        abs(q) <= strategy.inventory_limit
                        for q in result.inventory_path))

    def test_tight_limit_binds(self):
        strategy = replace(STRATEGIES["skewed"], inventory_limit=4)
        result = run_simulation(SCENARIOS["calm"], strategy, seed=7)
        self.assertLessEqual(result.max_inventory, 4)

    def test_naive_position_grows_far_bigger_than_controlled(self):
        seeds = list(range(1, 21))
        naive = summarise(SCENARIOS["calm"], STRATEGIES["naive"], seeds)
        skewed = summarise(SCENARIOS["calm"], STRATEGIES["skewed"], seeds)
        self.assertGreater(naive.mean_max_inventory,
                           3 * skewed.mean_max_inventory)
        self.assertGreater(naive.stdev_pnl, 3 * skewed.stdev_pnl)


class MarketBehaviourTests(unittest.TestCase):
    def test_no_flow_means_no_fills_and_no_pnl(self):
        quiet = replace(SCENARIOS["calm"], base_intensity=0.0)
        result = run_simulation(quiet, STRATEGIES["avellaneda"], seed=7)
        self.assertEqual(result.fills, [])
        self.assertEqual(result.pnl, 0.0)
        self.assertEqual(result.inventory, 0)

    def test_no_volatility_no_drift_mid_never_moves(self):
        flat = replace(SCENARIOS["calm"], volatility=0.0)
        result = run_simulation(flat, STRATEGIES["naive"], seed=7)
        self.assertEqual(result.final_mid, flat.start_price)
        self.assertEqual(result.inventory_mark, 0.0)
        # Every fill captures the full half spread, so PnL is all capture.
        self.assertAlmostEqual(result.pnl, result.spread_capture, places=6)
        self.assertAlmostEqual(result.capture_per_share, 0.06, places=6)

    def test_trending_mid_rises_on_average(self):
        finals = [run_simulation(SCENARIOS["trending"], STRATEGIES["naive"],
                                 seed=s).final_mid for s in range(1, 21)]
        self.assertGreater(sum(finals) / len(finals), 105.0)

    def test_informed_fills_only_in_jumpy_market(self):
        calm = run_simulation(SCENARIOS["calm"], STRATEGIES["naive"], seed=3)
        jumpy = run_simulation(SCENARIOS["jumpy"], STRATEGIES["naive"], seed=3)
        self.assertEqual(calm.informed_fills, 0)
        self.assertGreater(jumpy.informed_fills, 0)

    def test_adverse_selection_shows_in_markout(self):
        seeds = list(range(1, 21))
        calm = summarise(SCENARIOS["calm"], STRATEGIES["naive"], seeds)
        jumpy = summarise(SCENARIOS["jumpy"], STRATEGIES["naive"], seeds)
        self.assertGreater(jumpy.mean_markout_per_share, 0.01)
        self.assertLess(abs(calm.mean_markout_per_share), 0.01)
        self.assertLess(jumpy.mean_inventory_mark, calm.mean_inventory_mark)

    def test_drawdown_is_never_negative(self):
        for scenario in SCENARIOS.values():
            result = run_simulation(scenario, STRATEGIES["naive"], seed=9)
            self.assertGreaterEqual(result.max_drawdown, 0.0)

    def test_paths_have_one_point_per_step(self):
        result = run_simulation(SCENARIOS["calm"], STRATEGIES["skewed"], seed=7)
        self.assertEqual(len(result.pnl_path), result.steps)
        self.assertEqual(len(result.inventory_path), result.steps)
        self.assertEqual(len(result.mid_path), result.steps + 1)


class SummaryTests(unittest.TestCase):
    def test_summary_averages_match_runs(self):
        seeds = [1, 2, 3]
        summary = summarise(SCENARIOS["calm"], STRATEGIES["skewed"], seeds)
        pnls = [run_simulation(SCENARIOS["calm"], STRATEGIES["skewed"], s).pnl
                for s in seeds]
        self.assertEqual(summary.runs, 3)
        self.assertAlmostEqual(summary.mean_pnl, sum(pnls) / 3)
        self.assertEqual(summary.worst_pnl, min(pnls))
        self.assertEqual(summary.best_pnl, max(pnls))
        self.assertAlmostEqual(
            summary.mean_capture + summary.mean_inventory_mark,
            summary.mean_pnl, places=6)

    def test_profitable_share_between_zero_and_one(self):
        summary = summarise(SCENARIOS["jumpy"], STRATEGIES["naive"],
                            list(range(1, 11)))
        self.assertGreaterEqual(summary.profitable_share, 0.0)
        self.assertLessEqual(summary.profitable_share, 1.0)


class SparklineTests(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(sparkline([]), "")

    def test_flat_series(self):
        self.assertEqual(len(sparkline([1.0] * 10)), 10)

    def test_long_series_bucketed_to_width(self):
        self.assertEqual(len(sparkline(list(range(1000)), width=60)), 60)

    def test_rising_series_ends_higher(self):
        line = sparkline([float(i) for i in range(50)])
        self.assertGreater(line[-1], line[0])


if __name__ == "__main__":
    unittest.main()
