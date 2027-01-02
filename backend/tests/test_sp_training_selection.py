"""Regression tests for finding a supported dungeon in the 培养目标 list."""

from __future__ import annotations

import unittest
from pathlib import Path
import sys
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import sp_ok_worker  # noqa: E402


MAPPING = {
    "纯化实验": "潜质探索",
    "护卫的刚韧": "手法积累",
    "告别与焚毁": "重案回顾",
}


def _box(name, y=300):
    return SimpleNamespace(name=name, x=900, y=y)


class _ListViewport:
    """Tiny model of a scrollable list that starts at a remembered offset."""

    def __init__(self, *, offset, visible_at):
        self.offset = offset
        self.visible_at = visible_at
        self.scroll_calls = []
        self.reads = 0

    def read(self):
        self.reads += 1
        if self.visible_at(self.offset):
            return [_box("护卫的刚韧")]
        return []

    def scroll(self, x, y, count):
        self.scroll_calls.append((x, y, count))
        # Positive counts are wheel-up (toward earlier rows), negative down.
        if count > 0:
            self.offset = max(0, self.offset - count)
        elif count < 0:
            self.offset = min(60, self.offset - count)

    @staticmethod
    def sleep(seconds):
        pass


class CultivationTargetSearchTests(unittest.TestCase):
    def search(self, viewport):
        return sp_ok_worker._search_cultivation_choice(
            viewport.read,
            viewport.scroll,
            viewport.sleep,
            lambda boxes: sp_ok_worker._select_cultivation_dungeon(
                boxes, MAPPING
            ),
        )

    def test_visible_row_is_used_without_scrolling(self):
        viewport = _ListViewport(offset=0, visible_at=lambda _: True)
        choice = self.search(viewport)
        self.assertEqual(choice[0], "护卫的刚韧")
        self.assertEqual(choice[1], "手法积累")
        self.assertEqual(viewport.scroll_calls, [])

    def test_row_below_top_of_list_is_found_by_scrolling_down(self):
        viewport = _ListViewport(
            offset=0, visible_at=lambda offset: offset >= 20
        )
        choice = self.search(viewport)
        self.assertIsNotNone(choice)
        self.assertEqual(choice[0], "护卫的刚韧")
        self.assertTrue(any(count < 0 for _, _, count in viewport.scroll_calls))

    def test_row_above_bottom_of_list_is_found_by_scrolling_up(self):
        viewport = _ListViewport(
            offset=60, visible_at=lambda offset: offset <= 40
        )
        choice = self.search(viewport)
        self.assertIsNotNone(choice)
        self.assertEqual(choice[0], "护卫的刚韧")
        self.assertTrue(any(count > 0 for _, _, count in viewport.scroll_calls))

    def test_missing_row_reports_none_after_both_directions(self):
        viewport = _ListViewport(offset=0, visible_at=lambda _: False)
        self.assertIsNone(self.search(viewport))
        directions = {count > 0 for _, _, count in viewport.scroll_calls}
        self.assertEqual(directions, {True, False})

    def test_selection_keeps_the_topmost_supported_missing_source(self):
        boxes = [
            _box("纯化实验", y=500),
            _box("护卫的刚韧", y=300),
            _box("于采集区获取", y=100),
            _box("重案回顾", y=50),
        ]
        choice = sp_ok_worker._select_cultivation_dungeon(boxes, MAPPING)
        self.assertEqual(choice[0], "护卫的刚韧")


class CultivationMoneyFallbackTests(unittest.TestCase):
    MAPPING_WITH_MONEY = {**MAPPING, "资金筹集": "日常筹备"}

    def test_visible_ordinary_source_is_never_replaced(self):
        box = _box("护卫的刚韧")
        choice = ("护卫的刚韧", "手法积累", box)
        self.assertEqual(
            sp_ok_worker._cultivation_choice_or_money(
                choice, self.MAPPING_WITH_MONEY,
            ),
            ("护卫的刚韧", "手法积累", False),
        )

    def test_no_ordinary_source_falls_back_to_money_farming(self):
        self.assertEqual(
            sp_ok_worker._cultivation_choice_or_money(
                None, self.MAPPING_WITH_MONEY,
            ),
            ("资金筹集", "日常筹备", True),
        )

    def test_missing_money_option_returns_none_instead_of_silently_skipping(self):
        self.assertIsNone(
            sp_ok_worker._cultivation_choice_or_money(None, MAPPING),
        )
        self.assertIsNone(sp_ok_worker._money_farm_choice({}))

    def test_money_farm_choice_reads_category_from_mapping(self):
        self.assertEqual(
            sp_ok_worker._money_farm_choice(self.MAPPING_WITH_MONEY),
            ("资金筹集", "日常筹备"),
        )


if __name__ == "__main__":
    unittest.main()
