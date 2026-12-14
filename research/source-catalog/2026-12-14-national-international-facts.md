# National and International News: exact facts-only review

Reviewed 2026-12-14T15:43:42Z. Four new verified providers, restricted to the exact documented routes below. This research update does not enable production. Credits and independent corroboration rules are in the exact-route decision register.

## U.S. Government Accountability Office — national-news

- Endpoint: <https://www.gao.gov/rss/reports.xml>
- [Route documentation](https://www.gao.gov/about/stay-connected) · [Site policy](https://www.gao.gov/copyright)
- Test: No-auth exact HTTP GET 200, application/rss+xml; 99,073 bytes and 25 parsed items, newest 2026-12-14T12:01:21Z (report GAO-27-108922); public cache max-age=900. GAO publishes the exact RSS link and its wildcard robots rules do not disallow /rss/reports.xml; crawl-delay is 420 seconds.
- Allowed facts: GAO product/report identifier, RSS publication timestamp, canonical GAO product URL, controlled document type if supplied, issuing agency and audit subject or documented fact stated by GAO. Label dates as feed publication when original report date differs; no quoted passages.
- Scope: GAO works are reusable per GAO’s site terms; report audit findings as GAO findings. Review product and underlying authoritative records for material claims; never treat recommendations as enacted policy, projections as actuals or other agencies’ charges as proven. Omit embedded third-party content, media, personal data, agency marks and any implication of GAO endorsement. Do not crawl report-listing paths blocked by robots. At most hourly, and respect GAO wildcard 420-second origin-wide crawl delay, any stricter cache/backoff/Retry-After, and one request shared across users. Technical ceiling recorded from crawl-delay, not a published API quota.
- AI and retention: The publisher has no separate AI-specific grant for this route; limited inference on normalized factual fields follows the stated publication and reuse scope. No original prose, raw responses, training, vendor reuse, or persistent raw logs. Raw retention is zero.
- Credit: Source: U.S. Government Accountability Office, report number and official product link. Identify the narration as Briefsona’s, not GAO’s.

## Federal Bureau of Investigation — national-news

- Endpoint: <https://www.fbi.gov/feeds/national-press-releases/rss.xml>
- [Route documentation](https://www.fbi.gov/feeds/national-press-releases) · [Site policy](https://www.justice.gov/legalpolicies)
- Test: Anonymous HTTP GET 200 application/atom+xml; charset=utf-8, 188,763 bytes. Parsed 300 RSS 2.0 items. Newest item 2026-12-10T15:24:00Z. FBI feed page offers this exact format; wildcard robots rules do not bar this route. Origin Cache-Control: public, max-age=3600.
- Allowed facts: Official canonical item URL from validated HTTPS fbi.gov/news/press-releases/ GUID (no separate link required), publication or update timestamp, issuing office, verified agency action or public announcement category, jurisdiction and procedural status. Exclude case party, victim or witness identifiers and any tactical or replication detail.
- Scope: U.S. federal employee-authored facts only; never copy allegations as established outcomes, and check a current authorized court record or separate official source where relevant. No arrests as convictions, quotes, personal contacts, third-party materials, marks or endorsement. No general crawling or fetching sensitive linked material. At most hourly and never faster than origin cache requirements; use Last-Modified if provided, single shared request, 2 MiB bounded parse and backoff for Retry-After, 429 or changed restrictions; no published numerical route quota found.
- AI and retention: The publisher has no separate AI-specific grant for this route; limited inference on normalized factual fields follows the stated publication and reuse scope. No original prose, raw responses, training, vendor reuse, or persistent raw logs. Raw retention is zero.
- Credit: Source: Federal Bureau of Investigation, National Press Releases, link to official item. Identify summaries as Briefsona’s, with no endorsement.

## UK Foreign, Commonwealth & Development Office — international-news

- Endpoint: <https://www.gov.uk/search/news-and-communications.atom?organisations%5B%5D=foreign-commonwealth-development-office>
- [Route documentation](https://www.gov.uk/search/news-and-communications?organisations%5B%5D=foreign-commonwealth-development-office) · [Site policy](https://www.gov.uk/help/terms-conditions)
- Test: No-auth HTTP GET 200 application/atom+xml; 16,232 bytes, 20 parsed entries; most recent update 2026-12-14 15:25:28 UTC. Observed ETag and public max-age=300. The official filtered index supplies the exact Atom link; the wildcard robots rule for /search/all does not govern this exact filter.
- Allowed facts: Atom id, updated timestamp labeled as update not first publication, same-origin canonical item link, verified issuing organization, dated foreign-policy action and affected jurisdiction derived transiently from first-party title/summary. Discard title and summary wording after extraction.
- Scope: UK position, not independent proof of external claims; verify issuer on the linked item and corroborate disputed facts separately with a counterpart, UN or authoritative public record. Exclude source-specific opt-outs, third-party content, personal or contact data, marks, graphics and quotes; no endorsement. OGL permits commercial adaptation within scope. Poll at most hourly; use conditional GET with ETag, single shared request, cap 1 MiB and honor Retry-After, 429, origin restrictions and policy changes; no published numeric route quota found.
- AI and retention: The publisher has no separate AI-specific grant for this route; limited inference on normalized factual fields follows the stated publication and reuse scope. No original prose, raw responses, training, vendor reuse, or persistent raw logs. Raw retention is zero.
- Credit: Spoken: Source: UK Foreign, Commonwealth & Development Office. Show official item title/link and licence link, with: Contains public sector information licensed under the Open Government Licence v3.0. Identify the report as Briefsona’s original summary.

## Eurostat — international-news

- Endpoint: <https://ec.europa.eu/eurostat/api/dissemination/catalogue/rss/en/statistics-update.rss>
- [Route documentation](https://ec.europa.eu/eurostat/web/user-guides/data-browser/api-data-access/api-getting-started/catalogue-api) · [Site policy](https://ec.europa.eu/eurostat/help/copyright-notice)
- Test: Anonymous HTTP 200 application/xml, 676,710 bytes, 2,077 parsed items, no ETag or Last-Modified observed. Newest publisher-local update 2026-12-14 11:00 Europe/Brussels (10:00 UTC); sample dataset EI_ISEN_M had UPDATED_DATASET_DATA. Official route docs name the URL and 11:00/23:00 Europe/Brussels schedule.
- Allowed facts: Eurostat dataset identifier, controlled update category, release timestamp normalized from Europe/Brussels, validated official dataset link, and plain factual dataset subject. No statistic values, trends or geography inferred from the update notice alone.
- Scope: This route proves Eurostat posted an update notice, not that a statistic changed; confirm values and time periods separately from the official release and, where material, national data. This approval does not extend to dataset downloads, third-party and non-EU material with rights exceptions, editorial wording, marks or media; no endorsement. At most twice daily at approximately 11:10 and 23:10 Europe/Brussels subject to documented release windows, 2 MiB cap and single shared retrieval; respect Retry-After, 429 and policy changes. No published numeric route quota found.
- AI and retention: The publisher has no separate AI-specific grant for this route; limited inference on normalized factual fields follows the stated publication and reuse scope. No original prose, raw responses, training, vendor reuse, or persistent raw logs. Raw retention is zero.
- Credit: Spoken: Source: Eurostat. Show European Commission, Eurostat, dataset title or identifier, official dataset link and applicable license; link CC BY 4.0 when applicable to EU-owned material and identify Briefsona’s changes.
