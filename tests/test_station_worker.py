import json
import subprocess
import unittest
from datetime import datetime, timezone
from unittest.mock import call
from unittest.mock import Mock, patch
from uuid import uuid4

from radio_station_worker import dispatch_station_editions, process
from radio_storage import supabase_server_headers


class ManualStationProduction(unittest.TestCase):
    def setUp(self):
        self.service = Mock()
        self.job = {k: str(uuid4()) for k in ("id", "owner_id", "station_id", "lease_token")}
        self.job.update(created_at="2026-12-06T12:00:00Z", snapshot={
            "minutes": 5, "name": "Harbor", "instructions": "Focus on transit.",
            "segments": [{"id": "open", "name": "Opening"}, {"id": "ports", "name": "Ports",
                          "endpoint_ids": ["port-authority"], "duration_seconds": 90},
                         {"id": "close", "name": "Closing"}],
            "reporters": {"anchor": {"name": "Lee", "voice": "nova"}}, "default_reporter": "anchor"})
        def rpc(name, **args):
            if name == "claim_station_edition":
                return [self.job]
            if name == "reserve_station_provider_call":
                return {"call_id": str(uuid4())}
            return True
        self.service.rpc.side_effect = rpc

    def test_render_and_publish_matching_audio_and_chapters(self):
        self.job.update(created_at="2026-12-14T02:53:17Z",
                        reporter_settings={"request_zone": "America/New_York"})
        self.service.facts.return_value = [{"title": "Ferry service resumes", "category": "Transit",
                                            "article": "The ferry resumed service.", "url": "https://example.org/report",
                                            "credit": "Port Authority",
                                            "corroboration": "The record supports only its own contents.",
                                            "ai_conditions": "Use extracted facts only."}]
        sample = subprocess.check_output(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                          "sine=duration=0.5", "-f", "mp3", "pipe:1"])

        def provider(endpoint, payload):
            if endpoint == "audio/speech":
                self.assertEqual(payload["voice"], "nova")
                return sample
            self.assertIn("Focus on transit.", payload["messages"][1]["content"])
            script = "The ferry resumed service."
            if "Write ONLY the Opening segment" in payload["messages"][1]["content"]:
                self.assertIn('"article": "The ferry resumed service."', payload["messages"][1]["content"])
                self.assertIn("Broadcast date 2026-12-13.", payload["messages"][1]["content"])
                self.assertIn("Local airtime is Sunday at 21:53 (evening).", payload["messages"][1]["content"])
            if "Write ONLY the Ports segment" in payload["messages"][1]["content"]:
                self.assertIn("Name the credited source on air", payload["messages"][0]["content"])
                self.assertIn("Every factual claim must be supported by the supplied fact notes.",
                              payload["messages"][0]["content"])
                for evidence in ("Port Authority", "The record supports only its own contents.",
                                 "Use extracted facts only."):
                    self.assertIn(evidence, payload["messages"][1]["content"])
                script = "The Port Authority reports that the ferry resumed service.\nSOURCES: 1, 1, 999"
            return json.dumps({"choices": [{"message": {"content": script}}],
                               "usage": {"prompt_tokens": 10, "completion_tokens": 5}}).encode()

        with patch("radio_production.ai", provider), patch("radio_production.collect_feeds", side_effect=AssertionError):
            process(self.service)
        self.service.facts.assert_called_once_with(self.job["owner_id"], "port-authority")
        audio, metadata = [c.args for c in self.service.upload.call_args_list]
        self.assertTrue(audio[0].endswith("/edition.mp3"))
        chapters = json.loads(metadata[1])
        self.assertEqual(chapters["bytes"], len(audio[1]))
        self.assertEqual([c["title"] for c in chapters["chapters"]], ["Opening", "Ports", "Closing"])
        self.assertTrue(all(c["reporter"] == "Lee" for c in chapters["chapters"]))
        self.assertIn("The ferry resumed service.", chapters["transcript"])
        self.assertIn("The Port Authority reports that the ferry resumed service.", chapters["transcript"])
        self.assertEqual(chapters["source_credits"], [
            {"credit": "Port Authority", "url": "https://example.org/report"}
        ])
        self.assertNotIn("SOURCES:", chapters["transcript"])
        self.service.rpc.assert_any_call("record_briefsona_edition_sources",
            job=self.job["id"], token=self.job["lease_token"], endpoints=["port-authority"])
        self.assertTrue(chapters["captions"])
        self.assertTrue(all(0 <= c["start_ms"] < c["end_ms"] <= chapters["duration_ms"]
                            for c in chapters["captions"]))
        completions = [call.kwargs for call in self.service.rpc.call_args_list
                       if call.args[0] == "finish_station_provider_call"]
        self.assertEqual(sum(call["units"].get("input_token", 0) for call in completions), 30)
        self.assertEqual(sum(call["units"].get("output_token", 0) for call in completions), 15)
        self.assertTrue(any(call["units"].get("requested_character", 0) > 0 for call in completions))
        self.assertTrue(all(call["token"] == self.job["lease_token"] for call in completions))
        self.assertEqual(self.service.rpc.call_args.args, ("publish_briefsona_job",))

    def test_reclaimed_job_reuses_completed_provider_responses(self):
        self.service.facts.return_value = [{"title": "Ferry", "category": "Transit",
                                           "article": "The ferry resumed.", "url": "https://example.org"}]
        sample = subprocess.check_output(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                          "sine=duration=0.5", "-f", "mp3", "pipe:1"])
        checkpoints = {}
        pending = {}

        def rpc(name, **args):
            if name == "claim_station_edition":
                return [self.job]
            if name == "reserve_station_provider_call":
                slot = args["slot"]
                if slot in checkpoints:
                    digest, response = checkpoints[slot]
                    self.assertEqual(args["digest"], digest)
                    return {"response": response}
                call_id = str(uuid4())
                pending[call_id] = (slot, args["digest"])
                return {"call_id": call_id}
            if name == "finish_station_provider_call":
                slot, digest = pending.pop(args["call"])
                checkpoints[slot] = (digest, args["encoded_response"])
            return True
        self.service.rpc.side_effect = rpc
        self.service.upload.side_effect = KeyboardInterrupt
        with patch("radio_production.ai", side_effect=lambda endpoint, _: sample if endpoint == "audio/speech"
                   else b'{"choices":[{"message":{"content":"The ferry resumed."}}]}') as provider:
            with self.assertRaises(KeyboardInterrupt):
                process(self.service)
            self.assertEqual(provider.call_count, 6)
        self.job["lease_token"] = str(uuid4())
        self.service.upload.side_effect = None
        with patch("radio_production.ai", side_effect=AssertionError) as provider:
            process(self.service)
            provider.assert_not_called()
        self.assertEqual(self.service.rpc.call_args.args, ("publish_briefsona_job",))

    def test_cancelled_lease_stops_before_provider_cost_or_upload(self):
        self.service.rpc.side_effect = [[self.job], False, None]
        self.service.facts.return_value = [{"title": "Ferry resumes", "category": "Transit",
                                            "article": "The ferry resumed.", "url": "https://example.org/report"}]
        with patch("radio_production.ai") as provider, self.assertRaisesRegex(RuntimeError, "lease expired or stopped"):
            process(self.service)
        provider.assert_not_called()
        self.service.upload.assert_not_called()
        args = {"job": self.job["id"], "token": self.job["lease_token"]}
        self.assertEqual(self.service.rpc.call_args_list, [call("claim_station_edition"),
                         call("heartbeat_briefsona_job", **args), call("fail_station_edition", **args)])

    def test_station_rpc_uses_http_transport(self):
        from radio_station_worker import StationService

        with patch.dict("os.environ", {"SUPABASE_URL": "https://example.org",
                                       "SUPABASE_SECRET_KEY": "sb_secret_test"}):
            service = StationService()
        with patch("radio_production.urllib.request.urlopen") as open_url:
            open_url.return_value.__enter__.return_value.read.return_value = b"[]"
            self.assertEqual(service.rpc("due_briefsona_releases"), [])
            self.assertEqual(open_url.call_args.args[0].full_url,
                             "https://example.org/rest/v1/rpc/due_briefsona_releases")

    def test_supabase_server_key_headers(self):
        self.assertEqual(supabase_server_headers("sb_secret_example"), {"apikey": "sb_secret_example"})
        self.assertEqual(supabase_server_headers("legacy.jwt"),
                         {"apikey": "legacy.jwt", "Authorization": "Bearer legacy.jwt"})

    def test_dispatch_sends_occurrence_and_paginates(self):
        schedule = {"owner_id": self.job["owner_id"], "station_id": self.job["station_id"],
                    "schedule_version": str(uuid4()), "frequency": "daily", "local_time": "07:00:00",
                    "zone": "America/New_York", "anchor": "2026-01-01", "weekdays": list(range(7)),
                    "month_day": None, "effective_at": "2026-12-06T12:00:00Z"}
        self.service.rpc.side_effect = [[schedule], None, []]
        dispatch_station_editions(self.service, datetime(2026, 12, 7, 11, 15, tzinfo=timezone.utc))
        self.assertEqual(self.service.rpc.call_args_list, [call("active_briefsona_schedules"),
                         call("enqueue_briefsona_occurrence", schedule_owner=schedule["owner_id"],
                              station=schedule["station_id"], expected_schedule=schedule["schedule_version"],
                              release_instant="2026-12-07T12:00:00+00:00"),
                         call("active_briefsona_schedules", after_owner=schedule["owner_id"],
                              after_station=schedule["station_id"])])

    def test_no_evidence_fails_before_provider_or_upload(self):
        self.service.facts.return_value = []
        with patch("radio_production.ai", side_effect=AssertionError), self.assertRaisesRegex(RuntimeError, "No verified"):
            process(self.service)
        self.service.upload.assert_not_called()
        self.assertEqual(self.service.rpc.call_args.args, ("fail_station_edition",))
