# Example snippets (form and phrasing only; facts belong to other flows)

Full documents: `assets/examples/`. Canonical = Approval Signature & Release Doc (A). Variants: Timed Auto Check In (T), Sync Name-Title (S), Monthly Release Email (M), Publish First Version (P), Send Bulk Envelope (B), Upload Doc Attached Email (U).

## Purpose
- A: "This flow automates the complete lifecycle of a controlled development document … It removes the manual handling of …, ensuring that …"
- T: "The purpose is to guarantee that no controlled document stays blocked …, while preserving the author's work as a minor (draft) version."
- P: "The flow is not part of the standard document lifecycle: it does not evaluate, route or approve documents on their merits …"

## Brief Description
- A: "Whenever a document in the Documents Development library is checked in with a Doc Number, the flow validates the item state, locks … and drives a two-stage approval …"
- A: "Depending on the combined decision the document follows one of four routes – … – plus a default Cancelled route."
- M: "There are no conditional branches, no approval stages and no error-handling paths: every action is chained to the previous one on the "Succeeded" status only."

## Brief Process Steps (step labels)
- A: "Trigger & Validation", "Permission Lockdown", "Capture & Ownership", "Check-In Approval (1st level)", "Branch - Send to Sign", "Branch - Cancelled (default)", "Error Handling"

## Platform & Tools
- A: "Microsoft Power Automate – Orchestration engine that runs the entire cloud flow, including the custom connector calls and the item-level permission management through the SharePoint REST API."
- A: "Microsoft Teams (Flow bot) – Direct chat notification to the assigned Document Formatting Responsible."

## Process Map
- A: "Given the complexity of the process (multi-stage approvals, conditional signature routing, …), the full process map is provided in Annex D – Flowchart."

## Detailed Description
- A: "The flow is event-driven. It subscribes to the SharePoint "When a file is created or modified (properties only)" trigger on the Documents Development library, with a trigger condition that ignores any item whose Doc Number is empty."
- A: "This gate prevents duplicate executions and re-trigger loops."
- A: "Send to Sign branch: role inheritance is broken again, …"
- S: "There is no error handling in the flow. No action declares a runAfter branch for the failed or skipped states, there is no Scope acting as a try/catch …"

## Detailed Process Steps (A)
- "First-Version Guard | Get file properties (1.0). If VersionNumber = 1 the run is terminated (Cancelled) so brand-new uploads are ignored."
- "Stabilisation Delay | Delay | 20 Sec, so that SharePoint has committed the check-in before the item is re-read."
- "Error Handling - Flow Failed | On failure of the main Switch: revert the item to In Progress, … and send the "Flow Failed" email …"

## Responsibilities (A)
- "System | Service Account | Runs the flow automatically; queries and updates SharePoint; manages item-level permissions through REST; …"
- "IT Support | Power Platform Admin | Monitors execution failures and connection errors (Power Automate / SharePoint / DocuSign custom connector); maintains the connections, …"

## Elements (A)
- "SharePoint Group - RE.GLB Document Control | Source of formatting-responsible options … | **Name**: … **REST**: _api/web/sitegroups/getbyname('…')/users"
- "DocuSign Account | Production account under which the envelopes are created and stored. | **accountId**: …"

## Relevant Actions (A)
- "Condition / Condition - Not Checked Out | Entry gates: skip the first version; require checked-in + content approval Pending + Flow Validation false."

## Licenses (A, B)
- "Mailbox-enabled M365 license. | Notification sender connection account."
- "DocuSign plan with API access enabled on the production account, plus an integration key (client ID) registered in DocuSign Admin."

## Definitions (A)
- "Flow Validation | Custom Yes/No column used as a re-entry guard so the flow does not re-trigger on its own edits."
- "Routing Order | DocuSign attribute that defines the signing sequence; …"

## Revision History
- A: "1.0 | … | Initial documented release of the Full Process flow (trigger, permission lockdown, two-level approval, …, publication to controlled libraries)."

## Annex A (A)
- Row "Send an HTTP request to SharePoint | Break Permission Inheritance" → "_api/web/lists/getByTitle('Documents Development')/items([ID])/breakroleinheritance(copyRoleAssignments=true, clearSubscopes=true)"
- Row with bullets: "• URI: … • Headers: X-HTTP-Method: MERGE, If-Match: * • Body: { … }"

## Annex B (A)
- Subheading "Permission levels (role definition IDs)" + table "Element / Purpose | ID / Value | Action(s) where applied": "**Lockdown group** The site security group whose Edit is stripped … | Principal ID = 10 | Send an HTTP request to SharePoint | …"
- Subheading "Configuration parameters & maintenance notes" + bullets: "Trigger recurrence: 1 minute; SplitOn …; concurrency runs = 10, maximum waiting runs = 100."

## Annex C (A)
- Bullet "Approval routing" + paragraphs: "The flow uses up to three sequential approvals, all raised through Microsoft Approvals."
- Bullet "Document status transitions", "Notifications", "Electronic signature (DocuSign)", "Restricted folder resolution".

## Annex D (A)
- Intro (italic, small): "BPMN schema for transcription into Bizagi. Lanes (pools) group the responsibilities; nodes are listed with their type, and the sequence flows define the connections and gateway conditions."
- "Codification Legend" table, key line "E=Event; G=Gateway; T=Task; C=Catch Event", "Nodes" table, "Sequence flows", "Figure 1: BPMN Diagram".

## Annex E (A)
- "Electronic signature is consumed through a custom connector built and published in the environment …, which exposes only the three DocuSign REST operations that the process needs. It was implemented in four phases." + table "# | Phase | Outcome" + "E.1 Phase 1 – …" sub-sections.
