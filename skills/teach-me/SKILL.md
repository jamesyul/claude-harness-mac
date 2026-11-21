---
name: teach-me
description: Teaches the user how one of their own things works - a Power Automate flow, a SharePoint site or library, a Copilot or Claude Code agent, a script, a web project or a part of the harness - in layers, technically detailed, with diagrams and exact locations (paths, URLs, action names, file:line). Answers in the chat and also publishes one private HTML page with the full explanation. Use only when the user asks to learn or be taught something ("enséñame", "quiero aprender", "explícame a fondo cómo funciona", "teach me", "walk me through") about a named flow, site, agent, script or project. Not for quick questions or for building or fixing things. Read-only; never changes what it explains.
---

# teach-me

Runs in the main session (teaching is a conversation; subagents cannot talk to the user). Read-only towards the thing being taught.

## 1. Pin the target
- Name the target and its kind: flow, site/library, agent, script, web project, harness part.
- If two targets fit, ask one `AskUserQuestion` (options + "Other"). Otherwise proceed.

## 2. Gather facts (never invent)
1. Second brain first: `vault_search` (scope `wiki`, then `raw` / `sessions` / `outputs`), then `vault_read` of the best sections. Note each page's `last_verified`.
2. Real sources, read-only:
   - Flow: the export (`definition.json`); facts with `node ~/.claude/skills/flow-analysis/scripts/analyze-flow.js <definition.json> waits|vars|dupes`.
   - Script / agent / skill / web project: the files themselves (Glob, Grep, Read).
   - SharePoint: only {{tenant:site-1}} or a site the user pasted in this chat (global rules); Claude in Chrome may open any page to look.
3. Official docs (microsoft-learn MCP, context7) for how a connector, cmdlet or API behaves.
4. Mark anything not confirmed as `not verified` with what would confirm it.

## 3. Explain in layers
Chat, in castellano, technical terms verbatim:
- **L1 Overview** (5-8 lines): purpose, who uses it, how it starts (trigger, command, URL), what it produces.
- **L2 Map**: components and how they connect; one diagram link; list of L3 parts by number.
- Stop and offer: "¿Qué parte profundizo? (1..n, o todo)". Go deeper only on request.

**L3 Part deep-dive** (on request, one part at a time):
- What it does and why it exists.
- How: actions with their exact names, expressions, cmdlets, config keys, inputs and outputs.
- Where: `file:line`, action name, site/library URL, environment, list/column names.
- Gotchas: known errors and fixes from the vault (`[[Page]]`).

**Detail checklist by kind** (cover every item that applies; if a fact is not in a source, write `not verified` and how to check it, never guess):
- **Flow:** environment (name, URL, ID) and solution + version, checked with read-only `pac solution list` on allowed environments; click path to open it (make.powerautomate.com, environment picker, Solutions, solution, flow, Edit); run history location; trigger settings (polling interval, splitOn, trigger conditions, concurrency). Per action: exact name, connector and operation, connection reference and the account behind it, key inputs, which later actions use its outputs, `runAfter`, why it exists. Per variable: initial value, where it is set, where it is read, what it is for. Expressions explained piece by piece. Error handling: what happens when each risky action fails. Say "no variables" or "no error handling" plainly when there are none.
- **SharePoint site / library:** URL, lists and libraries with URL name vs display title, permission groups and levels with their ids, unique-permission items, click path (Site settings, Library settings, Advanced permissions), related flows and scripts.
- **Agent (Copilot Studio / declarative / Claude Code):** platform and environment, where to edit it, instructions, topics or skills, knowledge sources, actions or tools and their connections, who can use it.
- **Script:** PowerShell version and modules, parameters with defaults, each step and the cmdlet or REST call, what it changes, how to run it (exact command), where logs go.
- Mark each purpose ("para qué") as `documented` (wiki, README, brief) or `inferred` (read from the code).

**L4 Where to find everything**: a table of locations (source files, environments, sites, docs, wiki pages, owner by role).

End each part with 2-3 short check questions; give the answers only after the user tries.

## 4. HTML page (always)
- Load `artifact-design` first; draw the map as inline SVG in the page, coloured with the page's theme tokens (`artifact-diagramming` for big diagrams). Use `archify` only when the user wants a separate, explorable diagram file.
- One page per target with all four layers: L1 and L2 open, each L3 part as a collapsible section, L4 table, the sources list.
- Save at `~/Documents\Learn\<target-slug>.html` and publish with the Artifact tool (private). When the user asks to deepen a part, update the same file and republish to the same URL.
- No secrets, tokens, MCP URLs or passwords; people as roles, not names.

## 5. Sources and follow-up
- Cite each non-obvious fact: `[[Page]]` (with `last_verified`), `_docs` path, file path or web URL. Say which lookup level answered.
- If the work found facts the wiki lacks or contradicts, offer `/brain-save` (do not write the vault without the user's yes).
