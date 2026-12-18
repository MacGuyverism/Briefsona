import json
from pathlib import Path
import unittest
from unittest.mock import patch

from radio_production import broadcast_order, station_sections


class SegmentOrderTest(unittest.TestCase):
    def test_disabled_opening_and_closing_do_not_promote_custom_segments(self):
        sections = station_sections({"segments": [
            {"name": "Opening", "enabled": False},
            {"name": "History", "id": "history"},
            {"name": "Closing", "enabled": False},
        ]})
        self.assertEqual(["history"], [section.segment_id for section in sections])
        self.assertNotIn(sections[0].template, ("Opening headlines", "Closing"))

    def test_phase4_template_prompts_fit_the_backend_field_limits(self):
        catalog = Path(__file__).resolve().parents[1] / "android/app/src/main/assets/phase4-templates.json"
        templates = json.loads(catalog.read_text(encoding="utf-8"))
        for title, instructions in templates["segments"].items():
            with self.subTest(title=title):
                sections = station_sections({"segments": [
                    {"name": "Intro"}, {"name": title, "instructions": instructions, "template_id": title},
                    {"name": "Sign-off"},
                ]})
                self.assertIn(instructions, sections[1].guidance)

    def test_phase4_rejects_over_limit_fields_and_duplicate_titles(self):
        prompt = "\n\n".join([
            "### Segment Title\nHistory", "### Coverage\n" + "x" * 501,
            "### Research instructions\n", "### Content priorities\n", "### Exclusions\n",
        ])
        profile = {"segments": [
            {"name": "Opening"}, {"name": "History", "template_id": "History", "instructions": prompt},
            {"name": "Closing"},
        ]}
        with self.assertRaisesRegex(ValueError, "Coverage exceeds 500 characters"):
            station_sections(profile)
        profile["segments"][1]["instructions"] = prompt.replace("x" * 501, "x" * 500)
        station_sections(profile)
        profile["segments"].insert(2, {"name": "history"})
        with self.assertRaisesRegex(ValueError, "titles must be unique"):
            station_sections(profile)

    def test_only_completed_random_slots_can_move_each_run(self):
        profile = {"segments": [
            {"name": "Hello", "random_position": True}, {"name": "Transit", "random_position": True},
            {"name": "Inactive", "enabled": False, "random_position": True}, {"name": "Local"},
            {"name": "Skipped", "random_position": True}, {"name": "Weather", "random_position": True},
            {"name": "Goodbye", "random_position": True},
        ]}
        sections = station_sections(profile)
        reports = [(s, s.title) for s in sections if s.title != "Skipped"]
        recorded = ["Hello", "Transit", "Local", "Weather", "Goodbye"]
        with patch("radio_production.random.shuffle", side_effect=list.reverse) as draw:
            self.assertEqual([text for _, text in broadcast_order(reports)],
                             ["Hello", "Weather", "Local", "Transit", "Goodbye"])
            broadcast_order(reports)
        self.assertEqual(draw.call_count, 2)
        self.assertEqual([text for _, text in reports], recorded)

    def test_fixed_default_and_single_random_never_shuffle(self):
        for random_position in (False, True):
            profile = {"segments": [{"name": "Opening"}, {"name": "One", "random_position": random_position},
                                    {"name": "Two"}, {"name": "Closing"}]}
            reports = [(s, s.title) for s in station_sections(profile)]
            with patch("radio_production.random.shuffle") as draw:
                self.assertEqual(broadcast_order(reports), reports)
                draw.assert_not_called()
        self.assertFalse(any(s.random_position for s in station_sections(None)))

    def test_legacy_random_station_respects_explicit_segment_settings(self):
        profile = {"random": True, "segments": [
            {"name": "Start"}, {"name": "First"}, {"name": "Second", "random_position": False}, {"name": "End"}]}
        self.assertEqual([s.random_position for s in station_sections(profile)], [False, True, False, False])
