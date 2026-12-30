"""Regression tests for the Redvine opponent-score ROI fix.

Live 2026-12-30: at 红藤尽头 round 18/24, "对方：120000" was OCR'd as 20000
because OK-SPA v0.15.8's OPP_BOX starts at x=1803 and clips the leading "1".
These tests are pure: no game, no OCR engine, no screenshots.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import sp_ok_worker  # noqa: E402


class CardgameScoreRoiTests(unittest.TestCase):
    def test_known_upstream_box_is_widened_to_include_leading_digit(self):
        self.assertEqual(
            sp_ok_worker._widen_cardgame_opponent_box((1803, 137, 1900, 177)),
            (1784, 137, 1900, 177),
        )

    def test_widened_box_starts_after_label_and_covers_six_digits(self):
        x1, y1, x2, y2 = sp_ok_worker._CARDGAME_OPP_BOX_WITH_LEADING_DIGIT
        self.assertEqual((y1, y2), (137, 177))
        self.assertGreater(x1, 1781)  # "对方：" label ends at x~1781
        self.assertLessEqual(x1, 1786)  # "120000" starts at x~1786
        self.assertEqual(x2, 1900)

    def test_policy_updates_runner_and_pilot_copies(self):
        runner = SimpleNamespace(OPP_BOX=(1803, 137, 1900, 177))
        pilot = SimpleNamespace(OPP_BOX=(1803, 137, 1900, 177))
        self.assertTrue(sp_ok_worker._enable_cardgame_score_roi(runner, pilot))
        self.assertEqual(runner.OPP_BOX, (1784, 137, 1900, 177))
        self.assertEqual(pilot.OPP_BOX, (1784, 137, 1900, 177))

    def test_unknown_layout_is_left_untouched(self):
        runner = SimpleNamespace(OPP_BOX=(1760, 137, 1900, 177))
        pilot = SimpleNamespace(OPP_BOX=(1760, 137, 1900, 177))
        self.assertFalse(sp_ok_worker._enable_cardgame_score_roi(runner, pilot))
        self.assertEqual(runner.OPP_BOX, (1760, 137, 1900, 177))
        self.assertEqual(pilot.OPP_BOX, (1760, 137, 1900, 177))

    def test_other_score_boxes_are_not_matched(self):
        self.assertEqual(
            sp_ok_worker._widen_cardgame_opponent_box((1576, 137, 1656, 177)),
            (1576, 137, 1656, 177),
        )


class CardgameResultPageTests(unittest.TestCase):
    @staticmethod
    def _btn(lines, name):
        for line in lines:
            if line == name:
                return line
        return None

    def test_skip_exit_alias_returns_actual_button_text(self):
        lines = ["竞秘成功", "跳过并退出", "重新挑战", "领取奖励"]
        self.assertEqual(
            sp_ok_worker._cardgame_btn_compat(lines, "跳过", self._btn),
            "跳过并退出",
        )

    def test_exact_skip_still_wins(self):
        lines = ["跳过", "跳过并退出"]
        self.assertEqual(
            sp_ok_worker._cardgame_btn_compat(lines, "跳过", self._btn),
            "跳过",
        )

    def test_other_button_names_are_not_aliased(self):
        lines = ["跳过并退出"]
        self.assertIsNone(
            sp_ok_worker._cardgame_btn_compat(lines, "退出", self._btn)
        )

    def test_success_marker_beats_skip_misclassification(self):
        self.assertTrue(sp_ok_worker._cardgame_result_is_success(
            "竞秘成功|领取奖励|跳过并退出"
        ))
        self.assertFalse(sp_ok_worker._cardgame_result_is_success(
            "竞秘失败|重新挑战"
        ))
        self.assertFalse(sp_ok_worker._cardgame_result_is_success(
            "竞秘成功|竞秘失败"
        ))


class CardgameCharacterDoneTests(unittest.TestCase):
    def test_live_eight_of_eight_page_is_done(self):
        pattern = sp_ok_worker._cardgame_done_pattern()
        self.assertRegex(
            "红蔷薇|0/3|红藤漫游15|秘密交易|挑战|已通关8/8", pattern,
        )

    def test_legacy_three_of_three_forms_still_match(self):
        pattern = sp_ok_worker._cardgame_done_pattern()
        for text in ("已通关 3/3", "已通 3／3", "已通关3/3"):
            self.assertRegex(text, pattern)

    def test_partial_or_unrelated_counts_do_not_match(self):
        pattern = sp_ok_worker._cardgame_done_pattern()
        for text in ("已通关 7/8", "已通关 2/3", "0/3", "已通行 8/8"):
            self.assertIsNone(pattern.search(text), text)


if __name__ == "__main__":
    unittest.main()
