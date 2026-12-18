"""Read public feed entries for the owner who selected a private feed."""
import datetime as dt
from email.utils import parsedate_to_datetime
import http.client
import ipaddress
import socket
import ssl
from urllib.parse import urljoin, urlsplit
import xml.etree.ElementTree as ET


class PublicHTTPSConnection(http.client.HTTPSConnection):
    def connect(self):
        addresses = socket.getaddrinfo(self.host, self.port, type=socket.SOCK_STREAM)
        ips = [ipaddress.ip_address(row[4][0]) for row in addresses]
        if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
            raise ValueError("Feed must resolve to a public address")
        context = ssl.create_default_context()
        last_error = None
        for family, kind, protocol, _, address in addresses:
            connection = socket.socket(family, kind, protocol)
            try:
                connection.settimeout(self.timeout)
                connection.connect(address)
                self.sock = context.wrap_socket(connection, server_hostname=self.host)
                return
            except OSError as error:
                last_error = error
                connection.close()
        raise OSError("Could not connect to the public feed") from last_error


def fetch_public_document(url):
    for _ in range(4):
        target = urlsplit(url)
        if (target.scheme != "https" or not target.hostname or target.username is not None
                or target.port not in (None, 443)):
            raise ValueError("Expected a public HTTPS feed")
        path = target.path or "/"
        if target.query:
            path += "?" + target.query
        conn = PublicHTTPSConnection(target.hostname, timeout=6)
        try:
            conn.request("GET", path, headers={"User-Agent": "Briefsona private feed"})
            with conn.getresponse() as response:
                if response.status in (301, 302, 303, 307, 308) and response.getheader("Location"):
                    url = urljoin(url, response.getheader("Location"))
                    continue
                if response.status != 200:
                    raise ValueError("Feed could not be retrieved")
                body = response.read(1048577)
                if len(body) > 1048576:
                    raise ValueError("Public document exceeds size limit")
                return body, url
        finally:
            conn.close()
    raise ValueError("Too many feed redirects")


def fetch_feed(url):
    body, url = fetch_public_document(url)
    xml_prefixes = body.upper().replace(bytes(1), b"")
    if b"<!DOCTYPE" in xml_prefixes or b"<!ENTITY" in xml_prefixes:
        raise ValueError("Unsupported feed document")
    return ET.fromstring(body), url


def private_feed_facts(feed, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    root, url = fetch_feed(feed["url"])
    if root.tag.rsplit("}", 1)[-1] not in {"rss", "feed", "RDF"}:
        return []
    records = []
    for row in (root.findall(".//{*}item") + root.findall("./{*}entry"))[:40]:
        title = " ".join((row.findtext("{*}title") or "").split())[:250]
        link = next((entry.get("href") or entry.text for entry in row.findall("{*}link")
                     if entry.get("rel", "alternate") == "alternate" and (entry.get("href") or entry.text)), "")
        evidence = urlsplit(urljoin(url, link.strip()))
        stamp = next((value for tag in ("pubDate", "published", "updated", "date")
                      if (value := row.findtext("{*}" + tag))), "")
        try:
            try:
                date = parsedate_to_datetime(stamp)
            except ValueError:
                date = dt.datetime.fromisoformat(stamp)
            if date.tzinfo is None or not dt.timedelta(0) <= now - date <= dt.timedelta(days=7):
                continue
        except (TypeError, ValueError, OverflowError):
            continue
        if not title or not link or evidence.scheme != "https" or not evidence.hostname or evidence.username is not None:
            continue
        records.append(dict(title=title, url=evidence.geturl(), category="Private RSS",
                            article=f"The publisher posted a feed entry about this topic on {date.date()}: {title}",
                            credit=evidence.hostname,
                            corroboration="The feed verifies the publisher's announcement only.",
                            ai_conditions="Attribute and paraphrase the announcement. Do not infer details from the headline."))
        if len(records) >= 12:
            break
    return records
