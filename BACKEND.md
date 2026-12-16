# Backend

Install `requirements.txt`, FFmpeg and FFprobe. Run `python -m unittest discover -s tests -v` from the repository root. Dispatch **Produce ChatGPT Radio broadcast** against the feature branch to generate a review MP3 and JSON with repository-provided OpenAI credentials. Feature runs set `RADIO_TEST_ONLY=1` and use zero Supabase reads or writes.

Feature-branch review runs accept optional sample station JSON in the workflow’s `station_profile` input or locally in `RADIO_STATION_PROFILE` with `RADIO_TEST_ONLY=1`. Use the Android profile format. For example, this lineup permits Transit and Weather to swap around a fixed Local News report. The producer draws the order once for each edition and uses it for the script, audio, and both chapter formats. Dispatch from saved device profiles belongs to per-station production in v0.0.4.

```json
{"segments":[{"name":"Opening"},{"name":"Transit","random_position":true},{"name":"Local News"},{"name":"Weather","random_position":true},{"name":"Closing"}]}
```

Preferred, supplemental and discovery feeds are queried concurrently on every run. Each publisher record must supply accessible article text. Google News discovery records are resolved to their publishers before article extraction. Exact duplicates and syndicated copies are excluded. Similarity groups keep independent accounts for attribution. The verified default feeds live in radio_feeds.py.

Production begins at 06:15 America/New_York for the 07:00 release. GitHub Actions serializes main-branch manual and scheduled runs. Both skip an edition only when it is already indexed as published. If a run indexed verified media in the archive before it stopped, the next run repairs the latest pointer. Old claim objects expire through retention. Staging holds local files and refreshes status every 30 seconds. Publishing verifies uploaded audio and chapter bytes before indexing immutable media objects. Failed production preserves the previously published episode. Retention covers the current and previous six Eastern dates. The last successful edition remains available if it falls outside that window during a prolonged outage.

The public bucket exposes `archive.json`, legacy `latest.json`, and `status.json` below `/storage/v1/object/public/chatgpt-radio/`. The archive contains immutable episode paths, timestamps, duration, byte count and SHA-256 for the MP3 and chapter JSON. New chapter files include waveform samples. Android needs the HTTPS project origin in Settings. Production uses the existing private GitHub secrets. Public storage credentials are unnecessary.

## November 25 Eastern review broadcast

The feature run retrieved 98 accessible articles from 124 candidate URLs. It produced a 4,052-word script and a 28:00 mono MP3 at 64 kbps. FFmpeg decoded the full downloaded artifact, and all nine embedded chapter titles, time boundaries and ordering matched the JSON sidecar. The run used test mode. [Review broadcast](https://github.com/MacGuyverism/chatgpt-radio/actions/runs/45730398204)

A separate live retrieval check returned 40 articles through preferred feeds, 27 through supplemental feeds, and 35 through Google News discovery. Newly verified publisher endpoints included Al Jazeera, Fox Business, NASA, ScienceDaily, Ars Technica, TechCrunch, KrebsOnSecurity, BleepingComputer and Space.com. Some candidate endpoints returned access errors, HTML, or an unreadable article. Availability varies by runner and publisher.

The Actions APK embeds the public HTTPS Supabase project origin. Locally built APKs can supply it through BRIEFSONA_PROJECT_URL at build time or through Settings on the device.

## Station backup setup

Use a separate Supabase project for feature-branch backup testing. Enable anonymous sign-ins and apply the SQL migration under `supabase/migrations/`. Set `BRIEFSONA_BACKUP_URL` and `BRIEFSONA_BACKUP_PUBLISHABLE_KEY` as repository variables for Android CI or environment variables for a local build. Use the project's public `sb_publishable_` key. The broadcast project origin continues to use `BRIEFSONA_PROJECT_URL`. With no backup configuration, station edits remain available on-device and show **Backup setup required**.

Station backups store profile revisions and their imported sound bites under the installation's anonymous user ID. The private bucket and profile table are separate from the broadcast archive. Clearing app data removes the installation's credentials. Account linking and recovery are future work.

### Manual station editions (Phase 4 feature branch)

Apply the station backup and production migrations through
`202612060002_manual_editions.sql` to the test project. Build the Android client
with the same backup project origin and publishable key. Save the station first.
Under a research segment, Preferred sources lists endpoints with unexpired,
production-approved fact notes visible to this owner. Save the selection and use
Produce broadcast now. A service-role research process supplies reviewed facts
to `briefsona_reviewed_facts`. Supply independently written factual notes and
provenance URLs only after the endpoint and the use of the notes have been
cleared. A missing eligible source leaves the previous edition available.

Use the existing Render Docker image with command
`python -u radio_station_worker.py` in a **separate job** for the manual queue.
It claims at most one edition per invocation. Configure the test Supabase origin,
server secret, and OpenAI service key on that job. The live worker requires
`RADIO_TEST_ONLY=0`; component tests use injected providers and local audio.
A published edition has both objects under the same fenced private prefix and
a published job row. Use Retrieve broadcast on the loaded station, then Play.

### Catalog approval for station production

Hosted preview uses the [source onboarding policy](https://github.com/MacGuyverism/chatgpt-radio/blob/research/source-catalog/SOURCE_ONBOARDING.md).
Enable the preview policy only in the preview database. Apply documented
exact-route reviews with `briefsona_research.apply_preview_endpoint_review`.
Eligible findings automatically create an approval. A blocking finding
revokes the current approval. Keep original publisher evidence and use
attributed fact notes with canonical links. Picker readiness requires a
current fact visible to that owner and worker. Production follows the
approval process below.



Apply the catalog migrations through `202612070003_catalog_fact_access.sql` before
deploying the station worker that calls `read_station_facts`. Stage a pinned v3
catalog and choose its commit in the singleton `briefsona_research.production_catalog`
row. A catalog maintainer approves individual endpoints in
`briefsona_research.endpoint_approvals` after testing the endpoint-specific
controls. Record the test evidence in `control_evidence`. Attach the returned
`approval_id` to each reviewed fact cleared under that policy.

Set `revoked_at=now()` on the approval to withdraw its facts from subsequent
worker reads and the preferred-source picker. Changing the production commit
also excludes approvals for other commits. Reapproval creates a new approval
ID; previously reviewed facts require review under that approval before reuse.
Existing facts without an approval ID are excluded. Restriction changes do not
recall facts already returned to an in-flight worker.

To apply catalog preview reviews to matching active routes, run
`python radio_catalog_stage.py REPOSITORY REVIEW_COMMIT --apply-preview-reviews ACTIVE_COMMIT`
against the preview database. Enable the preview policy before running this import.
