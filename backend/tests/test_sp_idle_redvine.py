"""Offline recognition checks for OK-SPA v1.0.11. No game input or screenshots."""

from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import sp_ok_worker as worker


class RedvineDifficultyTests(unittest.TestCase):
    def test_numeric_label_overrides_room_name(self):
        fallback = Mock(return_value=6)
        for label in ("难度1", "难度：１", "难度 1|红藤尽头"):
            self.assertEqual(worker._cardgame_difficulty("丝绒耳室|" + label, fallback), 1)
        fallback.assert_not_called()

    def test_roman_label_normalized_before_native_parser(self):
        fallback = Mock(return_value=2)
        self.assertEqual(worker._cardgame_difficulty("烛照之台|难度Ⅱ", fallback), 2)
        fallback.assert_called_once_with("烛照之台|难度II")

    def test_no_partial_number_or_progress_match(self):
        for text in ("难度10", "已通关1/3", "难度0", "难度9"):
            self.assertIsNone(worker._cardgame_difficulty(text, lambda _: None))


class CoffeeIdleTests(unittest.TestCase):
    TITLE = (864, 372, 1054, 450)
    BUTTON = (1228, 958, 1346, 1012)

    def test_pending_heading_only_hidden_with_matching_claim_button(self):
        for two, dx in ((False, 0), (True, -93)):
            button = (1228 + dx, 958, 1346 + dx, 1012)
            words = Mock(side_effect={self.TITLE: ("获得道具",), button: ("领取", "奖励")}.get)
            def native(frame, read, **options):
                self.assertEqual(options, dict(two_buttons=two, expected_cost=20))
                self.assertEqual(read(self.TITLE), ())
                self.assertEqual(read(button), ("领取", "奖励"))
                return None  # native rejection must propagate
            self.assertIsNone(worker._idle_reward_reader(native)(
                object(), words, two_buttons=two, expected_cost=20))
            self.assertEqual(words.call_count, 2)

    def test_receipt_and_ambiguous_buttons_unchanged(self):
        def native(frame, read, **options):
            return read(self.TITLE)
        for label in ((), ("退出",), ("领取奖励", "取消")):
            words = {self.TITLE: ("获得道具",), self.BUTTON: label}
            self.assertEqual(worker._idle_reward_reader(native)(None, words.get), words[self.TITLE])

    def test_standard_layout_unchanged(self):
        def native(frame, read, **options):
            return read(self.TITLE)
        words = Mock(return_value=("营业完成",))
        self.assertEqual(worker._idle_reward_reader(native)(None, words), ("营业完成",))
        words.assert_called_once_with(self.TITLE)
