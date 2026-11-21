# Where each part of the document comes from

`F` = `flow-facts.json` / `flow-outline.txt` (from `scripts/extract_flow.py`), `W` = second brain (read-only), `L` = Microsoft Learn, `U` = the user (NEEDS INPUT).

| Part | Source | How |
|---|---|---|
| File name | F + U | `<DEPT>[_<SUBDEPT>]-<FlowNamePascalCase>_V<nn>_Details_<YYYYMMDD>`; DEPT/SUBDEPT from the flow name prefix (`DM_DOCCON`, `HR`) or W; FlowName = display name without prefix, PascalCase, no spaces, "&" allowed (`ApprovalSignature&ReleaseDoc`); V<nn> and date from U (default: V01, today) |
| Header Name | F | `displayName` exactly |
| Header Rev / Release Date | U | Rev `<nn>.0`; date DD/MM/YYYY (same as file name and revision row) |
| Header Type / Trigger | F | `triggers[0].flowType`, `headerTriggerPrefix` + `headerTriggerItalic` |
| Owner block | U (defaults in `department-defaults.md`) | always confirmed by the user |
| 1 Purpose | W + U | business goal from the flow page in `wiki/projects/`, confirmed by the user if the wiki has none |
| 2 Brief Description, 3 Brief Steps | F (+ W wording) | walk the action tree: trigger → gates → stages → branches → end |
| 4 Platforms | F | connectors in `connections` + Power Automate; Approvals, Teams (Flow bot) by operation |
| 5 Process Map | F | one sentence with the reason (branches, loops, routes) |
| 6 Detailed Description | F | per stage: trigger settings (splitOn, recurrence, conditions, concurrency), gates, variables, loops (`limit`), calls (`inputs.parameters`), branches (`branch`), failure paths (`failurePaths`, `scopes`, `failureAlertSubscribed`) |
| 7 Detailed Steps | F | one row per stage; action names from `actions[].name` |
| 8 Responsibilities | F + W + U | System/Service Account (connection accounts), business roles from recipients / approvers, IT Support |
| 9 Elements | F + W | site URL + library ID from `literals`; library names from W (`[[DOCCON]]` table of IDs); columns used in expressions; connections (`connections[]`: reference, connectionName, account); flowId, tenantId |
| 10 Relevant Actions | F | key actions (trigger, conditions, loops, HTTP/REST, approvals, notifications, terminates) |
| 11 Licences | F + L | connector tier on Microsoft Learn (standard / premium / custom); permissions needed by the connection account (L, e.g. Override Check-Out) |
| 12 Definitions | F + L | platform terms used by the flow + business terms from W |
| 13 Flows & Scripts Related | W + F | related flows/scripts from the wiki (flow pages, DOCCON / HR hubs) and shared libraries, lists or email subjects between exports |
| 14 Revision History | U | V01: initial release sentence; later: one row per version with the change |
| Annex A | F | verbatim `expression`, `inputs.parameters` (URIs, headers, bodies, To/Subject) |
| Annex B | F + W | configuration table (IDs, limits, literals), connection references, maintenance notes (W review notes, own analysis) |
| Annex C | F + W | plain-language behaviour: scope, rules, notifications, interaction with other flows (W) |
| Annex D | F | nodes from the action tree (catalogue in `style-guide.md`), `diagram.json` → `render_bpmn.py` |
| Annex E | W + U | only for an extra component (custom connector etc.) |

## Connection accounts

`definition.json` has only connection ids. Accounts come from the export package (`manifest.json` + `connectionsMap.json`, read by `extract_flow.py`) or from the wiki page `Power Automate Connections`. If neither has it: write "not included in the export (definition only)" only after the user confirms they do not know it; otherwise ask.

## Library names

Flows address libraries by GUID. Map GUID → name from the wiki (`DOCCON` page table) or from the action names; if unknown, ask.
