import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from config import ExperimentConfig
from src.baselines import run_edf, run_fcfs
from src.data_loader import ChargingSession, load_acn_sessions
from src.simulation import evaluate_chromosome, repair_chromosome


def session(index, energy=3.5, arrival=0, departure=3):
    """7 kW ve 30 dakikalık dilimlerle küçük, elle kontrol edilebilir oturumlar."""
    origin = datetime(2019, 5, 1, tzinfo=timezone.utc)
    n = 1
    while n * 3.5 < energy:
        n += 1
    return ChargingSession(
        session_id=f"S{index}",
        connection_time=origin + timedelta(minutes=30 * arrival),
        disconnect_time=origin + timedelta(minutes=30 * departure),
        kwh_target=energy,
        arrival_slot=arrival,
        departure_slot=departure,
        required_slots=n,
        last_slot_fraction=energy / 3.5 - (n - 1),
        is_physically_feasible=True,
    )


class SimulationTests(unittest.TestCase):
    def setUp(self):
        self.cfg = ExperimentConfig()
        self.six = [session(i) for i in range(4)] + [session(4, 1.75), session(5, 1.75)]

    def test_overload_hidden_by_half_hour_average(self):
        ev = evaluate_chromosome([0] * 6, self.six, self.cfg)
        self.assertEqual(ev.slot_energy_kwh[0], 17.5)
        self.assertEqual(ev.slot_power_profile[0], 42)
        self.assertEqual(ev.peak_power_kw, 42)
        self.assertEqual(ev.grid_violations, 1)
        self.assertEqual(ev.grid_excess_kw_slots, 7)
        self.assertEqual(ev.grid_penalty, 1050)
        self.assertAlmostEqual(ev.fitness, 1050 + 17.5 * 0.12)
        self.assertEqual(ev.energy_fulfillment_ratio, 1)
        self.assertFalse(ev.is_valid)

    def test_exact_limit_and_next_slot_do_not_overlap(self):
        ev = evaluate_chromosome([0, 0, 0, 0, 0, 1], self.six, self.cfg)
        self.assertEqual(ev.slot_power_profile, [35, 7, 0])
        self.assertEqual(ev.slot_energy_kwh, [15.75, 1.75, 0])
        self.assertTrue(ev.is_valid)
        self.assertEqual(ev.fitness, ev.total_cost)

    def test_tariff_changes_and_last_slot(self):
        # 16.30–17.00 normal tarife, 17.00–17.15 puant.
        ev = evaluate_chromosome([0], [session(0, 5.25)], self.cfg, origin_hour=16.5)
        self.assertEqual(ev.slot_energy_kwh, [3.5, 1.75, 0])
        self.assertEqual(ev.slot_power_profile, [7, 7, 0])
        self.assertAlmostEqual(ev.total_cost, 3.5 * 0.22 + 1.75 * 0.40)
        midnight = evaluate_chromosome([0], [session(0, 5.25)], self.cfg, origin_hour=23.5)
        self.assertAlmostEqual(midnight.total_cost, 3.5 * 0.22 + 1.75 * 0.12)

    def test_time_and_energy_penalties_are_separate(self):
        s = session(0, 7.0, arrival=1, departure=3)
        for start in (0, 2):
            with self.subTest(start=start):
                ev = evaluate_chromosome([start], [s], self.cfg)
                self.assertEqual(ev.time_violations, 1)
                self.assertEqual(ev.unmet_kwh, 3.5)
                self.assertEqual(ev.delivered_kwh, 3.5)
                self.assertEqual(ev.energy_penalty, 350)
                self.assertEqual(ev.time_penalty, 200)
                self.assertAlmostEqual(ev.fitness, 550 + 3.5 * 0.12)
                self.assertFalse(ev.is_valid)

    def test_no_energy_outside_window(self):
        ev = evaluate_chromosome([-1, 3], self.six[:2], self.cfg)
        self.assertEqual(ev.slot_energy_kwh, [0, 0, 0])
        self.assertEqual(ev.peak_power_kw, 0)
        self.assertEqual(ev.energy_fulfillment_ratio, 0)
        self.assertFalse(ev.is_valid)

    def test_zero_penalty_cannot_make_a_plan_valid(self):
        self.cfg.penalty_grid_excess = 0
        ev = evaluate_chromosome([0] * 6, self.six, self.cfg)
        self.assertEqual(ev.fitness, ev.total_cost)
        self.assertFalse(ev.is_valid)

    def test_repair_preserves_valid_genes_and_does_not_mutate_input(self):
        valid = [2, 1, 0, 2, 0, 2]
        self.assertEqual(repair_chromosome(valid, self.six, self.cfg), valid)
        original = [0] * 6
        fixed = repair_chromosome(original, self.six, self.cfg)
        self.assertEqual(original, [0] * 6)
        self.assertEqual(fixed.count(0), 5)
        self.assertTrue(evaluate_chromosome(fixed, self.six, self.cfg).is_valid)
        self.assertEqual(repair_chromosome([-1, 5], self.six[:2], self.cfg), [0, 2])

    def test_unavoidable_overlap_remains_invalid(self):
        fixed = [session(i, energy=7, departure=2) for i in range(6)]
        plan = repair_chromosome([0] * 6, fixed, self.cfg)
        ev = evaluate_chromosome(plan, fixed, self.cfg)
        self.assertFalse(ev.is_valid)
        self.assertEqual(ev.grid_violations, 2)
        self.assertEqual(ev.grid_excess_kw_slots, 14)

    def test_baselines_reserve_full_power_for_partial_slots(self):
        for method in (run_fcfs, run_edf):
            with self.subTest(method=method.__name__):
                result = method(self.six, self.cfg)
                self.assertEqual(result.chromosome, [0, 0, 0, 0, 0, 1])
                self.assertTrue(result.evaluation.is_valid)

    def test_broken_chromosomes_are_rejected(self):
        for method in (evaluate_chromosome, repair_chromosome):
            for plan in ([], [0, 1], [0.5], [True]):
                with self.subTest(method=method.__name__, plan=plan), self.assertRaises(ValueError):
                    method(plan, [session(0)], self.cfg)


CALTECH = Path(__file__).resolve().parents[1] / "data" / "raw" / "acn_sessions.json"


@unittest.skipUnless(CALTECH.is_file(), "Caltech dosyası yerel olarak bulunamadı.")
class CaltechSimulationTests(unittest.TestCase):
    def test_first_window_repair_against_exact_intervals(self):
        cfg = ExperimentConfig()
        sessions, _, origin = load_acn_sessions(CALTECH)
        initial = [s.arrival_slot for s in sessions]
        before = evaluate_chromosome(initial, sessions, cfg, origin.hour)
        self.assertEqual(before.peak_power_kw, 105)
        self.assertEqual(before.grid_violations, 6)
        self.assertFalse(before.is_valid)

        plan = repair_chromosome(initial, sessions, cfg)
        ev = evaluate_chromosome(plan, sessions, cfg, origin.hour)
        self.assertTrue(ev.is_valid)
        self.assertAlmostEqual(ev.delivered_kwh, 384.65)
        self.assertAlmostEqual(sum(ev.slot_energy_kwh), ev.delivered_kwh)

        # İkinci kontrol, zaman dilimi profilini kullanmadan gerçek başlangıç
        # ve bitiş anlarından eşzamanlı şarj sayısını yeniden hesaplar.
        intervals = []
        for i, s in enumerate(sessions):
            start = origin + timedelta(minutes=30 * plan[i])
            end = start + timedelta(hours=s.kwh_target / 7)
            self.assertGreaterEqual(start, s.connection_time)
            self.assertLessEqual(end, s.disconnect_time)
            intervals.append((start, end))
        peak = max(sum(a <= start < b for a, b in intervals) for start, _ in intervals)
        self.assertEqual(peak, 5)
        self.assertEqual(peak * 7, ev.peak_power_kw)
