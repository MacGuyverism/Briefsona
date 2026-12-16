# Automated fact gathering for original Briefsona reporting

Briefsona's question is whether it can use an exact source route to gather facts for an independently written story, not whether it can reprint the source. In the U.S., [copyright does not protect facts](https://www.copyright.gov/help/faq/faq-protect.html), but it can protect the wording, selection or arrangement. Using facts is not permission to ignore access terms, paywalls, automated-use limits, AI processing restrictions, privacy or other restrictions.

- **Available** in [the endpoint list](../exports/fact-gathering.csv) means the exact endpoint and fact scope were reviewed. A source may have one available route and other routes that cannot be used. A narrow fact-workflow review can clear a route without changing the broader catalog classification. For instance, Rhode Island's public meeting RSS supplies facts about meetings, not blanket rights to scrape or reuse agendas.
- **Editorial only** means no automated fact collection or cross-checking from the listed route. A human may follow a public lead when allowed; Briefsona can then use a permitted primary record that independently substantiates the facts. Crediting another publisher does not verify details it never reported.
- **Reference corpus only** separates reviewed one-time or offline scripture inputs from recurring news research. **Review required** and **needs verification** mean do not automate yet.
- Gather the minimum necessary facts, retain provenance and required source credit, default to no persistent raw article or feed cache, and honor endpoint retention and rate conditions. Enforce tighter response headers and the documented access method. A zero raw-content limit means ephemeral parsing only. Do not download linked pages unless independently reviewed. Verify freshness and properly attribute allegations and uncertain facts. Don't rewrite an article sentence by sentence or reuse prose, distinctive headlines, audio, images, third-party assets or restricted material. Multiple feeds relaying one statement are not independent sources.
- The availability marker is not a production allowlist. Existing licensing classifications and scripture-reading rights are separate.

See [all source-level statuses](../exports/source-workflow-status.csv) and [licensing evidence](../exports/licensing_evidence.csv). The fact_gathering_reviews table keeps endpoint-level decisions, and the fact_gathering_endpoints view applies current catalog checks.

## Exact-URL decision register

The [complete decision register](../exports/endpoint-reporting-decisions.csv) is the decision layer, including all restricted and unresolved endpoints, their latest catalog assessment date, and the last actual policy-review date where recorded. An absent, unclear or non-applicable site-wide or route-specific grant is not permission. A dated scope review identifies both the applicable publisher/host policy and the exact route evidence, the individual fields allowed from that URL, access limits, credit, and the corroboration rule. If newer conflicting evidence arrives, the route returns to review rather than inheriting an earlier approval. Review the stated limitations and official policy links again before deploying. The record distinguishes source verification, rights, and whether each claim has actually been corroborated; it does not pre-confirm future claims.

For approved facts-only routes, raw bytes may be parsed only in memory. Only allowed factual fields go to the AI; no article or feed payloads, no persistent raw cache and no model training or vendor reuse. Do not turn a copyright grant into an automation grant. Scripture text routes remain separately classified; a factual verse reference does not permit reading the verse text from that endpoint.

Resolve an entered URL using the normalized exact endpoint only. Review unknown paths, query variants and redirects separately; never retrieve an unknown URL just because it shares a hostname with a known source. This catalog behavior is testable offline and is not yet a production app change.

## Hosted preview approval

The [governing preview policy](../../../SOURCE_ONBOARDING.md#governing-preview-approval-policy) applies to every runner. The existing production decision register records production eligibility and publisher evidence. The preview review table records exact-route decisions and technical evidence separately. Missing or ambiguous permission alone does not prevent preview approval.
