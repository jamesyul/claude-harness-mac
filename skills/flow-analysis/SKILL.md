---
name: flow-analysis
description: Read-only method to analyse an existing Power Automate cloud flow before redesigning it or moving it into a Power Platform solution - finds unused and duplicated variables, Condition+Set blocks that collapse into one if() expression, identical blocks that should be child flows, branches that cannot be child flows (120 s response rule), missing Try/Catch, stale ETags and hard-coded values. Use when the user asks to analyse, optimise, simplify, clean up or "pasar a solución" an existing flow ("analiza este flujo", "optimiza el flujo", "qué sobra en este flujo", "se puede meter en un flujo hijo", "variables que no se usan"). Used by the power-automate agent and the main session. Reads flow exports only; never changes flows.
---

# flow-analysis

Analyses a flow export (`definition.json`) and returns concrete, verified proposals. It never edits or imports a flow; building the result goes through the normal sandbox-first build (power-automate agent, {{tenant:dv-name-101}}).

## Input
- A flow definition: `definition.json` from an export package, or `properties.definition` of a solution flow. If only a .zip is given, extract it to its own empty folder first.
- Context of the site/libraries the flow touches (wiki page of the flow, live schema notes) when available.

## Script
`node ~/.claude/skills/flow-analysis/scripts/analyze-flow.js <definition.json> [vars|sets|dupes|waits|all]`
- `vars`: every variable with reads (outside its own Initialize) and sets; `NEVER READ` marks dead ones.
- `sets`: where each Set/Append happens (root, inside which Condition/Switch/loop) and the init value.
- `dupes`: containers whose inner actions are identical after removing name suffixes (child-flow candidates).
- `waits`: approvals, Do until and Delay with their limits (cannot sit inside a child flow that must respond).
For anything else, write a small Node script in the scratchpad that walks `actions`, `else.actions`, `cases.*.actions` and `default.actions`. Always count real references (`variables('X')`, `outputs('Y')`, `body('Y')`, `items('Y')`, `result('Y')`) before claiming something is unused, and check every export you have, not only one.

## Checklist (answer each with evidence: action names, counts)
1. **Initial checks** - early actions (get properties, delays, guards) belong in a `Scope` with a Catch: runAfter Failed/TimedOut, `Filter array` over `result('<Scope>')` where status equals Failed, email with `replace(first(body('Filter_array_...'))?['name'], '_', ' ')`, `Terminate | Failed`. Prefer a trigger condition over a first-run Condition when the check only needs trigger data.
2. **Dead variables** - 0 reads → delete the Initialize, and the For each/Append that only fills it. Re-point any runAfter that targeted a deleted action.
3. **Duplicated variables** - several variables from the same source (person `NAME`/`EMAIL`/`OBJECT` from one Person field; two route variables answering the same question). Keep one form; `variables('X OBJECT')?['DisplayName']` equals `X NAME` when both come from the same field and neither is Set later. Prefer the form the actions already use (fewest edits).
4. **if() pattern** - Initialize (often empty) + Condition/Switch + Set → one Initialize or one Set with `if()`. Also Initialize empty + Compose + Set → Initialize with the Compose expression. Watch for branch inconsistencies (e.g. a missing space in one branch).
5. **One variable for paths** - build URIs from one variable with `empty()`: `if(empty(variables('Folder')), 'GetList(''/sites/x/Lib'')', concat('GetFolderByServerRelativeUrl(''/sites/x/Lib', variables('Folder'), ''')/ListItemAllFields'))`. Check every consumer (Create file `folderPath`, REST URIs) still gets a valid path; store folders without a trailing slash.
6. **Child flows** - candidates are blocks repeated 2+ times (use `dupes`) that need few inputs. Rules (Microsoft Learn "Create child flows", "Use asynchronous responses"):
   - Trigger `Manually trigger a flow`; inputs are typed (Text, Number, Yes/No...); the parent fills them in `Run a Child Flow`; the child cannot see parent variables (`variables()` becomes `triggerBody()?['<input>']`).
   - The child must answer with `Respond to a PowerApp or flow` within **120 s**, or the parent call fails. Asynchronous response exists only on the premium HTTP `Response` action (not zero-cost).
   - Therefore approvals (`Start and wait for an approval`), DocuSign/`Do until` polling and long `Delay` cannot be inside a responding child. Only the parts after the wait can move out.
   - Embedded connections (Run only users → Use this connection); parent and child created in the same solution.
   - Put Try/Catch inside the child and respond OK/Failed from both paths.
   - A block used once with many inputs is better as a `Scope`.
7. **Error exits** - runAfter Failed/TimedOut/Skipped chains that only differ in a reason text, recipients and body → one child with a `Reason` (Text, optional drop-down) input; one call per exit. If Try/Catch is added inside branches, a Catch that ends well hides the failure from runAfter Failed exits: call the exit child from that Catch, or end it with Terminate Failed.
8. **ETag** - `Set content approval status` needs a fresh ETag; Submit changes it. Read `Get file metadata` again before Approve.
9. **Consistency** - same item id from one source; no hard-coded emails/URLs/IDs that fit an environment variable; connection references in solutions; standard connectors only when the zero-cost rule applies.

## Output
- Answer per block: what exists today (action names, counts), proposal, actions saved, what must be re-pointed, risks.
- Exact expressions and URIs ready to paste.
- A "verify in sandbox" list (test cases per branch) and the open questions.
- Optionally a diagram: `Downloads\doccon-flow-diagram\render-flow.js <definition.json> <out.svg>` and `tools\svg-to-png.js` (draws any definition, also a hand-built mock-up of a proposed child flow).
- Save findings to the second brain (`raw/`) through the main session.

## Worked example
DOCCON Approval Signature & Release flow, 2026-11-12: second brain raw note "2026-11-12 - DOCCON flow redesign analysis for a solution (variables, if patterns, child flows)" (wiki page [[DOCCON Approval Signature and Release Flow]] after ingest). 18 dead variables, 11 identical restore Scopes → child `Restore Permissions`, 3 error exits → child `Exit With Error`, Reject/Default → `Close Without Release`, Send to Sign and 2nd Level stay in the parent (waits).
