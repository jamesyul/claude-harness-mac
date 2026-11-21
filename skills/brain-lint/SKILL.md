---
name: brain-lint
description: Health check of the second brain (Obsidian vault at ~/SecondBrain). Finds orphan pages, broken links, duplicates, contradictions, outdated info, concepts without a page, pages without sources, missing confidence/review fields, stale pages and one-sided problem-solution links; regenerates the review queue; applies safe fixes and proposes the rest. Use when the user says "lint", "check the wiki", "clean up the brain", "vault health", "revisa el wiki", "limpia el cerebro", or invokes /brain-lint.
---

# Lint: wiki health

Vault: `~/SecondBrain`

All vault content is in English; also flag any page written in another language.

Scope: `wiki/` only. Ignore `_docs/` (read-only reference library), except to check that each collection still has its page in `wiki/references/`.

## Checks

1. **Broken links**: `[[X]]` with no page `X` (nor alias).
2. **Orphans**: `wiki/` pages with no inbound link other than `_index` / `_log`, or missing from `_index.md`. Adding a link from an obvious concept hub (Subtopics or References section) is a safe fix. Hub pages and `_docs` reference pages are exempt from the concept-link rule.
3. **Duplicates**: pages about the same topic under different names.
4. **Contradictions**: incompatible claims across pages, inside one page, or between a page and its source (versions, cmdlets, behaviors, counts) → `review: true`, `review_reason: "contradiction: <short>"`.
5. **Outdated**: deprecated cmdlets or modules (e.g. SharePointPnPPowerShellOnline vs PnP.PowerShell), solutions with a very old `updated` date in fast-moving topics. Use web search when available to confirm.
6. **Gaps**: concepts mentioned across several pages without a page of their own.
7. **No sources**: pages with `sources: []`.
8. **Frontmatter**: missing mandatory fields (`type`, `tags`, `sources`, `created`, `updated`).
9. **Secrets**: unredacted passwords, tokens or secrets.
10. **Language**: content not in English (ignore verbatim code, config, quoted source text and aliases).
11. **Size**: topics with ~40+ pages → propose a subfolder.
12. **Quality fields**: pages missing `confidence`, `last_verified` or `review`. Backfill: `confidence: high` only if the page's claims are taken directly from the user's own files or the user confirmed the page's main content (a confirmation of a single section does not raise the page); mixed sources or synthesis across sources → `medium`; `low` + `review: true` if the page contains inferences marked "likely", "possibly", "to verify", "unverified" as its main claim. `last_verified` = the page's `updated` date. See "Knowledge quality" in the vault's `CLAUDE.md`.
13. **Stale**: `last_verified` older than 180 days (Power Platform, Microsoft 365, SharePoint Online, PnP, AI agents) or 365 days (other topics) → `review: true`, `review_reason: "stale"`.
14. **Problem ↔ solution backlinks**: every `[[X]]` in a solution's `solves` must have that solution in X's `solutions`, and vice versa; if a solution's Problem or Context explicitly names a ticket or project, add both sides; do not add empty `solves: []` / `solutions: []` placeholders; also solutions whose "Problem" matches a ticket or a "Recurring problems" entry without a link.
15. **Knowledge kinds**: decisions, errors and user preferences written as plain text that should be `> [!decision]`, `> [!error]` or `> [!preference]` callouts (propose, do not rewrite large blocks).
16. **Review queue**: regenerate `wiki/_review.md` from every page with `review: true`.
16b. **Automation candidates**: count each `task/<kind>` across wiki tags and `wiki/_task-log.md` rows (one case per ticket/page/row; a solution whose `projects` / `solves` page has the same kind is the same case; don't double-count a ticket that is also logged). Kinds with 3 or more cases → add or update their row in `wiki/_automation.md` (format below); keep `accepted` / `rejected` / `built` statuses the user set. Also flag pages missing a `task/` tag (tickets, solutions, projects) and tags not in `_task-kinds.md`.
17. **Wrong folder**: pages whose folder does not match their `type` or purpose (e.g. `references/` is only for `_docs` collections) → propose the move.
18. **Needs ingest**: `[[X]]` links from `wiki/` that resolve only to a file in `raw/` → list as "needs ingest" (not broken).
18b. **Privacy**: (a) people's names from `private/people.json` in `wiki/` or `outputs/` → propose the role
    instead (the filter hides them on GitHub, but pages should hold patterns); (b) company pages without `org`;
    (c) personal-life content anywhere in the vault → propose removal; (d) run
    `python -I .tools/tenant_filter.py legend --map private/tenant-map.json wiki/_placeholders.md` and list the
    placeholders without meaning as questions for the user; (e) `private/tenant-map.json` missing → warn (commits
    are blocked).
19. **System README**: compare the vault's `README.md` with the live setup: agents (`~/.claude/agents/*.md`), skills (`~/.claude/skills/*/`), hooks (`~/.claude/settings.json`), `.gitignore` and the backup/secret-scan scripts. List what is missing, extra or outdated. Never add credential locations or secret values to it.

## Actions

- **Apply without asking** (safe): add to `_index.md`, fix links with an obvious target, complete frontmatter (including quality-field backfill and stale flags), add the missing side of problem ↔ solution links, regenerate `_review.md`, redact secrets.
- **Propose and wait for approval**: merge duplicates, resolve contradictions, delete or move pages, create subfolders, translate pages.

## `wiki/_review.md` format

```
---
type: review
updated: YYYY-MM-DD
---

# Review queue

Pages that need the user's check. Resolve by confirming or correcting the page, then set `review: false`.

| Page | Confidence | Reason | Since |
|---|---|---|---|
| [[Page]] | low | to verify: <claim> | YYYY-MM-DD |
```
`Since` = date the page was first flagged (keep it on later lints). Quality fields go right after `updated:`; `solves` / `solutions` right after `concepts:`.
If no page has `review: true`, keep the table header and add `_No pages with review: true (lint YYYY-MM-DD)._`
Under the `_index.md` title keep a line `Maintenance: [[_log]] · [[_review]]` (add it if missing).

## `wiki/_automation.md` format

```
---
type: automation
updated: YYYY-MM-DD
---

# Automation candidates

Task kinds done 3 or more times. Proposed automation is only a suggestion; the user decides.

| Kind | Cases | Examples | Proposed automation | Built by | Status |
|---|---|---|---|---|---|
| task/create-view | 3 | [[...]], [[...]], [[...]] | PnP script that creates views from a config | sharepoint-ps | proposed |
```
Below the table, list kinds with 2 cases as "Watch list". `Built by` values: `sharepoint-ps`, `power-automate`, `agent-builder`, `web-dev`, `main session (skill)`. A `rejected` row keeps `(rejected at N)`; propose it again only at 2N cases.
The `_index.md` Maintenance line is `Maintenance: [[_log]] · [[_review]] · [[_automation]] · [[_task-kinds]] · [[_task-log]] · [[_harness-log]]`.

## Report

Save to `outputs/YYYY-MM-DD - Lint.md`:
- Summary (page count, issues by type).
- Fixes applied.
- Pending decisions.
- 3-5 suggestions: candidate new pages, interesting connections, questions worth asking the wiki.

Append an entry to `wiki/_log.md`. Reply to the user with the short summary and a link to the report.
