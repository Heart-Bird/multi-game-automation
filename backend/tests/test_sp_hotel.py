"""Offline tests for the platform-side Silver Palace hotel node."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.adapters.sp_hotel import (  # noqa: E402
    HOTEL_DEFAULTS,
    adapt_foreground_frame_gates,
    adapt_foreground_latency,
    adapt_recovery_budgets,
    adapt_route_latency,
    adapt_turn_settle,
    adapt_uncover_limit,
    adapt_cross_window,
    adapt_lobby_door_ocr,
    effective_settings,
)


class HotelSettingsTests(unittest.TestCase):
    def test_defaults_cover_required_unattended_toggles(self) -> None:
        cfg = effective_settings({}, {})
        self.assertTrue(cfg["auto_combat"])
        self.assertTrue(cfg["hotel_start"])
        self.assertTrue(cfg["hotel_route"])
        self.assertTrue(cfg["hotel_return"])
        self.assertFalse(cfg["hotel_claim"])
        self.assertTrue(cfg["background"])
        self.assertEqual(cfg["hotel_level"], "辉煌岁月层级")

    def test_existing_values_and_step_overrides(self) -> None:
        cfg = effective_settings(
            {"hotel_difficulty": 4, "hotel_team": 2, "hotel_claim": False},
            {"hotel_team": 0, "auto_combat": True, "hotel_claim": True, "hotel_budget": 120},
        )
        self.assertEqual(cfg["hotel_difficulty"], 4)
        self.assertEqual(cfg["hotel_team"], 0)
        self.assertTrue(cfg["hotel_claim"])
        self.assertEqual(cfg["hotel_budget"], 120)

    def test_unattended_required_toggles_cannot_be_disabled(self) -> None:
        with self.assertRaisesRegex(ValueError, "无人值守"):
            effective_settings({}, {"hotel_route": False})
        with self.assertRaisesRegex(ValueError, "无人值守"):
            effective_settings({}, {"auto_combat": False})

    def test_budget_and_difficulty_validation(self) -> None:
        with self.assertRaisesRegex(ValueError, "60 的倍数"):
            effective_settings({}, {"hotel_budget": 30})
        with self.assertRaisesRegex(ValueError, "预算为 0"):
            effective_settings({}, {"hotel_claim": True, "hotel_budget": 0})
        with self.assertRaisesRegex(ValueError, "0–5"):
            effective_settings({}, {"hotel_difficulty": 6})
        with self.assertRaisesRegex(ValueError, "40–400"):
            effective_settings({}, {"hotel_click_ms": 500})

    def test_foreground_ocr_latency_adaptation_is_exact_and_idempotent(self) -> None:
        original = "x=1\nHOTEL_ACTION_TTL=.4\ny=2\n"
        patched, changed = adapt_foreground_latency(original)
        self.assertTrue(changed)
        self.assertIn("HOTEL_ACTION_TTL=5.0", patched)
        again, changed_again = adapt_foreground_latency(patched)
        self.assertEqual(again, patched)
        self.assertFalse(changed_again)
        with self.assertRaisesRegex(Exception, "版本不匹配"):
            adapt_foreground_latency("HOTEL_ACTION_TTL=.5\n")
        route, route_changed = adapt_route_latency("NAV_RECHECK_MAX=2.0\n")
        self.assertTrue(route_changed)
        self.assertIn("NAV_RECHECK_MAX=15.0", route)
        self.assertFalse(adapt_route_latency(route)[1])

    def test_remaining_foreground_frame_gates_are_adapted_idempotently(self) -> None:
        source = (
            "if not stable or (not nav and CLOCK()-stamp>(NAV_RECHECK_MAX if sprint_action else .85)):\n"
            "    pass\n"
            "if CLOCK()-stamp>=.85 or not refresh_card():\n"
            "    pass\n"
            "limit=(battle_limit if battle else NAV_RECHECK_MAX if sprint_action else\n"
            "                               .8 if recovering else HOTEL_ACTION_TTL)\n"
        )
        patched, changed = adapt_foreground_frame_gates(source)
        self.assertTrue(changed)
        self.assertIn("HOTEL_ACTION_TTL if hotel_on and not bg and not sprint_action", patched)
        self.assertIn("foreground card gate", patched)
        self.assertIn("foreground recovery gate", patched)
        self.assertEqual(patched, adapt_foreground_frame_gates(patched)[0])
        self.assertFalse(adapt_foreground_frame_gates(patched)[1])
        with self.assertRaisesRegex(Exception, "版本不匹配"):
            adapt_foreground_frame_gates("if not stable: pass\n")

    def test_recovery_time_budgets_cover_the_measured_host_ocr_latency(self) -> None:
        source = (
            "SEARCH_TIMEOUT=10.\nCROSSING_TIMEOUT=20.\n"
            "CROSSING_LIMIT=30.\nFINAL_STEP_GRACE=4.\nPROGRESS_WINDOW=5.\n"
        )
        patched, changed = adapt_recovery_budgets(source)
        self.assertTrue(changed)
        self.assertIn("SEARCH_TIMEOUT=120.", patched)
        self.assertIn("CROSSING_TIMEOUT=420.", patched)
        self.assertIn("CROSSING_LIMIT=600.", patched)
        self.assertEqual(patched, adapt_recovery_budgets(patched)[0])
        self.assertFalse(adapt_recovery_budgets(patched)[1])

    def test_turn_settle_wait_waits_for_camera_inertia(self) -> None:
        source = "elif move.startswith('turn_'):\n    self.until=now+(.06 if name=='search' else .10)\n"
        patched, changed = adapt_turn_settle(source)
        self.assertTrue(changed)
        self.assertIn("self.until=now+1.25", patched)
        self.assertFalse(adapt_turn_settle(patched)[1])

    def test_uncover_limit_is_raised_for_low_sensitivity_camera(self) -> None:
        patched, changed = adapt_uncover_limit("UNCOVER_LIMIT=3\n")
        self.assertTrue(changed)
        self.assertIn("UNCOVER_LIMIT=8", patched)
        self.assertFalse(adapt_uncover_limit(patched)[1])

    def test_cross_window_survives_the_turn_settle_wait(self) -> None:
        patched, changed = adapt_cross_window("if point[1]<168:self.cross_until=now+1.35\n")
        self.assertTrue(changed)
        self.assertIn("self.cross_until=now+10.0", patched)
        self.assertFalse(adapt_cross_window(patched)[1])

    def test_lobby_false_positive_can_use_the_door_ocr_fallback(self) -> None:
        source = (
            "    if v is None or stage not in ('','lobby','approach'):return stage\n"
            "    if not stage:\n"
            "        pass\n"
        )
        patched, changed = adapt_lobby_door_ocr(source)
        self.assertTrue(changed)
        self.assertIn("if not stage or stage=='lobby'", patched)
        self.assertFalse(adapt_lobby_door_ocr(patched)[1])

    def test_catalog_node_and_flow_are_registered(self) -> None:
        from app.services.catalog_service import _sp_extra_nodes
        from app.services.flow_service import flow_service

        nodes = {n["task_key"]: n for n in _sp_extra_nodes()}
        node = nodes["sp.hotel"]
        self.assertEqual(node["tool_id"], "ok-spa")
        self.assertEqual(node["title"], "希尔伯特旅馆（自动开战/选卡/过门）")
        self.assertEqual(node["default_config"], HOTEL_DEFAULTS)
        self.assertEqual(len(node["fields"]), len(HOTEL_DEFAULTS))
        flow = flow_service.get_flow("sp-hotel")
        self.assertEqual(flow["steps"][0]["task"], "sp.hotel")
        self.assertEqual(flow["steps"][0]["tool"], "ok-spa")
        self.assertEqual(flow["steps"][0]["title"], node["title"])
        self.assertEqual(flow["steps"][0]["config_overrides"]["hotel_level"], "辉煌岁月层级")
        self.assertFalse(flow["steps"][0]["config_overrides"]["hotel_claim"])
        self.assertEqual(flow["finally"][0]["task"], "sp.close")


if __name__ == "__main__":
    unittest.main()
