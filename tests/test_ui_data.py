import json
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from src import ui_data


class PanelTests(unittest.TestCase):
    def test_unsupported_group_rejected(self):
        for value in (1, -25, False, "25"):
            with self.assertRaises(ValueError):
                ui_data.saved_group(value)

    def test_missing_input_does_not_generate_data(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp, "missing.json")
            with patch.object(ui_data, "DATA", path), self.assertRaises(ValueError) as caught:
                ui_data.saved_group(0)
            self.assertNotIn(tmp, str(caught.exception))
            self.assertFalse(path.exists())

    def test_live_run_is_anonymous_and_keeps_saved_files(self):
        # Tam yarım saatlik 25 ziyaret. Her araç için tek başlangıç mümkün.
        base = datetime(2019, 5, 1, 12, tzinfo=timezone.utc)
        rows = [{
            "connectionTime": (base + timedelta(minutes=i * 30)).isoformat(),
            "disconnectTime": (base + timedelta(minutes=(i + 1) * 30)).isoformat(),
            "kWhDelivered": 3.5, "sessionID": f"private-{i}",
        } for i in range(25)]
        with TemporaryDirectory() as tmp:
            path = Path(tmp, "input.json")
            path.write_text(json.dumps(rows), encoding="utf-8")
            with patch.object(ui_data, "DATA", path), patch.object(ui_data, "OUTPUTS", Path(tmp)):
                with self.assertRaisesRegex(ValueError, "python run.py"):
                    ui_data.saved_group(0)
                group = ui_data.simulate(0, 42, 8, 3, 0.25, 0.85)
            self.assertEqual(list(Path(tmp).iterdir()), [path])
        self.assertNotIn("private-", json.dumps(group, allow_nan=False))
        self.assertEqual([s["id"] for s in group["sessions"]], list(range(1, 26)))
        self.assertEqual(len(group["history"]), 4)
        self.assertEqual(group["history"][-1]["cost"], group["plans"]["ga"]["cost"])
        self.assertEqual(len(group["runs"]), 1)
        for plan in group["plans"].values():
            self.assertEqual(plan["starts"], list(range(25)))
            self.assertEqual(plan["power"], [7.0] * 25)
            self.assertEqual(plan["delivered"], 87.5)
            self.assertTrue(plan["valid"])

    @unittest.skipUnless(ui_data.DATA.exists() and all(
        (ui_data.OUTPUTS / sub / file).exists()
        for sub in ("", "26-50") for file in ("session_plans.csv", "ga_runs.csv")
    ), "Yerel kayıtlı sonuçlar yok.")
    def test_saved_plans_match_source_groups(self):
        for offset, count, cost in [(0, 24, 82.96632), (25, 25, 29.10910)]:
            with self.subTest(offset=offset):
                group = ui_data.saved_group(offset)
                json.dumps(group, allow_nan=False)
                self.assertEqual(len(group["sessions"]), count)
                self.assertAlmostEqual(group["bound"], cost)
                self.assertEqual(len(group["runs"]), 10)
                best = next(row for row in group["runs"] if row["seed"] == group["seed"])
                self.assertAlmostEqual(best["cost"], group["plans"]["ga"]["cost"], places=5)
                for plan in group["plans"].values():
                    self.assertEqual(len(plan["power"]), len(group["tariffs"]))
                    self.assertEqual(plan["completed"], count - plan["starts"].count(None))
                if group["history"]:
                    self.assertEqual(offset, 0)
                    self.assertAlmostEqual(group["history"][-1]["cost"], best["cost"], places=5)
