import json
import unittest
from unittest.mock import Mock, patch

from radio_edition_plan import write_edition
from radio_production import Section
from radio_edition_search import search_segment
import datetime as dt


def api_result(result):
    return json.dumps({"choices": [{"message": {"content": json.dumps(result)}}]}).encode()


class EditionPlanning(unittest.TestCase):
    def test_distinct_ukraine_event_single_g20_owner_and_short_report_publishes(self):
        sections = [Section("Politics", None, 500, "", segment_id="politics"),
                    Section("National News", None, 500, "", segment_id="national"),
                    Section("Local News", None, 200, "", segment_id="local")]
        def record(title, route):
            return {"title": title, "url": "https://example.org/" + route,
                    "article": title, "category": "News", "_endpoint_id": route}
        summit = record("Trump and Putin meet at G20 and mention Ukraine", "summit")
        angle = record("Ukraine discussed in the same G20 meeting", "summit-angle")
        proposal = record("Separate Ukraine ceasefire proposal announced", "ceasefire")
        provider = Mock(side_effect=[
            api_result({"stories": [
                {"segment_id": "politics", "evidence_ids": ["1", "2"], "supported_words": 650},
                {"segment_id": "national", "evidence_ids": ["2"], "supported_words": 650},
                {"segment_id": "national", "evidence_ids": ["3"], "supported_words": 650},
            ]}),
            api_result({"segments": [
                {"id": "politics", "text": "The leaders met at the G20.", "story_ids": ["1"]},
                {"id": "national", "text": "A ceasefire proposal was announced.", "story_ids": ["3"]},
            ]}),
        ])
        generated, credits, issues = write_edition(provider, sections,
            {"politics": 200, "national": 200, "local": 200},
            {"politics": [summit], "national": [angle, proposal], "local": []},
            {section.segment_id: {"name": "Sam", "style": "Clear", "speed": 1} for section in sections},
            "Test instructions", "", "2026-12-17", None, {}, 600)
        self.assertEqual(provider.call_count, 2)
        script_request = json.loads(provider.call_args.args[1]["messages"][-1]["content"])
        politics, national, local = script_request["segments"]
        self.assertEqual([story["id"] for story in politics["stories"]], ["1"])
        self.assertEqual([story["id"] for story in national["stories"]], ["3"])
        self.assertGreater(politics["target_words"], 460)
        self.assertEqual(local["target_words"], 0)
        self.assertEqual(len(generated), 2)
        self.assertIn("ceasefire", credits)
        self.assertTrue(any(issue["segment"] == "Local News" for issue in issues))

    def test_search_verifies_text_on_linked_page(self):
        excerpt = "The agency published a revised notice at its regular meeting"
        hits = {"items": [{"title": "Revised notice", "url": "https://example.org/notice",
                           "excerpt": excerpt, "date": "2026-12-17"}]}
        provider = Mock(return_value=json.dumps({"output": [
            {"type": "web_search_call", "status": "completed"},
            {"type": "message", "content": [{"type": "output_text", "text": json.dumps(hits)}]},
        ]}).encode())
        with patch("radio_edition_search.fetch_public_document", return_value=(b"<html>", hits["items"][0]["url"])), \
                patch("radio_edition_search.trafilatura.extract", return_value=excerpt), \
                patch("radio_edition_search.trafilatura.extract_metadata",
                      return_value=Mock(date="2026-12-17")):
            result = search_segment(provider, Section("Local News", None, 200, ""),
                                    dt.date(2026, 12, 17), None)
        self.assertEqual(result[0]["credit"], "example.org")
