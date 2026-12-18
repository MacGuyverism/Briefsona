import datetime as dt
import socket
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch

from radio_private_feeds import PublicHTTPSConnection, private_feed_facts


class PrivateFeedTests(unittest.TestCase):
    def test_atom_uses_only_recent_public_links_and_publisher_credit(self):
        root = ET.fromstring("""
            <feed xmlns="http://www.w3.org/2005/Atom">
                <entry><title>Service notice</title><updated>2026-12-17T10:00:00Z</updated>
                    <link href="/notices/one"/></entry>
                <entry><title>Old notice</title><updated>2026-10-01T10:00:00Z</updated>
                    <link href="/notices/old"/></entry>
                <entry><title>Missing link</title><updated>2026-12-17T10:00:00Z</updated></entry>
            </feed>
        """)
        with patch("radio_private_feeds.fetch_feed", return_value=(root, "https://example.org/feed")):
            records = private_feed_facts({"url": "https://example.org/feed"},
                                         dt.datetime(2026, 12, 17, 12, tzinfo=dt.timezone.utc))
        self.assertEqual([(item["title"], item["url"], item["credit"]) for item in records],
                         [("Service notice", "https://example.org/notices/one", "example.org")])

    def test_internal_destination_is_rejected_before_connect(self):
        private = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443))]
        with patch("radio_private_feeds.socket.getaddrinfo", return_value=private), \
                patch("radio_private_feeds.socket.socket") as connect:
            with self.assertRaisesRegex(ValueError, "public address"):
                PublicHTTPSConnection("example.org").connect()
        connect.assert_not_called()
