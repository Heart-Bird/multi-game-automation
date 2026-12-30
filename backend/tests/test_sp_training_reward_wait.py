"""Regression tests for the 2026-12-30 training reward navigation fixes.

Live evidence: three no-claim/no-input helpers for the post-battle search
(a bounded 10s confirmation window, the rightward scan guard ported from
OK-SPA main, and a bounded extra walk budget when the reward crest is still
shown).  These tests are pure: no game, OCR engine or screenshots.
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


REASON = "未确认目标指引或交互提示，停止移动"


class TrainingRewardWaitTimeoutTests(unittest.TestCase):
    def test_reward_approach_confirm_window_is_extended(self):
        self.assertEqual(
            sp_ok_worker._training_reward_wait_timeout(3, REASON, True),
            sp_ok_worker._TRAINING_REWARD_CONFIRM_TIMEOUT,
        )
        self.assertEqual(sp_ok_worker._TRAINING_REWARD_CONFIRM_TIMEOUT, 10.0)

    def test_non_reward_approach_is_unchanged(self):
        self.assertEqual(
            sp_ok_worker._training_reward_wait_timeout(3, REASON, False), 3,
        )

    def test_other_reward_waits_are_unchanged(self):
        self.assertEqual(
            sp_ok_worker._training_reward_wait_timeout(
                14, "未确认战后奖励指引，未移动或领奖", True,
            ),
            14,
        )
        self.assertEqual(
            sp_ok_worker._training_reward_wait_timeout(
                10, "未确认历练奖励倍率页面", True,
            ),
            10,
        )

    def test_extension_only_applies_to_the_exact_three_second_window(self):
        self.assertEqual(
            sp_ok_worker._training_reward_wait_timeout(4, REASON, True), 4,
        )
        self.assertEqual(
            sp_ok_worker._training_reward_wait_timeout(
                3, "未确认历练下一步，停止操作", True,
            ),
            3,
        )


class TrainingRewardRightSweepTests(unittest.TestCase):
    def test_left_crest_during_right_scan_keeps_scanning(self):
        self.assertEqual(
            sp_ok_worker._training_reward_turn_side("reward_left"), "left",
        )
        self.assertEqual(
            sp_ok_worker._training_reward_turn_side("reward_left_small"), "left",
        )
        self.assertTrue(sp_ok_worker._training_keep_rightward_scan(
            "scan", "reward_left",
        ))
        self.assertTrue(sp_ok_worker._training_keep_rightward_scan(
            "scan", "reward_left_small",
        ))

    def test_left_turn_after_normal_turn_is_not_blocked(self):
        self.assertFalse(sp_ok_worker._training_keep_rightward_scan(
            "turn", "reward_left",
        ))
        self.assertFalse(sp_ok_worker._training_keep_rightward_scan(
            "reverse", "reward_left",
        ))

    def test_right_crest_and_other_pages_are_not_treated_as_left_scan(self):
        for page in ("reward_right", "reward_right_small", "reward_walk",
                     "reward_scan", "battle"):
            self.assertFalse(sp_ok_worker._training_keep_rightward_scan(
                "scan", page,
            ), page)
        self.assertIsNone(
            sp_ok_worker._training_reward_turn_side("battle"),
        )


class TrainingRewardWalkBudgetTests(unittest.TestCase):
    class _Flow:
        def __init__(self, pages=()):
            self.pages = list(pages)
            self.logs = []
            self.samples = 0

        def _report_navigation(self, text):
            self.logs.append(text)

        def sample(self, reward=False):
            self.samples += 1
            page = self.pages.pop(0) if self.pages else "reward_walk"
            return SimpleNamespace(page=page)

    def test_two_exhausted_budgets_continue_while_marker_is_still_visible(self):
        flow = self._Flow(["reward_walk", "reward_walk"])
        calls = {"n": 0}

        def approach(_flow, _view, _walk, _prompt, *, reward=False):
            calls["n"] += 1
            if calls["n"] < 3:
                raise RuntimeError(sp_ok_worker._TRAINING_APPROACH_EXHAUSTED)
            return SimpleNamespace(page="reward_prompt")

        result = sp_ok_worker._training_approach_reward_with_extra_walk(
            flow, approach, SimpleNamespace(page="reward_walk"),
            "reward_walk", "reward_prompt",
        )
        self.assertEqual(result.page, "reward_prompt")
        self.assertEqual(calls["n"], 3)
        self.assertEqual(flow.samples, 2)
        self.assertEqual(len(flow.logs), 2)

    def test_extra_budget_is_bounded(self):
        flow = self._Flow()

        def approach(*_args, **_kwargs):
            raise RuntimeError(sp_ok_worker._TRAINING_APPROACH_EXHAUSTED)

        with self.assertRaisesRegex(RuntimeError, "接近目标未完成"):
            sp_ok_worker._training_approach_reward_with_extra_walk(
                flow, approach, SimpleNamespace(page="reward_walk"),
                "reward_walk", "reward_prompt",
            )
        self.assertEqual(flow.samples, 2)

    def test_other_error_is_not_retried(self):
        flow = self._Flow()
        calls = {"n": 0}

        def approach(*_args, **_kwargs):
            calls["n"] += 1
            raise RuntimeError("别的错误")

        with self.assertRaisesRegex(RuntimeError, "别的错误"):
            sp_ok_worker._training_approach_reward_with_extra_walk(
                flow, approach, SimpleNamespace(page="reward_walk"),
                "reward_walk", "reward_prompt",
            )
        self.assertEqual(calls["n"], 1)
        self.assertEqual(flow.samples, 0)

    def test_non_walk_page_does_not_grant_another_budget(self):
        flow = self._Flow(["reward_scan"])
        calls = {"n": 0}

        def approach(*_args, **_kwargs):
            calls["n"] += 1
            raise RuntimeError(sp_ok_worker._TRAINING_APPROACH_EXHAUSTED)

        with self.assertRaisesRegex(RuntimeError, "接近目标未完成"):
            sp_ok_worker._training_approach_reward_with_extra_walk(
                flow, approach, SimpleNamespace(page="reward_walk"),
                "reward_walk", "reward_prompt",
            )
        self.assertEqual(calls["n"], 1)
        self.assertEqual(flow.samples, 1)


if __name__ == "__main__":
    unittest.main()
