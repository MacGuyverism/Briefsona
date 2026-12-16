---
name: addsource
description: Onboard a publisher, endpoint, or topic into Briefsona's reporting catalog and verify picker and worker readiness in hosted preview. Use when the user invokes $addsource with a name, URL, or topic, or asks to add a Briefsona reporting source.
---

Accept `$addsource [publisher, exact URL, or topic and region]`. Brackets are
optional. If no target is given and the conversation supplies none, ask for one.

Read the repository-root `SOURCE_ONBOARDING.md` and follow its workflow.
Use the current `research/source-catalog` branch. Treat requests as end-to-end
onboarding unless the user asks for discovery or review only. Continue eligible
endpoints when another is blocked. Use preview by default and report the furthest
verified stage for each endpoint, with evidence and any remaining verification. Apply the standing preview approval policy automatically.
