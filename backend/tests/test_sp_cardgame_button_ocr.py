"""Regression tests for supplementing a missing card-game button count.

Live 2027-01-01: after the discard succeeded, the disabled ``弃牌(0)`` label
was dropped by full-frame OCR, so the pilot waited forever for the count to
reach 0.  The worker now OCRs only the button strip when a battle frame lacks
one of the two count labels.  These tests use a fake session/task and a blank
frame: no game, OCR engine or screenshots.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import sp_ok_worker  # noqa: E402


class _Box:
    def __init__(self, name, x=0, y=0, width=80, height=30):
        self.name = name
        self.x = x
        self.y = y
        self.width = width
        self.height = height


class _Task:
    def __init__(self, boxes=()):
        self.boxes = list(boxes)
        self.crops = []

    def ocr(self, frame=None):
        self.crops.append(getattr(frame, "shape", None))
        return list(self.boxes)


class _Session:
    def __init__(self, task):
        self.task = task
        self.logs = []

    def log(self, text):
        self.logs.append(text)


class CardgameButtonOcrFallbackTests(unittest.TestCase):
    def setUp(self):
        self.frame = np.zeros((1080, 1920, 3), dtype=np.uint8)

    def test_missing_discard_zero_is_read_from_button_strip(self):
        task = _Task([_Box("弃牌(0)", 50, 20, 80, 30)])
        session = _Session(task)
        lines = [{"t": "回合9/12"}, {"t": "出牌(2)"}]
        result = sp_ok_worker._append_cardgame_button_ocr(
            session, self.frame, lines,
        )
        self.assertEqual(len(result), 3)
        added = result[-1]
        self.assertEqual(added["t"], "弃牌(0)")
        self.assertEqual((added["x"], added["y"]), (500, 650))
        self.assertEqual((added["cx"], added["cy"]), (540, 665))
        self.assertEqual(task.crops, [(130, 1050, 3)])
        self.assertEqual(
            session.logs,
            ["全屏 OCR 漏读按钮计数，按钮区补读：弃牌"],
        )
        self.assertEqual(lines, [{"t": "回合9/12"}, {"t": "出牌(2)"}])

    def test_both_counts_present_skips_fallback_ocr(self):
        task = _Task()
        session = _Session(task)
        lines = [
            {"t": "回合9/12"}, {"t": "出牌(2)"}, {"t": "弃牌(0)"},
        ]
        result = sp_ok_worker._append_cardgame_button_ocr(
            session, self.frame, lines,
        )
        self.assertIs(result, lines)
        self.assertEqual(task.crops, [])
        self.assertEqual(session.logs, [])

    def test_non_battle_frame_or_small_crop_is_not_ocred(self):
        task = _Task([_Box("弃牌(0)")])
        session = _Session(task)
        non_battle = [{"t": "竞秘成功"}, {"t": "领取奖励"}]
        self.assertIs(
            sp_ok_worker._append_cardgame_button_ocr(
                session, self.frame, non_battle,
            ),
            non_battle,
        )
        small = np.zeros((40, 100, 3), dtype=np.uint8)
        battle = [{"t": "回合9/12"}, {"t": "出牌(2)"}]
        self.assertIs(
            sp_ok_worker._append_cardgame_button_ocr(
                session, small, battle,
            ),
            battle,
        )
        self.assertEqual(task.crops, [])
        self.assertEqual(session.logs, [])

    def test_label_without_digits_is_still_missing_and_can_be_filled(self):
        task = _Task([_Box("弃牌")])
        session = _Session(task)
        lines = [{"t": "回合9/12"}, {"t": "出牌(2)"}, {"t": "弃牌"}]
        self.assertIs(
            sp_ok_worker._append_cardgame_button_ocr(
                session, self.frame, lines,
            ),
            lines,
        )
        self.assertEqual(len(task.crops), 1)
        self.assertEqual(session.logs, [])

    def test_fallback_only_adds_the_missing_label(self):
        task = _Task([_Box("弃牌(0)"), _Box("出牌(2)")])
        session = _Session(task)
        lines = [{"t": "回合9/12"}, {"t": "出牌(2)"}]
        result = sp_ok_worker._append_cardgame_button_ocr(
            session, self.frame, lines,
        )
        self.assertEqual([line["t"] for line in result],
                         ["回合9/12", "出牌(2)", "弃牌(0)"])
        self.assertEqual(session.logs,
                         ["全屏 OCR 漏读按钮计数，按钮区补读：弃牌"])


if __name__ == "__main__":
    unittest.main()
