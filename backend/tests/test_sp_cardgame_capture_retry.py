"""Regression tests for bounded retry after a transient card-game capture miss.

Live 2027-01-01: OK-SPA WGC logged a GPU readback timeout and the card-game
frame wait returned None, so ``ForegroundSession.screen()`` raised
``未捕获到游戏画面，已停止``.  The next screenshot was a healthy battle screen.
These tests use a fake clock/screen only: no game, capture engine or OCR.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import sp_ok_worker  # noqa: E402


MISS = sp_ok_worker._CARDGAME_CAPTURE_MISS


class _Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += float(seconds)


class CardgameCaptureRetryTests(unittest.TestCase):
    def _run(self, outcomes, retry_seconds=18.0):
        clock = _Clock()
        logs = []
        calls = {"n": 0}
        queue = list(outcomes)

        def screen():
            calls["n"] += 1
            # Model one TaskExecutor.next_frame() wait and its 6 s timeout.
            clock.advance(6.0)
            outcome = queue.pop(0) if queue else None
            if outcome is None:
                raise RuntimeError(MISS)
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        def sleep(seconds):
            clock.advance(seconds)

        def log(text):
            logs.append(text)

        try:
            result = sp_ok_worker._retry_cardgame_screen(
                screen, log=log, sleep=sleep, clock=clock,
                retry_seconds=retry_seconds,
            )
            error = None
        except Exception as exc:
            result = None
            error = exc
        return result, error, calls["n"], logs, clock.now

    def test_recovers_after_one_transient_miss(self):
        result, error, calls, logs, elapsed = self._run([None, "frame"])
        self.assertIsNone(error)
        self.assertEqual(result, "frame")
        self.assertEqual(calls, 2)
        self.assertEqual(logs, ["画面捕获暂时失败，等待重试", "画面捕获已恢复"])
        self.assertAlmostEqual(elapsed, 12.25)

    def test_first_frame_success_has_no_retry_log(self):
        result, error, calls, logs, _elapsed = self._run(["frame"])
        self.assertIsNone(error)
        self.assertEqual(result, "frame")
        self.assertEqual(calls, 1)
        self.assertEqual(logs, [])

    def test_other_errors_are_not_retried(self):
        result, error, calls, logs, _elapsed = self._run(
            [ValueError("别的错误")]
        )
        self.assertIsNone(result)
        self.assertIsInstance(error, ValueError)
        self.assertEqual(calls, 1)
        self.assertEqual(logs, [])

    def test_retry_is_bounded(self):
        result, error, calls, logs, elapsed = self._run([])
        self.assertIsNone(result)
        self.assertIsInstance(error, RuntimeError)
        self.assertEqual(str(error), MISS)
        self.assertLessEqual(calls, 5)
        self.assertLessEqual(elapsed, 25.0)
        self.assertEqual(logs, ["画面捕获暂时失败，等待重试"])

    def test_recovers_after_multiple_misses(self):
        result, error, calls, logs, elapsed = self._run([None, None, "frame"])
        self.assertIsNone(error)
        self.assertEqual(result, "frame")
        self.assertEqual(calls, 3)
        self.assertEqual(logs, ["画面捕获暂时失败，等待重试", "画面捕获已恢复"])
        self.assertAlmostEqual(elapsed, 18.5)


if __name__ == "__main__":
    unittest.main()
