"""Synthetic saved-preset XML: invalid input is an explicit error and nothing ever passes."""

import json
import tempfile
import unittest
from pathlib import Path

from mediacheck_ref.preset import compare_to_intended, load_preset

PRESETS = Path(__file__).resolve().parent.parent / "fixtures" / "presets"
INTENDED = json.loads((PRESETS / "intended_start_state.json").read_text(encoding="utf-8"))["intended"]
NEVER = {"passed", "ready", "confirmed"}


class PresetFixtures(unittest.TestCase):
    def test_truncated_fixture_is_really_truncated(self):
        data = (PRESETS / "synthetic_start_state_truncated.xml").read_bytes()
        self.assertNotIn(b"</SyntheticSwitcherProfile>", data)
        self.assertTrue((PRESETS / "synthetic_start_state_valid.xml").read_bytes().startswith(data))

    def test_truncated_xml_is_explicit_error(self):
        preset = load_preset(PRESETS / "synthetic_start_state_truncated.xml")
        self.assertFalse(preset["ok"])
        self.assertEqual(preset["error"]["code"], "invalid_xml")
        self.assertIn("line", preset["error"]["message"])
        self.assertIsNone(preset["fields"])
        comparison = compare_to_intended(preset, INTENDED)
        self.assertEqual(comparison["status"], "error")
        self.assertNotIn(comparison["status"], NEVER)

    def test_valid_xml_matches_saved_file_only(self):
        comparison = compare_to_intended(load_preset(PRESETS / "synthetic_start_state_valid.xml"), INTENDED)
        self.assertEqual(comparison["status"], "matches_saved_file")
        self.assertNotIn(comparison["status"], NEVER)
        self.assertIn("not a readback of the live mixer", comparison["note"])

    def test_deviating_xml_lists_differences(self):
        comparison = compare_to_intended(load_preset(PRESETS / "synthetic_start_state_deviating.xml"), INTENDED)
        self.assertEqual(comparison["status"], "differs_from_intended")
        self.assertEqual({d["field"] for d in comparison["differences"]}, {"preview", "fade_to_black"})

    def test_other_invalid_inputs_are_errors(self):
        cases = {
            "empty": (b"", "invalid_xml"),
            "wrong_root": (b"<Other/>", "unexpected_root"),
            "missing_mixeffect": (b'<SyntheticSwitcherProfile video_mode="1080p50"/>', "missing_field"),
            "missing_attribute": (
                b'<SyntheticSwitcherProfile video_mode="1080p50"><MixEffect program="SRC_BLACK"/></SyntheticSwitcherProfile>',
                "missing_field",
            ),
            "entity_declaration": (b'<!DOCTYPE x [<!ENTITY a "b">]><SyntheticSwitcherProfile/>', "doctype_not_allowed"),
        }
        with tempfile.TemporaryDirectory() as tmp:
            for name, (data, code) in cases.items():
                with self.subTest(name=name):
                    path = Path(tmp) / f"{name}.xml"
                    path.write_bytes(data)
                    preset = load_preset(path)
                    self.assertFalse(preset["ok"])
                    self.assertEqual(preset["error"]["code"], code)
                    self.assertEqual(compare_to_intended(preset, INTENDED)["status"], "error")

    def test_source_provenance_recorded(self):
        preset = load_preset(PRESETS / "synthetic_start_state_truncated.xml")
        self.assertEqual(len(preset["source"]["sha256"]), 64)
        self.assertGreater(preset["source"]["bytes"], 0)


if __name__ == "__main__":
    unittest.main()
