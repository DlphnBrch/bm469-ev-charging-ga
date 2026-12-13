import json
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from config import ExperimentConfig
from src.data_loader import load_acn_sessions, prepare_sessions, read_acn_records
from src.simulation import evaluate_chromosome, get_valid_start_bounds


def record(sid, start, end, energy):
    return {
        "sessionID": sid,
        "connectionTime": f"2019-05-01T{start}Z",
        "disconnectTime": f"2019-05-01T{end}Z",
        "kWhDelivered": energy,
        "timezone": "America/Los_Angeles",
    }


class DataLoaderTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "sessions.json"

    def write(self, *rows):
        self.path.write_text(json.dumps({"_items": rows}), encoding="utf-8")

    def test_missing_file_does_not_create_sample(self):
        with self.assertRaises(FileNotFoundError):
            load_acn_sessions(self.path)
        self.assertFalse(self.path.exists())

    def test_clean_before_selecting_window(self):
        self.write(
            record("B", "02:00", "04:00", 3.5),
            record("bad_time", "03:00", "02:00", 1),
            record("missing", "01:00", "03:00", None),
            record("zero", "01:00", "03:00", 0),
            record("A", "01:00", "03:00", 0.05),
            record("A", "01:00", "03:00", 0.05),
        )
        clean, raw_count = read_acn_records(self.path)
        self.assertEqual(raw_count, 6)
        self.assertEqual(clean["sessionID"].tolist(), ["A", "B"])
        sessions, _, _ = prepare_sessions(clean, target_count=1, offset=1)
        self.assertEqual(sessions[0].session_id, "B")

    def test_reject_bad_input(self):
        self.write({"sessionID": "missing_fields"})
        with self.assertRaisesRegex(ValueError, "connectionTime"):
            load_acn_sessions(self.path)
        self.write(record("invalid", "02:00", "02:00", 1))
        with self.assertRaisesRegex(ValueError, "geçerli oturum kalmadı"):
            load_acn_sessions(self.path)
        self.write(record("A", "02:00", "04:00", 1))
        for params in ({"offset": 1}, {"target_count": 0}, {"slot_hours": 0}, {"charger_power_kw": 0}):
            with self.subTest(params=params), self.assertRaises(ValueError):
                load_acn_sessions(self.path, **params)

    def test_local_clock_and_configurable_slot_size(self):
        self.write(record("A", "01:18:34", "02:45:36", 3.5))
        sessions, _, origin = load_acn_sessions(self.path, slot_hours=0.25)
        self.assertEqual(origin.isoformat(), "2019-04-30T18:15:00-07:00")
        self.assertEqual(sessions[0].arrival_slot, 1)
        self.assertEqual(sessions[0].required_slots, 2)
        self.assertEqual(sessions[0].last_slot_fraction, 1.0)

    def test_partial_slot_fits_exactly_but_one_second_less_fails(self):
        self.write(
            record("exact", "01:00", "01:45:00", 5.25),
            record("short", "01:00", "01:44:59", 5.25),
        )
        yes, no, _ = load_acn_sessions(self.path)
        self.assertEqual([s.session_id for s in yes], ["exact"])
        self.assertEqual(get_valid_start_bounds(yes[0]), (0, 0))
        self.assertEqual([s.session_id for s in no], ["short"])
        self.assertFalse(no[0].is_physically_feasible)

    def test_time_rounding_can_prevent_a_physical_fit(self):
        self.write(record("delay", "01:35:21", "02:43:40", 7.725))
        yes, no, _ = load_acn_sessions(self.path)
        self.assertEqual(yes, [])
        self.assertTrue(no[0].is_physically_feasible)
        self.assertGreater(no[0].arrival_slot, no[0].latest_start_slot)

    def test_evaluation_stops_at_actual_departure(self):
        self.write(record("A", "01:00", "01:40", 3))
        sessions, _, _ = load_acn_sessions(self.path)
        self.assertEqual(get_valid_start_bounds(sessions[0]), (0, 0))
        on_time = evaluate_chromosome([0], sessions, ExperimentConfig())
        self.assertTrue(on_time.is_valid)
        self.assertEqual(on_time.fitness, on_time.total_cost)
        late = evaluate_chromosome([1], sessions, ExperimentConfig())
        self.assertFalse(late.is_valid)
        self.assertEqual(late.time_violations, 1)
        self.assertAlmostEqual(late.delivered_kwh, 7 / 6, places=3)


CALTECH = Path(__file__).resolve().parents[1] / "data" / "raw" / "acn_sessions.json"


@unittest.skipUnless(CALTECH.is_file(), "Caltech dosyası yerel olarak bulunamadı.")
class CaltechTests(unittest.TestCase):
    def test_default_window(self):
        yes, no, origin = load_acn_sessions(CALTECH)
        self.assertEqual((len(yes), len(no)), (24, 1))
        self.assertEqual(origin.isoformat(), "2019-04-30T18:00:00-07:00")
        self.assertAlmostEqual(sum(s.kwh_target for s in yes), 384.65)
        long_session = next(s for s in yes if s.kwh_target == 51.85)
        self.assertEqual(get_valid_start_bounds(long_session), (30, 30))

    def test_full_week_against_actual_timestamps(self):
        records, count = read_acn_records(CALTECH)
        self.assertEqual((count, len(records)), (214, 214))
        yes, no, origin = prepare_sessions(records, target_count=count)
        self.assertEqual((len(yes), len(no)), (207, 7))
        for s in yes + no:
            with self.subTest(sid=s.session_id):
                duration = timedelta(hours=s.kwh_target / 7)
                first = origin + timedelta(minutes=30 * s.arrival_slot)
                last = origin + timedelta(minutes=30 * s.latest_start_slot)
                self.assertGreaterEqual(first, s.connection_time)
                self.assertLess(first - timedelta(minutes=30), s.connection_time)
                self.assertLessEqual(last + duration, s.disconnect_time)
                self.assertGreater(last + timedelta(minutes=30) + duration, s.disconnect_time)
                self.assertEqual(first + duration <= s.disconnect_time, s in yes)
