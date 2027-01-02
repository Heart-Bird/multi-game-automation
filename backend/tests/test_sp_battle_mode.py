"""Offline tests for switching the Silver Palace combat operation mode."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


import sys


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
BACKEND = ROOT / "backend"
for path in (SCRIPTS, BACKEND):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import sp_ok_worker  # noqa: E402
from app.services.flow_runner_worker import (  # noqa: E402
    SpSessionRuntime,
    _auto_daily_training_enabled,
    simplified_battle_scope,
)


def _box(name, x, y, width=100, height=24):
    return SimpleNamespace(
        name=name, x=x, y=y, width=width, height=height,
    )


class BattleModeOcrTests(unittest.TestCase):
    def test_mode_aliases_are_normalized(self) -> None:
        for value in ("简化模式", "简化", "simple", " SIMPLIFIED "):
            self.assertEqual(
                sp_ok_worker._battle_mode_label(value), "简化模式",
            )
        self.assertEqual(
            sp_ok_worker._battle_mode_label(" classic "), "经典模式",
        )
        self.assertIsNone(sp_ok_worker._battle_mode_label("自动"))

    def test_page_classification_does_not_treat_training_list_as_menu(self) -> None:
        classify = sp_ok_worker._battle_mode_page_kind
        self.assertEqual(
            classify(("设置", "战斗", "操作模式", "辅助化解")),
            "combat_settings",
        )
        self.assertEqual(classify(("设置", "图像", "当前设备负载")), "settings")
        self.assertEqual(classify(("城中大事", "待办事项")), "menu")
        self.assertEqual(classify(("H", "Alt", "功能轮盘")), "world")
        self.assertEqual(
            classify(("待办事项", "历练", "培养目标")), "training_panel",
        )
        self.assertEqual(classify(("加载中",)), "unknown")

    def test_row_value_ignores_mode_words_in_the_description_panel(self) -> None:
        pairs = [
            ("操作模式", _box("操作模式", 60, 531, 130)),
            ("简化模式", _box("简化模式", 1555, 532, 110)),
            ("经典模式", _box("经典模式", 1590, 165, 110)),
            ("操作模式", _box("操作模式", 60, 760, 130)),
        ]
        row_y = sp_ok_worker._battle_mode_row_y(pairs)
        self.assertAlmostEqual(row_y, 543.0)
        self.assertEqual(
            sp_ok_worker._battle_mode_row_value(pairs, row_y),
            "简化模式",
        )
        self.assertEqual(sp_ok_worker._battle_mode_row_y([]), None)

    def test_dropdown_options_are_only_read_below_the_row(self) -> None:
        pairs = [
            ("操作模式", _box("操作模式", 60, 531, 130)),
            ("简化模式", _box("简化模式", 1555, 532, 110)),
            ("经典模式", _box("经典模式", 1585, 620, 110)),
            ("简化模式", _box("简化模式", 1585, 695, 110)),
        ]
        row_y = sp_ok_worker._battle_mode_row_y(pairs)
        options = sp_ok_worker._battle_mode_options_below(pairs, row_y)
        self.assertEqual(set(options), {"经典模式", "简化模式"})

    def test_scope_only_wraps_simplified_combat_tasks(self) -> None:
        self.assertEqual(simplified_battle_scope("sp.target_training"), "around")
        self.assertEqual(simplified_battle_scope("AutoTrainingTask"), "around")
        self.assertEqual(simplified_battle_scope("sp.hotel"), "after")
        self.assertEqual(simplified_battle_scope("sp.cardgame"), "")
        self.assertEqual(simplified_battle_scope("AutoDailyTask"), "")

    def test_mode_task_failure_skips_the_local_vision_diagnosis(self) -> None:
        self.assertEqual(
            sp_ok_worker._maybe_record_vision_failure(
                None, "SpBattleModeTask", Path("unused.json"), "no settings",
            ),
            "no settings",
        )

    def test_auto_daily_training_flag_merges_saved_config_and_overrides(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "AutoDailyTask.json"
            path.write_text(
                '{"Run Auto Training": true, "Read Only (No Claim)": false}',
                encoding="utf-8",
            )
            self.assertTrue(_auto_daily_training_enabled({}, config_path=path))
            self.assertFalse(_auto_daily_training_enabled(
                {"config_overrides": {"Read Only (No Claim)": True}},
                config_path=path,
            ))
            path.write_text(
                '{"Run Auto Training": false, "Read Only (No Claim)": false}',
                encoding="utf-8",
            )
            self.assertTrue(_auto_daily_training_enabled(
                {"config_overrides": {"Run Auto Training": True}},
                config_path=path,
            ))


class PlatformBattleModeWrapperTests(unittest.TestCase):
    def setUp(self) -> None:
        self.runtime = SpSessionRuntime(2, {})
        self.temp = tempfile.TemporaryDirectory()
        self.prefix = Path(self.temp.name) / "02-ok-spa-test"
        self.stop = Path(self.temp.name) / "run.stop"

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_training_gets_simple_before_and_classic_after(self) -> None:
        calls = []

        def battle_mode(mode, prefix, stop_flag):
            calls.append(("mode", mode))
            return "completed", mode + " ok"

        def worker(task, step, prefix, stop_flag, fresh=False):
            calls.append(("task", task))
            return "completed", "training ok"

        with (
            patch.object(self.runtime, "find_game", return_value=object()),
            patch.object(self.runtime, "_worker_running", return_value=False),
            patch.object(self.runtime, "_battle_mode", side_effect=battle_mode),
            patch.object(self.runtime, "_run_worker", side_effect=worker),
        ):
            status, detail = self.runtime.run_step(
                {"task": "sp.target_training", "config_overrides": {}},
                self.prefix,
                self.stop,
            )

        self.assertEqual(status, "completed")
        self.assertIn("已切回经典模式", detail)
        self.assertEqual(
            calls,
            [
                ("mode", "简化模式"),
                ("task", "sp.target_training"),
                ("mode", "经典模式"),
            ],
        )

    def test_training_does_not_start_when_simple_mode_cannot_be_confirmed(self) -> None:
        with (
            patch.object(self.runtime, "find_game", return_value=object()),
            patch.object(self.runtime, "_worker_running", return_value=False),
            patch.object(
                self.runtime, "_battle_mode", return_value=("failed", "no menu"),
            ),
            patch.object(self.runtime, "_run_worker") as worker,
        ):
            status, detail = self.runtime.run_step(
                {"task": "sp.target_training", "config_overrides": {}},
                self.prefix,
                self.stop,
            )

        self.assertEqual(status, "failed")
        self.assertIn("切换简化模式失败", detail)
        worker.assert_not_called()

    def test_auto_daily_training_is_wrapped_only_when_configured(self) -> None:
        calls = []

        def battle_mode(mode, prefix, stop_flag):
            calls.append(("mode", mode))
            return "completed", mode + " ok"

        def worker(task, step, prefix, stop_flag, fresh=False):
            calls.append(("task", task))
            return "completed", "daily ok"

        with (
            patch.object(self.runtime, "find_game", return_value=object()),
            patch.object(self.runtime, "_worker_running", return_value=False),
            patch.object(self.runtime, "_battle_mode", side_effect=battle_mode),
            patch.object(self.runtime, "_run_worker", side_effect=worker),
            patch(
                "app.services.flow_runner_worker._auto_daily_training_enabled",
                return_value=True,
            ),
        ):
            status, detail = self.runtime.run_step(
                {"task": "AutoDailyTask", "config_overrides": {}},
                self.prefix,
                self.stop,
            )

        self.assertEqual(status, "completed")
        self.assertEqual(
            calls,
            [
                ("mode", "简化模式"),
                ("task", "AutoDailyTask"),
                ("mode", "经典模式"),
            ],
        )
        self.assertIn("已切回经典模式", detail)

    def test_hotel_restores_classic_even_when_the_engine_fails(self) -> None:
        with (
            patch.object(self.runtime, "find_game", return_value=object()),
            patch.object(
                self.runtime, "_battle_mode",
                return_value=("completed", "classic ok"),
            ) as mode,
            patch(
                "app.adapters.sp_hotel.run_hotel",
                return_value=("failed", "hotel broke"),
            ),
        ):
            status, detail = self.runtime.run_step(
                {"task": "sp.hotel", "config_overrides": {}},
                self.prefix,
                self.stop,
            )

        self.assertEqual(status, "failed")
        self.assertIn("hotel broke", detail)
        self.assertIn("已切回经典模式", detail)
        mode.assert_called_once()
        self.assertEqual(mode.call_args.args[0], "经典模式")

    def test_hotel_is_failed_if_classic_mode_cannot_be_confirmed(self) -> None:
        with (
            patch.object(self.runtime, "find_game", return_value=object()),
            patch.object(
                self.runtime, "_battle_mode", return_value=("failed", "no settings"),
            ),
            patch(
                "app.adapters.sp_hotel.run_hotel",
                return_value=("completed", "hotel done"),
            ),
        ):
            status, detail = self.runtime.run_step(
                {"task": "sp.hotel", "config_overrides": {}},
                self.prefix,
                self.stop,
            )

        self.assertEqual(status, "failed")
        self.assertIn("恢复经典模式失败", detail)

    def test_hidden_mode_step_uses_the_requested_mode_override(self) -> None:
        with patch.object(
            self.runtime, "_run_worker",
            return_value=("completed", "ok"),
        ) as worker:
            self.runtime._battle_mode("简化模式", self.prefix, self.stop)

        args = worker.call_args.args
        self.assertEqual(args[0], "sp.battle_mode")
        self.assertEqual(args[1]["config_overrides"], {"Battle Mode": "简化模式"})
        self.assertEqual(args[1]["timeout_sec"], 150)
        self.assertTrue(str(args[2]).endswith("-battle-simple"))


if __name__ == "__main__":
    unittest.main()
