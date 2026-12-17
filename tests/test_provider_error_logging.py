import io
import json
import os
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from urllib.error import HTTPError

from radio_production import ai


class ProviderErrorLogging(unittest.TestCase):
    def test_logs_quota_and_request_metadata_without_private_text(self):
        failure = HTTPError("https://api.openai.com/v1/chat/completions", 429, "Too Many Requests",
                            {"x-request-id": "req_example", "retry-after": "12"},
                            io.BytesIO(b'{"error":{"type":"insufficient_quota","code":"insufficient_quota","message":"private provider message"}}'))
        output = io.StringIO()
        with patch.dict(os.environ, {"OPENAI_API_KEY": "private key"}), redirect_stdout(output), \
                patch("radio_production.http", side_effect=failure):
            with self.assertRaises(HTTPError) as caught:
                ai("chat/completions", {"model": "gpt-4.1-mini", "messages": ["private prompt"]})
        self.assertIs(caught.exception, failure)
        details = json.loads(output.getvalue().removeprefix("OpenAI request failed: "))
        self.assertEqual(details, {"endpoint": "chat/completions", "model": "gpt-4.1-mini",
                                   "status": 429, "request_id": "req_example", "retry_after_seconds": "12",
                                   "type": "insufficient_quota", "code": "insufficient_quota"})
        self.assertNotIn("private", output.getvalue())

    def test_non_json_error_still_logs_status(self):
        failure = HTTPError("https://api.openai.com/v1/audio/speech", 502, "Bad Gateway",
                            {}, io.BytesIO(b"<html>error</html>"))
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test"}), redirect_stdout(io.StringIO()) as output, \
                patch("radio_production.http", side_effect=failure):
            with self.assertRaises(HTTPError):
                ai("audio/speech", {"model": "gpt-4o-mini-tts"})
        self.assertIn('"status": 502', output.getvalue())
