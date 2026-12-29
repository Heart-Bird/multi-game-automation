"""Tests for the read-only local visual fallback helpers."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import sp_vision_fallback as vf  # noqa: E402


class VisionFallbackParsingTests(unittest.TestCase):
    def test_extract_json_prefers_final_object_with_schema_keys(self):
        text = (
            "先分析：示例 {\"note\": \"不是最终结果\"}。\n"
            "```json\n"
            "{\"screen\": \"result_page\", \"summary\": \"结算页\",\n"
            " \"visible_labels\": [\"退出历练\", \"再来一次\"]}\n"
            "```"
        )
        value = vf.extract_json_object(text)
        self.assertEqual(value["screen"], "result_page")
        self.assertEqual(value["summary"], "结算页")

    def test_extract_json_rejects_plain_text(self):
        with self.assertRaises(ValueError):
            vf.extract_json_object("没有 JSON")

    def test_normalize_redacts_sensitive_text_and_filters_labels(self):
        raw = {
            "screen": "result_page",
            "summary": "结算页 UID:123456789",
            "title": "获得",
            "visible_labels": ["退出历练", "UID 12", "再来一次"],
            "popup": {
                "present": True,
                "title": "已获得",
                "buttons": [{"text": "关闭", "center": [960, 540]}],
            },
            "target": {
                "text": "再来一次", "center": [1214, 988],
                "confidence": 0.87,
            },
            "risks": "涉及领奖，不要自动点击",
            "confidence": 0.8,
        }
        analysis = vf.normalize_analysis(raw, width=1920, height=1080)
        self.assertTrue(analysis["available"])
        self.assertEqual(analysis["screen"], "result_page")
        self.assertNotIn("123456789", analysis["summary"])
        self.assertEqual(analysis["visible_labels"], ["退出历练", "再来一次"])
        self.assertEqual(analysis["popup"]["buttons"][0]["center"], [960, 540])
        self.assertEqual(analysis["target"]["center"], [1214, 988])

    def test_out_of_bounds_coordinates_are_dropped(self):
        raw = {
            "screen": "battle",
            "summary": "战斗",
            "popup": {
                "present": True,
                "buttons": [{"text": "确认", "center": [5000, 20]}],
            },
            "target": {"text": "确认", "bbox": [10, 10, 3000, 50]},
        }
        analysis = vf.normalize_analysis(raw)
        self.assertIsNone(analysis["popup"]["buttons"][0]["center"])
        self.assertIsNone(analysis["target"]["bbox"])

    def test_unknown_screen_is_preserved_as_raw(self):
        analysis = vf.normalize_analysis(
            {"screen": "new_result_layout", "summary": "新页面"}
        )
        self.assertEqual(analysis["screen"], "other")
        self.assertEqual(analysis["screen_raw"], "new_result_layout")

    def test_detail_line_is_short_and_does_not_include_coordinates(self):
        analysis = vf.normalize_analysis({
            "screen": "result_page",
            "summary": "结算页 UID:123456789",
            "popup": {"present": True, "title": "已获得",
                      "buttons": [{"text": "关闭", "center": [960, 540]}]},
            "target": {"text": "再来一次", "center": [1214, 988]},
            "confidence": 0.8,
        })
        line = vf.analysis_detail_line(analysis, "02-step.vision.json")
        self.assertIn("result_page", line)
        self.assertIn("02-step.vision.json", line)
        self.assertNotIn("123456789", line)
        self.assertNotIn("1214", line)
        self.assertLess(len(line), 600)

    def test_unavailable_analysis_adds_no_detail_line(self):
        self.assertEqual(
            vf.analysis_detail_line({"available": False, "error": "x"}, "a"),
            "",
        )

    def test_missing_image_returns_fast_unavailable(self):
        config = {
            "enabled": True, "python": str(ROOT / "missing-python.exe"),
            "model": str(ROOT / "missing-model"),
            "infer": str(ROOT / "missing-infer.py"),
            "timeout": 1, "max_new_tokens": 64, "threads": 2,
        }
        result = vf.run_vision_inference(
            ROOT / "missing-image.png", {}, ROOT / "missing-out.json", config
        )
        self.assertFalse(result["available"])
        self.assertEqual(result["error"], "image_missing")


if __name__ == "__main__":
    unittest.main()
