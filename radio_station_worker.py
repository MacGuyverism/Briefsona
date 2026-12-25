"""Process one queued station edition. Invoke periodically as a separate Render job."""
import base64
import datetime as dt
import hashlib
import logging
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread
from urllib.error import HTTPError, URLError
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import radio_production
from radio_edition_search import search_segment, search_story_limit
from radio_weather import nws_forecast
from radio_production import http, produce
from radio_audio import validate_chapters
from radio_storage import supabase_server_headers
from radio_schedule import due_releases
from radio_private_feeds import private_feed_facts
import xml.etree.ElementTree as ET
from http.client import HTTPException
from radio_station_research import refresh_selected_collection_record


class StationService:
    def __init__(self):
        self.origin = os.environ["SUPABASE_URL"].rstrip("/")
        self.headers = supabase_server_headers(os.environ["SUPABASE_SECRET_KEY"])

    def rpc(self, name, **args):
        data = http(self.origin + "/rest/v1/rpc/" + name, json.dumps(args).encode(),
                    self.headers | {"Content-Type": "application/json"}, "POST")
        return json.loads(data) if data else None

    def private_feed(self, owner, endpoint):
        return self.rpc("read_briefsona_private_feed", station_owner=owner, endpoint=endpoint)

    def facts(self, owner, endpoint):
        return self.rpc("read_station_facts", station_owner=str(UUID(owner)), endpoint=endpoint)

    def cue(self, owner, cue):
        return http(self.origin + f"/storage/v1/object/authenticated/briefsona-station-cues/{UUID(owner)}/{UUID(cue)}",
                    headers=self.headers, limit=47185921)

    def upload(self, path, data, media_type):
        http(self.origin + "/storage/v1/object/briefsona-editions/" + path, data,
             self.headers | {"Content-Type": media_type}, "POST")

    def remove_assets(self, paths):
        http(self.origin + "/storage/v1/object/briefsona-editions",
             json.dumps({"prefixes": paths}).encode(),
             self.headers | {"Content-Type": "application/json"}, "DELETE")

    def record_usage(self, rows):
        http(self.origin + "/rest/v1/briefsona_provider_usage", json.dumps(rows).encode(),
             self.headers | {"Content-Type": "application/json"}, "POST")


def process(service):
    jobs = service.rpc("claim_station_edition")
    if not jobs:
        return
    job, = jobs
    args = {"job": job["id"], "token": job["lease_token"]}
    prefix = "/".join(str(UUID(job[k])) for k in ("owner_id", "station_id", "id", "lease_token"))
    stop = Event()
    lease_lost = Event()

    def heartbeat():
        while not stop.wait(30):
            try:
                if service.rpc("heartbeat_briefsona_job", **args):
                    continue
            except (OSError, ValueError):
                pass
            lease_lost.set()
            return

    def require_lease():
        if lease_lost.is_set() or not service.rpc("heartbeat_briefsona_job", **args):
            raise RuntimeError("Station production lease expired or stopped")

    provider_slot = 0

    def provider(endpoint, payload):
        nonlocal provider_slot
        require_lease()
        provider_slot += 1
        digest = hashlib.sha256(json.dumps([endpoint, payload], sort_keys=True).encode()).hexdigest()
        stage = {"audio/speech": "narration", "responses": "search"}.get(endpoint, "script")
        reservation = service.rpc("reserve_station_provider_call", **args, slot=provider_slot,
                                  digest=digest, stage_name=stage, model_name=payload["model"])
        if "response" in reservation:
            return base64.b64decode(reservation["response"])
        call = reservation["call_id"]
        try:
            response = radio_production.ai(endpoint, payload)
        except (OSError, ValueError):
            service.record_usage([{"attempt_id": args["token"], "call_id": call, "edition_id": args["job"],
                                   "stage": stage, "model": payload["model"], "unit_type": "failed_call", "units": 1}])
            raise
        if endpoint == "audio/speech":
            units = {"requested_character": len(payload["input"])}
        else:
            usage = json.loads(response).get("usage") or {}
            units = {kind: usage[field] for kind, field in (
                ("input_token", "input_tokens" if stage == "search" else "prompt_tokens"),
                ("output_token", "output_tokens" if stage == "search" else "completion_tokens"),
            ) if isinstance(usage.get(field), int) and usage[field] >= 0}
        service.rpc("finish_station_provider_call", **args, call=call,
                    encoded_response=base64.b64encode(response).decode("ascii"),
                    units={"successful_call": 1} | units)
        return response

    def station_facts(endpoint):
        require_lease()
        private = service.private_feed(job["owner_id"], endpoint)
        if isinstance(private, dict):
            try:
                return private_feed_facts(private)
            except (OSError, ValueError, ET.ParseError, HTTPException):
                print("Private feed unavailable for this edition", flush=True)
                return []
        refresh_selected_collection_record(service, endpoint)
        return [fact | {"_endpoint_id": endpoint} for fact in service.facts(job["owner_id"], endpoint)]

    thread = Thread(target=heartbeat, daemon=True)
    thread.start()
    try:
        with TemporaryDirectory() as tmp:
            requested = dt.datetime.fromisoformat(job["created_at"])
            scheduled = dt.datetime.fromisoformat(job["release_at"]) if job.get("release_at") else None
            release = scheduled or dt.datetime.now(dt.timezone.utc)
            snapshot = job["snapshot"]
            if scheduled:
                zone = snapshot.get("schedule_zone")
            else:
                zone = snapshot.get("request_zone") or (job.get("reporter_settings") or {}).get("request_zone")
            zone = zone or (snapshot.get("schedule") or {}).get("zone")
            local_airtime = None
            if zone:
                try:
                    local_airtime = (scheduled or requested).astimezone(ZoneInfo(zone))
                except (ZoneInfoNotFoundError, ValueError):
                    pass
            day = (local_airtime or requested).date()
            weather_facts = []
            if snapshot.get("weather_point"):
                require_lease()
                weather_facts = nws_forecast(snapshot["weather_point"], release, os.getenv("BRIEFSONA_NWS_USER_AGENT"))
            plan_edition = os.getenv("BRIEFSONA_EDITION_PLANNER") == "1"
            web_search = None
            if plan_edition and any(row.get("enabled", True) and row.get("web_search_enabled")
                                    for row in snapshot["segments"]):
                policy = service.rpc("briefsona_web_search_options")
                if isinstance(policy, dict) and policy.get("enabled") is True:
                    def web_search(section, date, duration, *, covered_urls=(), covered_titles=(), limit=None):
                        nonlocal provider_slot
                        require_lease()
                        geography = snapshot.get("geography")
                        limit = limit if limit is not None else search_story_limit(duration)
                        key = hashlib.sha256(json.dumps(
                            [3, section.title, section.guidance, str(date), geography, duration, limit,
                             covered_urls, covered_titles],
                            sort_keys=True).encode()).hexdigest()
                        scope = {"station_owner": job["owner_id"], "cache_key": key}
                        cached = service.rpc("read_briefsona_edition_search_cache", **scope,
                                             requested_at=requested.isoformat())
                        if cached:
                            print("Edition search cache hit: " + json.dumps({
                                "segment_id": section.segment_id,
                                "verified_records": len(cached),
                            }), flush=True)
                            # Keep subsequent provider checkpoints in the same slots.
                            provider_slot += 1
                            return cached
                        records = search_segment(provider, section, date, geography, limit,
                                                 duration=duration, covered_urls=covered_urls,
                                                 covered_titles=covered_titles)
                        if records:
                            try:
                                service.rpc("save_briefsona_edition_search_cache", **scope, stories=records)
                            except (OSError, ValueError) as error:
                                logging.warning("Edition search cache write failed: %s", type(error).__name__)
                        return records
            audio, _ = produce(day, station=snapshot, weather_facts=weather_facts,
                               plan_edition=plan_edition, web_search=web_search,
                               supplemental_facts=lambda topic: service.rpc(
                                   "read_briefsona_supplemental_facts", station_owner=job["owner_id"], topic=topic),
                               directory=Path(tmp), order_seed=job["id"], local_airtime=local_airtime,
                               read_cue=lambda cue: service.cue(job["owner_id"], cue),
                               read_facts=station_facts, provider=provider)
            metadata = validate_chapters(audio)
            notes = Path(tmp) / "production_notes.json"
            if notes.exists():
                metadata["production_notes"] = json.loads(notes.read_text())
            credited_endpoints = json.loads((Path(tmp) / "credited_endpoints.json").read_text())
            consulted = json.loads((Path(tmp) / "sources.json").read_text())
            metadata["source_credits"] = [
                {"credit": credit, "url": url}
                for credit, url in dict.fromkeys(
                    (record["credit"], record["url"]) for record in consulted
                    if record.get("credit") and record.get("url")
                )
            ]
            data = audio.read_bytes()
            metadata.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
            require_lease()
            service.upload(prefix + "/edition.mp3", data, "audio/mpeg")
            service.upload(prefix + "/chapters.json", json.dumps(metadata).encode(), "application/json")
            if credited_endpoints:
                require_lease()
                service.rpc("record_briefsona_edition_sources", **args, endpoints=credited_endpoints)
            if job.get("kind") == "scheduled":
                result = service.rpc("complete_briefsona_job", **args, stage_early=True)
                if result == "awaiting_release":
                    print("Station edition awaiting release:", job["id"], flush=True)
                    return
                published = result == "published"
            else:
                published = service.rpc("publish_briefsona_job", **args)
            if not published:
                raise RuntimeError("Station publication declined")
            print("MP3 published to Supabase:", job["station_id"], job["id"], len(data), flush=True)
    except Exception as failure:
        retryable = (failure.code in (408, 429, 500, 502, 503, 504) if isinstance(failure, HTTPError)
                     else isinstance(failure, (TimeoutError, URLError)))
        if job.get("kind") == "scheduled" and retryable and service.rpc("retry_briefsona_job", **args):
            print("Station edition queued for retry:", job["id"], flush=True)
            return
        service.rpc("fail_station_edition", **args)
        raise
    finally:
        stop.set()
        thread.join()


def release_due_editions(service):
    for job in service.rpc("due_briefsona_releases"):
        if service.rpc("publish_briefsona_job", job=job["id"], token=job["lease_token"]):
            print("Staged station edition published:", job["id"], flush=True)


def dispatch_station_editions(service, now):
    cursor = {}
    while schedules := service.rpc("active_briefsona_schedules", **cursor):
        for schedule in schedules:
            releases = due_releases(now, effective_at=dt.datetime.fromisoformat(schedule["effective_at"]),
                                    frequency=schedule["frequency"], local_time=dt.time.fromisoformat(schedule["local_time"]),
                                    zone=schedule["zone"], anchor=dt.date.fromisoformat(schedule["anchor"]),
                                    weekdays=schedule["weekdays"], month_day=schedule["month_day"])
            for instant in releases:
                service.rpc("enqueue_briefsona_occurrence", schedule_owner=schedule["owner_id"],
                            station=schedule["station_id"], expected_schedule=schedule["schedule_version"],
                            release_instant=instant.isoformat())
        cursor = {"after_owner": schedules[-1]["owner_id"], "after_station": schedules[-1]["station_id"]}


def cleanup_archive(service):
    removed = service.rpc("prune_briefsona_station_archive")
    assets = service.rpc("briefsona_orphan_edition_assets")
    if assets:
        service.remove_assets(assets)
    if removed or assets:
        print("Archive cleanup:", removed, "edition records,", len(assets), "assets", flush=True)


if __name__ == "__main__":
    if os.environ.get("RADIO_TEST_ONLY") != "0":
        raise SystemExit("Live station worker requires RADIO_TEST_ONLY=0")
    service = StationService()
    release_due_editions(service)
    dispatch_station_editions(service, dt.datetime.now(dt.timezone.utc))
    try:
        process(service)
    finally:
        cleanup_archive(service)
    service.rpc("prune_briefsona_edition_search_cache")
    removed = service.rpc("prune_briefsona_provider_usage")
    if removed:
        print("Expired provider usage records removed:", removed, flush=True)
