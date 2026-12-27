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
    adapt_foreground_latency,
    adapt_route_latency,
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
        self.assertFalse(cfg["background"])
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
        self.assertIn("NAV_RECHECK_MAX=5.0", route)
        self.assertFalse(adapt_route_latency(route)[1])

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
