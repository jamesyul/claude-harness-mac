---
name: brain-ingest
description: Compiles raw material from the second brain (Obsidian vault at ~/SecondBrain) into the wiki. Reads raw/, summarizes, creates or updates concept, solution and ticket pages, links them, updates _index.md and _log.md, and moves processed files to raw/processed/. Use when the user says "ingest", "process raw", "compile the wiki", "update the brain", "procesa raw", "compila el wiki", "actualiza el cerebro", or invokes /brain-ingest.
---

# Ingest: raw → wiki

Vault: `~/SecondBrain`

All wiki content is written in English, even if the source is in another language.

## Before starting

1. Read the vault's `CLAUDE.md`: it holds the organization, format, sensitive-data and privacy rules. They are mandatory.
2. Read `wiki/_index.md` to know which pages exist.
3. List pending files in `raw/` (exclude `raw/assets/` and `raw/processed/`). If there is nothing, say so and stop.
4. If there are more than ~10 files, report the count and process in batches.

## For each file in raw/

1. Read it fully (plus any images in `raw/assets/` it references, if they add value).
2. Classify its content: concept(s), project(s) (ongoing implementation), solution(s), ticket(s), or general reference. Inside each, classify statements: facts (plain text), decisions (`> [!decision]`), errors / failed attempts (`> [!error]`), user preferences and conventions (`> [!preference]`). See "Knowledge quality" in the vault's `CLAUDE.md`.
3. For each item:
   - **Duplicate check first**: search names, `aliases`, synonyms and Grep key terms in `wiki/`. If a page covers the same topic (even under another name), update it instead of creating a new one; if unsure whether two topics are the same, ask the user before creating.
   - Exists → update it: add new information, sources, links; bump `updated`. Never delete prior information unless contradicted; on contradiction, keep both versions, flag with `> [!warning] Contradiction`, set `review: true` with `review_reason: "contradiction: <short>"` and tell the user.
   - Does not exist → create it from the matching template in `_templates/`.
   - **Quality fields**: set `confidence` (high = claims taken directly from the user's own files, verified, or confirmed by the user; medium = docs, Claude's analysis or mixed sources; low = inference), `last_verified` (today when the content comes from a source read now), and `review: true` + `review_reason` when confidence is low or a claim is unverified. Mark single unverified claims with `(unverified)`.
   - **Problem ↔ solution**: a solution lists what it fixes in `solves`; the ticket/project it fixes lists it in `solutions`. Write both sides.
   - **Errors** (`Error -` raw notes, `ERROR RECORD` blocks, or any error with its fix): follow "Error memory" in the vault's `CLAUDE.md`. Grep `wiki/solutions/` for the literal `error` text first; if a page has the same error, add a row to `## Occurrences`, new `## Failed attempts`, and new `projects`/`tools` instead of creating a page. Otherwise create it from `_templates/solution.md` with every field (`error`, `date_seen`, `environment`, `tools`, `projects`). Not solved or fix unverified → `status: open` (or `proposed`), `review: true`, `review_reason: "not solved"` / `"fix not verified"`. Field rules (empty `error`/`date_seen` for non-error solutions, `environment` format, `projects` wikilinks only, `solves` on repeats) are in "Error memory" in the vault's `CLAUDE.md`.
   - **Task kind**: add `task/<kind>` tags from `wiki/_task-kinds.md` to tickets, solutions and projects (what work was done). If no kind fits, propose a new one to the user in the summary; do not add it to the list yourself.
   - **Privacy**: people as roles, never names; `org: <id>` (from `private/company.md`) on company pages (projects,
     flows, sites, tickets), none on general patterns; personal-life content is skipped. Ticket pages hold the
     pattern; the raw ticket (with the requester) stays in `raw/` (local only).
   - **Related notes**: link the pages the item really relates to (same flow, site, library, list, concept, past ticket); add the reverse link on the other page when it is a hub or a direct counterpart.
4. Update the hub pages of affected concepts (Subtopics / Related solutions / Recurring problems sections).
5. Redact secrets (passwords, tokens, client secrets) as `[REDACTED]` and warn the user.
6. Move the file to `raw/processed/` and list it in `sources` as a wikilink `"[[<file name without .md>]]"` (not a path), so the graph links source and page.

## Session notes (`sessions/`, chatmem)

After `raw/` (or when `raw/` is empty), process the session notes with `ingested: false` in their frontmatter, oldest first. Skip the note of the current chat. Same batching rule as `raw/`.

1. Read the note. Keep only what is durable and not already in the wiki: decisions, errors with their fix, verified facts about the user's systems, conventions. Skip chit-chat, plans that were dropped, and anything the wiki already says (check first, as for `raw/`).
2. Write it into the wiki with the same rules as a `raw/` item. A note that is the only source of a statement goes in `sources` as `"[[<note name without .md>]]"`. Open items from the note are not facts: leave them out.
3. Edit only the note's frontmatter (never its body; chatmem owns it): set `ingested: true` and add `ingested_into: ["[[Page]]", ...]` with every page you created or updated from it, or `ingested_into: []` when nothing was worth keeping. Do not move the note.
4. chatmem keeps `ingested_into` when it re-renders a note; if the chat later gets new content it sets `ingested: false` again, so only the new part needs ingesting.

## When done

1. Update `wiki/_index.md`: every page with a link and a one-line summary, grouped by type.
2. Append an entry to `wiki/_log.md` with the date: files processed, pages created, pages updated, warnings.
3. If any page got `review: true`, add it to `wiki/_review.md` (same format lint uses).
4. Reply to the user with a short summary: created, updated, contradictions or doubts, pages marked for review, and 1-3 interesting connections or questions spotted.

## Rules

- Never invent: everything written to the wiki must come from the material or be explicitly marked as inference.
- Scripts and commands are copied verbatim, never paraphrased.
- Folders = note type, never topic. Do not create new folders without approval.
