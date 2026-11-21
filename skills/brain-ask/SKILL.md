---
name: brain-ask
description: Answers questions using the second brain (Obsidian vault at ~/SecondBrain) as the primary source, cites wiki pages, saves the answer to outputs/ and offers to file it back into the wiki so knowledge compounds. Use when the user asks "what do I know about...", "search my brain/wiki/vault", "did I solve this before?", "qué sé de...", "busca en mi cerebro", "ya resolví esto antes?", or invokes /brain-ask.
---

# Ask: query the wiki

Vault: `~/SecondBrain`

Files written to the vault are in English. The chat reply follows the user's language.

## Workflow

1. Read the vault's `CLAUDE.md`.
2. Search with `vault_search` (MCP `vault-search`; load it with ToolSearch if deferred), scope `wiki`, then `raw` / `sessions` / `outputs` when the wiki is not enough. Query with the key terms in English and Spanish and any literal error text. Use `wiki/_index.md` as a map only when search does not answer or the server is down; use Grep only for exhaustive exact-text matches or when the server is down.
3. Read the best sections with `vault_read` and follow the `[[links]]` that add value (`vault_neighbors` lists them). Go to `raw/processed/` only when a detail needs verifying.
   Real company values (who holds a role, what a placeholder means) are in `private/` (local only). Pages whose
   `org` differs from the active org in `private/company.md` are examples from another employer: say so.
3b. If the wiki does not cover it, search the reference library `_docs/` (official PowerShell, Python, Power Apps and Microsoft AI agents docs) with `vault_search` scope `docs`, in English terms. If that does not answer, check `wiki/references/` for the right collection and path, then Grep inside it (restrict with `glob`, e.g. `*.md`). Cite the doc file path. Label it "From the docs:".
4. Answer:
   - Cite pages with `[[Name]]`.
   - Weigh by confidence: say when a cited page is `confidence: low` or `review: true` (and why). For "what did I decide / what went wrong / how do I like X" questions, look for `> [!decision]`, `> [!error]` and `> [!preference]` callouts first.
   - Clearly separate what the wiki says from what you add from general knowledge (label it "Outside the wiki:").
   - If neither the wiki nor `_docs/` has the answer, say so plainly and suggest what material to drop into `raw/` to cover it.
   - If a doc-based answer is useful, offer to compile it into the wiki (note with the `_docs/...` path in `sources`).
5. If the answer is substantial or reusable, save it to `outputs/YYYY-MM-DD - <short question>.md` (frontmatter `type: output`, `question`, `pages_used`).
6. Ask whether to file it into the wiki. If yes: merge it into the relevant concept/solution pages (do not copy the whole output), update `_index.md` and `_log.md`.

## Output formats

Markdown by default. When asked or when it fits better: comparison table, timeline, Marp slides (`marp: true` in frontmatter) or Mermaid diagram, always as a file in `outputs/` viewable in Obsidian.
