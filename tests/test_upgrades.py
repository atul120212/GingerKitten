"""Run with python -m unittest discover -s tests."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from cat_pkg.pet_state import PetProfileManager
from cat_pkg.window_tracker import logical_rect, WindowLedge, WindowEdgeDetector


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "pet_profile.json"

    def read(self):
        return PetProfileManager(self.path)

    def test_old_profile(self):
        self.path.write_text('{"name":"Pip","xp":null,"level":4,"energy":"nan","hearts":[]}')
        data = self.read().snapshot()
        self.assertEqual((data["name"], data["level"], data["xp"], data["energy"]), ("Pip", 4, 0, 80))

    def test_progress_and_memory(self):
        p = self.read()
        p.set_personality("Playful")
        p.record_pet()
        p.record_yarn_play(False)
        p.add_productive_seconds(540)
        p.flush()
        q = self.read()
        self.assertEqual(q.snapshot()["mood"], "Delighted")
        self.assertEqual(q.snapshot()["personality"], "Playful")
        self.assertEqual(q.snapshot()["games"], 1)
        self.assertEqual(q.add_productive_seconds(60)[0], 1)
        self.assertEqual(self.read().snapshot()["productive_work_bank_sec"], 0)

    def test_recovery(self):
        p = self.read()
        p.set_name("Luna")
        p.record_pet()
        self.path.write_text("{")
        recovered = self.read()
        self.assertEqual(recovered.snapshot()["name"], "Luna")
        self.assertTrue(list(self.path.parent.glob("*.corrupt")))
        recovered.flush()
        self.assertEqual(self.read().snapshot()["name"], "Luna")

    def test_write_retry(self):
        p = self.read()
        p.set_name("Rory")
        p.add_productive_seconds(123)
        with self.assertLogs("GingerKitten"), patch("cat_pkg.pet_state.atomic_write_json", side_effect=OSError):
            p.flush()
        self.assertTrue(p.save_failed)
        self.assertEqual(self.read().snapshot()["name"], "Rory")
        p.flush()
        self.assertFalse(p.save_failed)
        self.assertEqual(self.read().snapshot()["productive_work_bank_sec"],123)

    def test_mixed_dpi(self):
        rect = SimpleNamespace(left=-2250, top=-150, right=-1500, bottom=300)
        self.assertEqual(logical_rect(rect, (-2400, -300), 1.5), (-2300,-200,-1800,100))
        tracker = WindowEdgeDetector()
        tracker.set_test_ledges([WindowLedge(1, 100, 200, 700, 600, "Editor")])
        tracker.update_screen_info(-2400,-300,-800,700,1.5,(-2400,-300))
        self.assertEqual(tracker.get_ledges(), [])
