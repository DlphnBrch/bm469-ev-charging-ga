import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import ExperimentConfig
from run import cost_saving_percent
from src.baselines import independent_cost_lower_bound, run_edf, run_fcfs
from src.data_loader import ChargingSession, load_acn_sessions
from src.simulation import evaluate_chromosome, repair_chromosome


def job(name, arrival, departure, slots=1):
    origin = datetime(2019, 5, 1, tzinfo=timezone.utc)
    return ChargingSession(
        session_id=name,
        connection_time=origin + timedelta(minutes=30 * arrival),
        disconnect_time=origin + timedelta(minutes=30 * departure),
        kwh_target=3.5 * slots,
        arrival_slot=arrival,
        departure_slot=departure,
        required_slots=slots,
        last_slot_fraction=1.0,
        is_physically_feasible=True,
    )


class BaselineTests(unittest.TestCase):
    def setUp(self):
        self.cfg = ExperimentConfig(grid_power_limit_kw=7)

    def test_priority_rules_and_original_indices(self):
        sessions = [job("urgent", 1, 2), job("early", 0, 4, 2)]
        fcfs = run_fcfs(sessions, self.cfg)
        edf = run_edf(sessions, self.cfg)
        self.assertEqual(fcfs.chromosome, [None, 0])
        self.assertEqual(edf.chromosome, [1, 2])
        self.assertFalse(fcfs.evaluation.is_valid)
        self.assertTrue(edf.evaluation.is_valid)
        self.assertIsNone(cost_saving_percent(fcfs.evaluation, edf.evaluation))
        self.assertIsNone(cost_saving_percent(edf.evaluation, fcfs.evaluation))

    def test_missing_session_counts_against_original_target(self):
        sessions = [job(str(i), 0, 1) for i in range(6)]
        for method in (run_fcfs, run_edf):
            with self.subTest(method=method.__name__):
                result = method(sessions, ExperimentConfig())
                self.assertEqual(result.chromosome, [0, 0, 0, 0, 0, None])
                ev = result.evaluation
                self.assertEqual(ev.completed_sessions, 5)
                self.assertEqual(ev.target_kwh, 21)
                self.assertEqual(ev.delivered_kwh, 17.5)
                self.assertEqual(ev.unmet_kwh, 3.5)
                self.assertEqual(ev.energy_penalty, 350)
                self.assertAlmostEqual(ev.energy_fulfillment_ratio, 5 / 6)
                self.assertEqual(ev.peak_power_kw, 35)
                self.assertEqual(ev.grid_violations, 0)
                self.assertEqual(ev.time_violations, 0)
                self.assertFalse(ev.is_valid)

    def test_no_partial_block_and_continue_after_failure(self):
        sessions = [job("a", 0, 1), job("b", 0, 2, 2), job("c", 0, 2)]
        for method in (run_fcfs, run_edf):
            with self.subTest(method=method.__name__):
                result = method(sessions, self.cfg)
                self.assertEqual(result.chromosome, [0, None, 1])
                self.assertEqual(result.evaluation.unmet_kwh, 7)
                self.assertEqual(result.evaluation.slot_power_profile, [7, 7])

    def test_ties_use_session_id_not_input_order(self):
        sessions = [job("z", 0, 2), job("a", 0, 2)]
        for method in (run_fcfs, run_edf):
            self.assertEqual(method(sessions, self.cfg).chromosome, [1, 0])

    def test_no_capacity_does_not_invent_delivery(self):
        sessions = [job("a", 0, 2)]
        for method in (run_fcfs, run_edf):
            result = method(sessions, ExperimentConfig(grid_power_limit_kw=6.9))
            self.assertEqual(result.chromosome, [None])
            self.assertEqual(result.evaluation.delivered_kwh, 0)
            self.assertEqual(result.evaluation.total_cost, 0)
            self.assertEqual(result.evaluation.unmet_kwh, 3.5)
            self.assertFalse(result.evaluation.is_valid)

    def test_ga_rejects_unscheduled_genes(self):
        for method in (evaluate_chromosome, repair_chromosome):
            with self.assertRaises(ValueError):
                method([None], [job("a", 0, 1)], self.cfg)

    def test_only_full_service_plans_can_be_compared(self):
        sessions = [job("a", 0, 2)]
        expensive = evaluate_chromosome([0], sessions, self.cfg, 21.5)
        cheap = evaluate_chromosome([1], sessions, self.cfg, 21.5)
        self.assertAlmostEqual(cost_saving_percent(expensive, cheap), 45)
        self.assertEqual(cost_saving_percent(cheap, cheap), 0)
        other = evaluate_chromosome([0], [job("b", 0, 2, 2)], self.cfg, 21.5)
        self.assertIsNone(cost_saving_percent(expensive, other))

    def test_relaxed_bound_is_not_always_achievable(self):
        # 05.30 dilimi ucuz. 7 kW sınırı iki aracın bu dilimi paylaşmasını engeller.
        sessions = [job("a", 0, 2), job("b", 0, 2)]
        bound = independent_cost_lower_bound(sessions, self.cfg, 5.5)
        self.assertAlmostEqual(bound, 7 * 0.12)
        actual = run_fcfs(sessions, self.cfg, 5.5).evaluation
        self.assertTrue(actual.is_valid)
        self.assertGreater(actual.total_cost, bound)


CALTECH = Path(__file__).resolve().parents[1] / "data" / "raw" / "acn_sessions.json"


@unittest.skipUnless(CALTECH.is_file(), "Caltech dosyası yerel olarak bulunamadı.")
class CaltechBaselineTests(unittest.TestCase):
    def test_first_group(self):
        sessions, _, origin = load_acn_sessions(CALTECH)
        bound = independent_cost_lower_bound(sessions, ExperimentConfig(), origin.hour)
        self.assertAlmostEqual(bound, 82.96632)
        for method, missed, unmet in ((run_fcfs, [18, 22], 85.429), (run_edf, [18], 51.85)):
            with self.subTest(method=method.__name__):
                result = method(sessions, ExperimentConfig(), origin.hour)
                self.assertEqual([i + 1 for i, t in enumerate(result.chromosome) if t is None], missed)
                ev = result.evaluation
                self.assertAlmostEqual(ev.target_kwh, 384.65)
                self.assertAlmostEqual(ev.unmet_kwh, unmet)
                self.assertEqual(ev.completed_sessions, len(sessions) - len(missed))
                self.assertEqual(ev.peak_power_kw, 35)
                self.assertFalse(ev.is_valid)

    def test_second_group(self):
        sessions, _, origin = load_acn_sessions(CALTECH, offset=25)
        bound = independent_cost_lower_bound(sessions, ExperimentConfig(), origin.hour)
        self.assertAlmostEqual(bound, 29.1091)
        for method in (run_fcfs, run_edf):
            ev = method(sessions, ExperimentConfig(), origin.hour).evaluation
            self.assertTrue(ev.is_valid)
            self.assertEqual(ev.completed_sessions, 25)
            self.assertAlmostEqual(ev.delivered_kwh, 123.949)
            self.assertAlmostEqual(ev.total_cost, bound)
