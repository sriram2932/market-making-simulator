import contextlib
import io
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from market_making_simulator.cli import main
from market_making_simulator.model import (
    SCENARIOS,
    STRATEGIES,
    load_scenarios,
    scenarios_as_dict,
)
from market_making_simulator.report import summaries_csv, summaries_text
from market_making_simulator.simulator import summarise

ROOT = Path(__file__).resolve().parent.parent


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class ModelTests(unittest.TestCase):
    def test_builtin_settings_are_valid(self):
        for scenario in SCENARIOS.values():
            self.assertEqual(scenario.validate(), [])
        for strategy in STRATEGIES.values():
            self.assertEqual(strategy.validate(), [])

    def test_validation_catches_bad_scenario(self):
        bad = replace(SCENARIOS["calm"], volatility=-1.0, jump_probability=2.0)
        problems = bad.validate()
        self.assertEqual(len(problems), 2)

    def test_validation_catches_bad_strategy(self):
        bad = replace(STRATEGIES["naive"], kind="magic", lot_size=0)
        self.assertEqual(len(bad.validate()), 2)

    def test_shipped_json_matches_builtins(self):
        loaded = load_scenarios(ROOT / "data" / "scenarios.json")
        self.assertEqual(loaded, SCENARIOS)

    def test_load_rejects_unknown_field(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            data = scenarios_as_dict()
            data["calm"]["surprise"] = 1
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                load_scenarios(path)

    def test_load_rejects_invalid_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            data = scenarios_as_dict()
            data["calm"]["steps"] = 2
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                load_scenarios(path)

    def test_load_rejects_empty_file_object(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text("{}")
            with self.assertRaises(ValueError):
                load_scenarios(path)


class CliTests(unittest.TestCase):
    def test_run_text(self):
        code, out, _ = run_cli(["run", "--scenario", "calm",
                                "--strategy", "skewed", "--seed", "7"])
        self.assertEqual(code, 0)
        self.assertIn("Spread capture", out)
        self.assertIn("Final PnL", out)
        self.assertIn("Simulated only", out)

    def test_run_json(self):
        code, out, _ = run_cli(["run", "--format", "json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertAlmostEqual(data["spread_capture"] + data["inventory_mark"],
                               data["pnl"], places=6)
        self.assertNotIn("fills_path", data)

    def test_run_markdown(self):
        code, out, _ = run_cli(["run", "--format", "markdown"])
        self.assertEqual(code, 0)
        self.assertIn("| Final PnL |", out)

    def test_compare_all_cells(self):
        code, out, _ = run_cli(["compare", "--runs", "2"])
        self.assertEqual(code, 0)
        for name in list(SCENARIOS) + list(STRATEGIES):
            self.assertIn(name, out)

    def test_compare_csv_and_json(self):
        code, out, _ = run_cli(["compare", "--runs", "2", "--format", "csv",
                                "--scenario", "calm"])
        self.assertEqual(code, 0)
        self.assertEqual(len(out.strip().splitlines()), 4)  # header + 3 strategies
        code, out, _ = run_cli(["compare", "--runs", "2", "--format", "json",
                                "--scenario", "calm", "--strategy", "naive"])
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)), 1)

    def test_compare_min_pnl_failure_exits_1(self):
        code, _, err = run_cli(["compare", "--runs", "2", "--min-pnl", "100000"])
        self.assertEqual(code, 1)
        self.assertIn("check failed", err)

    def test_quote_shows_pulled_side_at_limit(self):
        code, out, _ = run_cli(["quote", "--inventory", "40"])
        self.assertEqual(code, 0)
        self.assertIn("Bid: pulled", out)
        self.assertIn("Reservation price", out)

    def test_scenarios_lists_everything(self):
        code, out, _ = run_cli(["scenarios"])
        self.assertEqual(code, 0)
        self.assertIn("jumpy", out)
        self.assertIn("avellaneda", out)

    def test_validate_ok(self):
        code, out, _ = run_cli(["validate"])
        self.assertEqual(code, 0)
        self.assertIn("ok:", out)

    def test_unknown_scenario_exits_2(self):
        code, _, err = run_cli(["run", "--scenario", "moon"])
        self.assertEqual(code, 2)
        self.assertIn("unknown scenario", err)

    def test_unknown_strategy_exits_2(self):
        code, _, err = run_cli(["run", "--strategy", "magic"])
        self.assertEqual(code, 2)
        self.assertIn("unknown strategy", err)

    def test_missing_data_file_exits_2(self):
        code, _, _ = run_cli(["run", "--data", "nope.json"])
        self.assertEqual(code, 2)

    def test_custom_data_file(self):
        code, out, _ = run_cli(["run", "--data", str(ROOT / "data" / "scenarios.json")])
        self.assertEqual(code, 0)
        self.assertIn("Final PnL", out)


class ReportTests(unittest.TestCase):
    def test_csv_header_and_rows(self):
        summaries = [summarise(SCENARIOS["calm"], STRATEGIES["naive"], [1, 2])]
        lines = summaries_csv(summaries).splitlines()
        self.assertTrue(lines[0].startswith("scenario,strategy,runs,mean_pnl"))
        self.assertEqual(len(lines), 2)

    def test_text_report_has_disclaimer(self):
        summaries = [summarise(SCENARIOS["calm"], STRATEGIES["naive"], [1])]
        self.assertIn("not financial advice", summaries_text(summaries))


if __name__ == "__main__":
    unittest.main()
