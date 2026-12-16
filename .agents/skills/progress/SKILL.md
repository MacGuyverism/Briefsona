---
name: progress
description: Generate concise, visual, read-only project progress reports, checklists, roadmaps, blockers, testing status, outstanding discussions, changes, and next steps. Use when asked for project progress or invoked as $progress or /progress.
---

# Project Progress

## Invocation

Accept `$progress` and `/progress` as equivalent textual invocations when received. Native command availability depends on the host. Arguments are case-insensitive; preserve project names in output. Default to the current project. From any subdirectory of a Git checkout, identify the project root with `git rev-parse --show-toplevel` and inspect project-wide evidence from that root. Use the current checkout and branch as the starting point for identity, not as the boundary of a project-wide report. Report the current checkout separately from current project work. Identify the branch or revision in the evidence. If project-wide evidence lives on the default branch or in a deployment, inspect available evidence without switching branches or fetching code into the checkout. Clearly label which findings apply to the current branch, the default branch, or a deployed release. If Git is unavailable, use the reported workspace root and be explicit about what could not be verified. Resolve named projects using available workspace and repository context. Ask only when project identity is ambiguous. Combine compatible arguments, such as `Briefsona roadmap` or `phase full`.

| Argument | Output |
|---|---|
| none | Concise visual project status |
| `?` or `help` | This command reference only |
| `full` | Detailed report with evidence |
| `phase` | Current development phase only |
| `roadmap` | Chronological development roadmap |
| `blockers` | Problems, dependencies and blockers |
| `changes` | Changes since previous available report |
| `discussion` | Outstanding discussions and decisions |
| `testing` | Testing and verification status |
| `next` | Prioritized next steps |
| `[project]` | Report on a named project |

Help takes precedence and requires no investigation. If an argument cannot be resolved as a project or supported modifier, display help. `full` expands the selected report; multiple section modifiers include their respective sections.

## Evidence collection

Inspect available project documentation, plans, conversation context, issues, pull requests, source files, Git history, working-tree status, build records, test results and deployment evidence as relevant. Prefer current authoritative evidence. Use read-only inspection; do not run builds or tests that could modify state. Never expose secrets. Distinguish local changes, committed changes, merged code, deployed code and verified runtime behavior. A commit or approved design alone does not establish working functionality. Identify stale, contradictory or unavailable evidence. Cite repository paths, commit IDs, issue links or test records where useful. Do not claim to have inspected unavailable sources.

## Required project-wide freshness check

Before assigning a current phase, check the default branch, active development and research branch heads, recent pull requests or release records, and the latest permitted preview/production evidence. Recent project-session updates are useful leads if the host can access them; corroborate with GitHub or the running service when possible, and label anything reported by a session rather than independently checked. Compare dated evidence. Prefer a current preview/production readback for live state, branch or PR evidence for implementation, and the latest approved design record for planned work. Never substitute an empty issue list or an unchanged default branch for these checks. Verify practical access and do not read unrelated conversations or secrets.

If your checkout is a stale branch, or if it gained only the skill file, do not infer the project phase from that checkout. Inspect authoritative branches remotely using authorized GitHub access (or existing local refs and read-only remote reference queries); do not switch branches, update checkout refs, or ask the user to merge anything. If you cannot read active work or deployment evidence, label the report **limited to this checkout** and list the missing sources near the top. Never present historical work as current, use “unknown” for release versions you cannot establish, and do not count the progress skill itself as a project milestone.

### Briefsona evidence routing

For `MacGuyverism/chatgpt-radio` (Briefsona), a report based only on the backend history on `main` is incomplete. Check the current head and recent work on `feature/phase4-production-foundation` for Phase 4, and search for newer Phase 4 or Phase 5 implementation branches and PRs. For source research check `research/source-catalog` and its `research/source-catalog/research-progress.md`. For what the preview app can actually use, verify the active catalog and runtime results in Supabase preview `phase4-milestone2` and the relevant Render preview or worker when accessible. Keep preview separate from production, GitHub catalog totals separate from selectable sources or usable facts, and API evidence separate from an Android device check. For current phase/design, check the newest available Phase 4 design and Phase 5 planning records; distinguish design-only work, local changes, committed changes, and released software. If a shared project session is accessible, check the recent Briefsona main and Phase 4 source-research updates rather than treating the date in older backend notes as current. Those sessions are not required to run the skill.

## Status legend

- 🟢 Completed and verified: acceptance criteria supported by evidence.
- 🔵 In progress: active work supported by evidence.
- 🟡 Discussion: unresolved proposal, decision or design question.
- 🟠 Implemented, awaiting testing: implementation exists but verification is incomplete.
- 🔴 Blocked or broken: known failure or dependency prevents progress.
- ⚪ Planned: approved or recorded future work not started.
- ⏸️ Deferred: explicitly postponed work.
- ❔ Unknown: insufficient evidence to classify.

Use one primary status per task; add a short qualifier if needed. Do not infer active work solely from an old commit. Distinguish approved planning deliverables from completed software features.

## Default report

1. Header: project, report date, current version and phase when known. Distinguish released version from target version.
2. Status checklist: group concise tasks by status; omit empty groups. Use `[x]` only for verified completed tasks, `[ ]` for other tasks. Keep entries short.
3. Roadmap: chronological phases or milestones, each with a status indicator; highlight the current phase. Mark provisional sequencing explicitly.
4. Next steps: up to three prioritized actionable recommendations, with dependencies where relevant.
5. Outstanding decisions and blockers: concise unresolved questions, scope changes and dependencies.
6. Evidence and limitations: brief source references and missing verification.

Use Markdown headings, checklists and compact tables where helpful. Prefer readable text and emoji over host-specific widgets. Include a progress bar only if the task inventory and denominator are known; label it as verified tasks out of total scoped tasks, not estimated effort. Never invent completion percentages, versions, deadlines or phase names.

## Specialized reports

- `full`: expand task-level details, acceptance criteria, evidence, dependencies and known gaps.
- `phase`: limit the report to the current phase, its objectives, status and exit criteria.
- `roadmap`: show completed, current and future milestones in order, including dependencies and deferred scope.
- `blockers`: show blocker, impact, dependency and suggested resolution; identify unknowns.
- `changes`: compare against the previous available report, identify its date or revision, and list additions, completions, regressions and status changes. If no baseline exists, say so; do not substitute an unlabeled Git comparison.
- `discussion`: list unresolved decisions, options and scope implications; distinguish proposals from approvals.
- `testing`: separate implemented, build-verified, test-verified and runtime-verified work; include failed or missing checks and their evidence.
- `next`: show up to three priorities, prerequisites and expected outcomes.

## Safety and scope

This is a reporting skill, not an implementation skill. Never edit files, create commits, merge branches, deploy, install packages, change project plans, trigger builds, or initiate development. Do not save report snapshots unless explicitly requested. Flag scope expansion and contradictions without silently resolving them. Keep default reports concise and easy to scan. Do not imply access to other projects or prior reports that the current environment cannot provide.
