"""Regression tests for the 1.0.0.36 2x training result receipt layout."""

from __future__ import annotations

import unittest
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import sp_ok_worker  # noqa: E402


class ShiftedTrainingDoubleBadgeTests(unittest.TestCase):
    OLD_ROI = (575, 410, 687, 492)

    def test_old_slot_first_then_new_badge_slot(self) -> None:
        calls = []

        def fake_hit(key, x1, y1, x2, y2, threshold=0.90):
            calls.append((key, (x1, y1, x2, y2), threshold))
            if key == "training_double" and (x1, y1, x2, y2) == sp_ok_worker._TRAINING_DOUBLE_BADGE_V2_ROI:
                return (616, 535)
            return None

        hit = sp_ok_worker._augment_training_hit(fake_hit)
        self.assertEqual(hit("training_double", *self.OLD_ROI, 0.84), (616, 535))
        self.assertEqual(
            calls,
            [
                ("training_double", self.OLD_ROI, 0.84),
                ("training_double", sp_ok_worker._TRAINING_DOUBLE_BADGE_V2_ROI, 0.84),
            ],
        )

    def test_old_layout_does_not_probe_new_slot(self) -> None:
        calls = []

        def old_hit(key, x1, y1, x2, y2, threshold=0.90):
            calls.append((key, (x1, y1, x2, y2)))
            return (620, 478)

        hit = sp_ok_worker._augment_training_hit(old_hit)
        self.assertEqual(hit("training_double", *self.OLD_ROI, 0.84), (620, 478))
        self.assertEqual(calls, [("training_double", self.OLD_ROI)])

    def test_other_templates_never_fall_back_to_double_badge_slot(self) -> None:
        calls = []

        def fake_hit(key, x1, y1, x2, y2, threshold=0.90):
            calls.append((key, (x1, y1, x2, y2)))
            return None

        hit = sp_ok_worker._augment_training_hit(fake_hit)
        self.assertIsNone(hit("training_got", 895, 253, 1033, 333, 0.90))
        self.assertEqual(calls, [("training_got", (895, 253, 1033, 333))])

    def test_ambiguous_world_reward_marker_means_not_visible(self) -> None:
        def ambiguous_hit(key, x1, y1, x2, y2, threshold=0.90):
            if key == "training_mark":
                raise RuntimeError("视觉目标存在多个匹配：training_mark")
            return None

        hit = sp_ok_worker._augment_training_hit(ambiguous_hit)
        self.assertIsNone(hit("training_mark", 360, 140, 1560, 435, 0.54))

    def test_other_ambiguity_errors_are_not_swallowed(self) -> None:
        def ambiguous_hit(key, x1, y1, x2, y2, threshold=0.90):
            raise RuntimeError(f"视觉目标存在多个匹配：{key}")

        hit = sp_ok_worker._augment_training_hit(ambiguous_hit)
        with self.assertRaises(RuntimeError):
            hit("training_double", *self.OLD_ROI, 0.84)
        with self.assertRaises(RuntimeError):
            hit("training_done", 838, 185, 1090, 296, 0.84)

    def test_gate_title_accepts_a_distance_readout(self) -> None:
        words = ("4m", "纯化实验", "潜质探索")
        self.assertTrue(sp_ok_worker._training_gate_title_matches(
            words, "纯化实验", "潜质探索"))
        self.assertTrue(sp_ok_worker._training_gate_title_matches(
            ("纯化实验", "潜质探索"), "纯化实验", "潜质探索"))
        self.assertTrue(sp_ok_worker._training_gate_title_matches(
            ("12.5M", "纯化实验", "潜质探索"), "纯化实验", "潜质探索"))

    def test_gate_title_rejects_wrong_or_extra_text(self) -> None:
        self.assertFalse(sp_ok_worker._training_gate_title_matches(
            ("4m", "纯化实验", "手法积累"), "纯化实验", "潜质探索"))
        self.assertFalse(sp_ok_worker._training_gate_title_matches(
            ("4m", "纯化实验", "潜质探索", "前往"), "纯化实验", "潜质探索"))
        self.assertFalse(sp_ok_worker._training_gate_title_matches(
            ("4m", "纯化实验"), "纯化实验", "潜质探索"))


if __name__ == "__main__":
    unittest.main()
