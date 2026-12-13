import math
import unittest
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone

import pandas as pd

from config import ExperimentConfig
from experiments import DEFAULT_DATA, Trial, capacity_conflict, make_trials, run_trial, scenarios
from src.data_loader import ChargingSession
from src.experiment_report import statistics_for, summarize, validate_results


class ExperimentTests(unittest.TestCase):
    def test_one_factor_changes_in_each_scenario(self):
        cfg = ExperimentConfig()
        baseline = asdict(cfg)
        cases = scenarios(cfg)
        self.assertEqual(len(cases), 11)
        signatures = set()
        for name, case in cases.items():
            changes = [(k, v) for k, v in asdict(case).items() if v != baseline[k]]
            self.assertEqual(len(changes), 0 if name == "base" else 1)
            signatures.add(tuple(changes))
        self.assertEqual(len(signatures), len(cases))

    def test_invalid_plans_do_not_reduce_average_cost(self):
        rows = pd.DataFrame({
            "valid": [True, True, False], "cost": [10, 12, 1],
            "bound_hit": [True, False, False], "cpu_s": [1, 2, 3], "elapsed_s": [2, 3, 4],
        })
        stats = statistics_for(rows, 10)
        self.assertEqual(stats["mean_cost"], 11)
        self.assertAlmostEqual(stats["std_cost"], math.sqrt(2))
        self.assertEqual(stats["mean_gap_pct"], 10)
        self.assertEqual(stats["mean_cpu_s"], 2)
        self.assertAlmostEqual(stats["valid_pct"], 200 / 3)
        self.assertAlmostEqual(stats["bound_hit_pct"], 100 / 3)
        none_valid = statistics_for(rows.iloc[2:], 10)
        self.assertTrue(math.isnan(none_valid["mean_cost"]))
        self.assertEqual(none_valid["valid_runs"], 0)
        self.assertTrue(math.isnan(statistics_for(rows.iloc[:1], 10)["std_cost"]))

    def setUp(self):
        start = datetime(2019, 5, 1, tzinfo=timezone.utc)
        session = ChargingSession("A", start, start + timedelta(hours=2), 3.5, 0, 4, 1, 1.0, True)
        cfg = ExperimentConfig(population_size=6, generations=15, elitism_count=1, seeds=[42])
        self.trial = Trial("base", cfg, 42, [session], 5.5, 3.5 * 0.12)

    def test_capacity_check_considers_all_equally_cheap_starts(self):
        sessions = self.trial.sessions * 2
        single_port = replace(self.trial.cfg, grid_power_limit_kw=7)
        shared = replace(self.trial, cfg=single_port, sessions=sessions)
        # 05.30 tek ucuz dilim. İki araç aynı anda şarj olamaz.
        self.assertEqual(capacity_conflict(shared), (0, 1, 2, 1))
        # 04.00 başlangıcı her araca dört eşit maliyetli dilim verir.
        self.assertIsNone(capacity_conflict(replace(shared, origin_hour=4)))

    def test_checkpoints_equal_a_short_run(self):
        row, history = run_trial(self.trial)
        short = replace(self.trial.cfg, generations=10)
        early, _ = run_trial(replace(self.trial, cfg=short))
        self.assertEqual(len(history), 16)
        for key in ("valid", "cost", "bound_hit", "fitness", "evaluations"):
            self.assertEqual(history[10][key], early[key])
        for key in ("cpu_s", "elapsed_s"):
            self.assertEqual(history[-1][key], row[key])
            values = [item[key] for item in history]
            self.assertEqual(values, sorted(values))
        self.assertEqual(early["evaluations"], 66)
        summary, checkpoints = summarize(pd.DataFrame([row]), pd.DataFrame(history))
        self.assertEqual(checkpoints.generation.tolist(), [0, 10, 15])
        self.assertEqual(summary.iloc[0]["valid_runs"], 1)

    def test_incomplete_or_corrupt_results_rejected(self):
        row, trace = run_trial(self.trial)
        runs = pd.DataFrame([row])
        history = pd.DataFrame(trace)
        settings = {"base": asdict(self.trial.cfg), "cases": ["base"]}
        validate_results(runs, history, settings)
        with self.assertRaises(ValueError):
            validate_results(pd.concat([runs, runs]), history, settings)
        with self.assertRaises(ValueError):
            validate_results(runs, history.iloc[1:], settings)
        with self.assertRaises(ValueError):
            validate_results(runs.assign(cost=-1.0), history, settings)

    @unittest.skipUnless(DEFAULT_DATA.exists(), "Caltech verisi yerel olarak bulunamadı.")
    def test_real_groups_share_the_same_seeds(self):
        base = ExperimentConfig()
        trials = make_trials(DEFAULT_DATA, base)
        self.assertEqual(len(trials), 110)
        for name in scenarios(base):
            members = [trial for trial in trials if trial.case == name]
            self.assertEqual([trial.seed for trial in members], base.seeds)
            self.assertEqual(len(members[0].sessions), {"small": 20, "large": 29}.get(name, 24))
            if name == "large":
                self.assertEqual(capacity_conflict(members[0]), (30, 45, 79, 75))
