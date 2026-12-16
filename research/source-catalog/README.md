# Briefsona Source Catalog

Research-only staging, not a production allowlist. The database contains provider metadata, retrieval configuration, public policy links, and check results. It contains no credentials, private addresses, downloaded articles, or broadcasts. Work stays on `research/source-catalog`; this directory does not alter Android, production services, infrastructure, or workflows.

## Files and reproduction

- `briefsona_sources.sqlite3`: UTF-8 SQLite snapshot. `schema.sql` is the authoritative v3 DDL, and `schema-version.txt` matches SQLite's `user_version`.
- `inputs/*.json`: reviewed, metadata-only research batches. Keep stable slugs and append new observations to `checks` when re-verifying an existing source.
- `exports/*.csv`: normalized UTF-8 exchange files. Empty cells are SQL NULL unless the schema declares a text default; consult the SQLite snapshot when the distinction matters.
- `research-progress.md`, `coverage-gaps.csv`, `licensing-review.csv`: generated status and triage views.
- `licensing-audits/*.json` records timestamped policy reassessments in chronological order. A rebuild applies these after discovery and adds evidence and licensing checks without erasing earlier findings. See [licensing-audit.md](licensing-audit.md) and the linked rights matrix.
- `exports/source-credits.json` and `exports/source-credits.csv`: spoken and full credits, scoped to documented feeds. See [integration guidance](integration/README.md).

Run `python3 catalog.py` to rebuild the database and exports. Run `python3 catalog.py --validate-only` to verify the stored snapshot. Use SQLite with JSON functions and enable `PRAGMA foreign_keys = ON` on **every** connection. UUIDs derive from stable slugs and record identities; do not rename existing slugs to change display labels. Updates to checks are append-only; keep older check objects in the input record.

## What counts as verified

A distinct publisher or publication is a source (not each feed, language, municipal department page or topic). Counts report only providers with at least one checked usable endpoint as verified; first-time tests, failures, restricted candidates, duplicate syndication, and geographic or licensing gaps are tracked separately. A 200 response, feed directory, or endpoint documentation alone is not content verification. An empty but structurally valid weather alert can be legitimate; verify a second product with usable data before treating the provider as fully sampled. For historical datasets, distinguish dataset-update time from an artifact's historical date. A verified endpoint may still have unconfirmed freshness, publishing cadence, ownership scope, or commercial rights. Those limitations belong in check history and notes. Endpoint availability is not legal clearance.

Discovery and QA sequence: establish official publisher and custody; normalize URL without removing functional parameters; compare slug, homepage/domain, ownership, redirects and syndication; look for a documented feed/API first; review official terms and applicable automated-access policies; make a low-volume bounded test only where allowed; confirm parsing and date/coverage evidence; store checked metadata and recommend review cadence. No retries through authentication, CAPTCHA, access blocks, rate limits, or paid barriers. Respect `Retry-After`, explicit limits, and per-origin pacing. An inconclusive result never converts to approval.

## Licensing and caching

`APPROVED` and `APPROVED_WITH_CONDITIONS` describe the **evidenced workflow and endpoint scope**, not an entire website. Where rights are not explicit enough, use `REVIEW_REQUIRED`. `PROHIBITED`, `PAID_ONLY` and `UNAVAILABLE` are excluded. Public feeds and robot rules are not copyright permission. Keep third-party/signage/endorsement exceptions and attribution requirements separate. Copy only brief supporting excerpts when allowed. This is a research classification, not legal advice.

The database defaults production eligibility to false. Any later deployment must use `production_eligible_endpoints`, not query source status alone, and confirm endpoint-scoped commercial access, temporary storage or zero retention, permitted AI processing and distribution, and implemented restrictions. Re-check the applicable rights before enabling anything.

Respect publisher cache headers, licence caps and quotas. Where an update window is documented, set the minimum refresh interval no shorter than the publication cadence, and schedule the first check after the release using its IANA timezone. Example: a daily 05:00 release should not be polled every 15 minutes; a market source with a 15-minute cadence may be checked once per interval if its terms and quota allow it. If the licence or HTTP policies forbid shared caching, do not cache. Recommendations for blocked or unreviewed sources are not permission to fetch. Any later production integration should revalidate conditionally, use stale/expiry policy rather than retain an archive, and suppress simultaneous duplicate refreshes per exact endpoint.

## Geographic matching and migration

[Local News by state](exports/local-news-by-state.csv) counts documented municipality, county and evidenced-radius sources for all 50 states and D.C. It separates source verification, newsroom and civic sources, and exact facts-only availability. A single listed jurisdiction is a foothold, not statewide coverage; newsroom counts do not prove independent ownership. Newsroom page verification is not repeatable polling or commercial clearance. For each source, retain jurisdiction evidence independent of ZIP coordinates.

Coverage is many-to-many. Store countries as ISO alpha-2 and use full subdivision identifiers such as `US-RI`; preserve postal codes as text. A municipal source covers its jurisdiction; that does not establish a publisher's radius, central office location, or independent reporting. Assign radial coverage to local news only with actual footprint evidence. Without it, do not invent a radius, and use verified editorial jurisdictions where known. A center postal code locates a reference point, not the population served. Where supplied from the U.S. Census, a ZCTA internal point is a representative geographic coordinate, not a USPS delivery boundary, source office location, or editorial radius. Keep the footprint evidence in `geographic_evidence_url` and identify the coordinate dataset separately in `notes`. Leave `coverage_radius_km` NULL unless the actual radial service or editorial reach is documented; use an evidenced municipality, county or region instead.

For future recommendations, resolve the listener postal code locally to an area/centroid; never send their postal code to publishers as part of catalog discovery. Filter by trusted endpoint view, language and category/topic; match exact municipality or county, then an evidenced radius (bounding-box prefilter + great-circle calculation), then prefer closest/more relevant independent ownership groups. Regional recommendations match the exact country/subdivision. Limit each result to five; return fewer rather than fill with mismatched or unapproved sources. Descending evidence confidence and deterministic source ID should break ties.

PostgreSQL/Supabase migration: map stable text UUIDs to `uuid`, UTC text to `timestamptz`, SQLite flags to `boolean`, schedule JSON to `jsonb`, and preserve NULL and composite keys. Recreate coverage indexes with optional PostGIS for radius lookups. Port the eligibility triggers and append-only rights before importing. Import parents and category definitions first, then endpoints/mappings/coverage, then evidence/history. No connection to production is needed for research.

For the distinction between citing a source, reporting independently checked facts, and clearing automated commercial ingestion, see [editorial use](integration/editorial-use.md) and the [source workflow status matrix](exports/source-workflow-status.csv).

## Automated factual research

See [the fact-gathering workflow](integration/automated-fact-gathering.md). Filter the [fact-gathering export](exports/fact-gathering.csv) or SQLite endpoint_reporting_decisions view to reporting_status=AVAILABLE (or fact_gathering_status=AVAILABLE in the short export). Availability is limited to the exact route and documented facts; it does not grant permission to copy articles, enable production or use other publisher endpoints. The fact-gathering-reviews directory holds dated narrow-scope decisions.

The [complete endpoint decision register](exports/endpoint-reporting-decisions.csv) includes rejected, pending, and original-wording routes. For a local, offline lookup: run `python catalog.py --lookup-endpoint 'https://example.org/exact/path?functional=parameter'`. Unknown routes return UNREVIEWED_URL. No lookup contacts the site, and no approval is inherited from a provider, domain, API family, similar path, or different query. The original lower-level fact_gathering_endpoints view stores evidence inputs; only endpoint_reporting_decisions is the current fact-workflow decision register.

## Hosted preview approval

The [governing preview policy](../../SOURCE_ONBOARDING.md#governing-preview-approval-policy) applies to every runner. The existing production decision register records production eligibility and publisher evidence. The preview review table records exact-route decisions and technical evidence separately. Missing or ambiguous permission alone does not prevent preview approval.
