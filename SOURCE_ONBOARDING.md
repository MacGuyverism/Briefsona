# Add a source to Briefsona

Run `$addsource [publisher, exact URL, or topic and region]`. Examples include
`$addsource [NOAA National Hurricane Center]` and
`$addsource [international business news, two publishers]`.
For a topic request, aim for two distinct publishers when available.

Use the current `research/source-catalog` branch of
`MacGuyverism/chatgpt-radio`. Follow the
[catalog workflow](research/source-catalog/README.md) and the
[Phase 4 operator instructions](https://github.com/MacGuyverism/chatgpt-radio/blob/feature/phase4-production-foundation/BACKEND.md)
for hosted activation. Use hosted preview by default.

## Discovery and verification

1. Identify the publisher, display name, stable source slug, exact endpoint URL
   with functional parameters, and endpoint type (RSS, Atom, API format, or
   other). Check existing source records, exact routes, redirects and syndication
   before adding an entry.
2. Use existing category IDs from [categories.csv](research/source-catalog/exports/categories.csv).
   Apply multiple IDs when the endpoint actually supports each. Use the existing
   [geographic coverage format](research/source-catalog/exports/geographic_coverage.csv)
   and tag where the data applies. Use worldwide coverage only when supported.
3. Check official terms, automated access, fees, credentials, rate limits and
   attribution. Test the exact route with a bounded fetch and parse using the
   intended worker access method. Record UTC check time, status, effective URL,
   record date and a stable ID or canonical link. Try an official alternate if
   appropriate. Record access blocks and empty feeds accurately.
4. Verify at least one concrete fact with publisher credit, canonical evidence
   URL, publication or observation date, verification date and expiry or refresh
   cadence. Keep only the fields needed for original fact-based reporting.
   Verify stories discovered through aggregators at the original source. Record
   independent corroboration when required. A successful fetch alone establishes
   reachability.

## Approval, catalog and app

5. Record the exact endpoint decision using the existing review schemas. Include
   terms evidence, allowed fields and use, attribution, limits and corroboration
   requirements. Automatically approve eligible routes in hosted preview under the
   owner’s standing authorization. Review publisher evidence for applicable
   restrictions. No individual sign-off or affirmative publisher grant is
   needed. Do not transfer approval across routes. Keep Sefaria inactive for audit per the existing decision.
6. Update the catalog input and review records, preserving stable IDs and check
   history. From `research/source-catalog`, run `python3 catalog.py` and
   `python3 catalog.py --validate-only`. Inspect the changed exports and commit
   the reviewed records and generated outputs to the research branch using the
   project's normal publication workflow.
7. Follow the Phase 4 operator workflow to stage the catalog revision, apply the
   authorized exact-endpoint preview approval, and load or refresh a verified
   fact. Confirm the authenticated app picker lists the source for the intended
   category or geography and shows **Facts ready**. Confirm the preview worker
   retrieves the fact with its link and credit. Record automatic or manual
   refresh. Report picker API verification as such when device verification
   is unavailable. Production activation requires a separate request.

Return one row per endpoint with publisher and display name, exact URL and type,
category and geographic tags, check timestamp and result, verified fact and
evidence, approval ID or decision, catalog commit, picker result, worker result
and refresh status. Mark research-only and blocked records at the stage reached.
Name the next action and continue with other endpoints.

## Cross-workspace use and Luna

In Codex, open a checkout containing this branch so the project skill under
`.agents/skills/addsource` is available. If the client does not discover project
skills, give the session this runbook directly. Git access, endpoint network
access and preview permissions are configured per environment.

Luna can use steps 1–4 on a discovery schedule and deliver one tagged record per
endpoint for the research session. Give Luna this runbook or read access to the
branch. The research session owns steps 5–7. Running the full workflow from a
scheduled agent requires an execution environment with the checkout, authorized
Git and preview access, and the preview approval workflow. Keep
service credentials in the execution environment's secret bindings.

## Governing preview approval policy

Approve a technically verified exact endpoint when it provides usable facts
for original, attributed reporting and no specific applicable restriction
prevents the intended use. Explicit permission, no published or applicable
policy, ambiguity, and silence about automation, commercial use or AI-assisted
reporting all qualify. Record the actual policy finding, evidence URLs and
review date. Preserve evidence hyperlinks and publisher credit.

Exclude applicable prohibitions, required payments, unavailable credentials,
access blocks and failed technical verification. Treat an HTTP success or a
list of parsed headlines as access evidence. Verify a usable fact with its
canonical evidence as part of technical verification. Reuse prior evidence
when it establishes those conditions. Reassess older holds and rejections
under this rule. Revoke approval if a subsequent review finds an applicable
restriction and retain the decision history.

Apply this policy to all runners, including Luna. Preview approval is
independent of production eligibility. An approved endpoint with expired
facts stays selectable when otherwise eligible. Facts ready requires a
current verified fact and confirmation through the picker and worker.
