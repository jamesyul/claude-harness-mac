# Flow document style guide

Source: the user's 7 finished documents in `assets/examples/`. **Canonical form = `DM_DOCCON-ApprovalSignature&ReleaseDoc_V01_Details_20260715.pdf`** (user decision 2026-09-29). The other 6 are variants for phrasing only. Copy the **form**, never the **facts**: the examples contain factual errors (e.g. `checkintype 0` called "major" in Timed Auto Check In; "Adobe Sign" in the DocuSign flow; contradictory folder-creation claims in Upload Doc).

## Global rules

- Language: English. Third person, present tense, impersonal ("The flow …", "The item is re-read …"). No "we", "you", "I". No marketing words.
- British spelling in prose (initialise, synchronised, behaviour, licence as a noun). Microsoft UI names stay verbatim (`Initialize variable`, `Apply to each`, `Licenses Needed` heading).
- Action names exactly as in the flow (`<Default action name> | <What it does>`), e.g. `Get file properties | Current State`.
- Literal values in double quotes ("Automatic check-in after 72 hours of inactivity"). Connector properties with braces as the connector shows them ({IsCheckedOut}, {Name}, {FullPath}). Internal column names raw (Doc_x0020_Number).
- Say explicitly what is absent: "No trigger condition and no concurrency control are configured", "no Scope", "no failure path", "the failure alert of the flow is disabled".
- Every fact comes from `flow-facts.json`, the wiki, Microsoft Learn or the user. Unknown → `[TO CONFIRM]` and ask; never guess.
- Dashes in text: " – " (en dash) between names, "-" inside labels, as in the examples.
- Do not include or cite "OD-nn" observations (user decision): problems go as plain bullets in Annex B "Configuration parameters & maintenance notes".

## Header (both headers, identical)

| Field | Rule |
|---|---|
| Name | Flow display name exactly (`DM_DOCCON \| Approval Signature & Release Doc`) |
| Rev | `<n>.0` (V01 = 1.0, V02 = 2.0) |
| Release Date | DD/MM/YYYY = the issue date; same date in the Revision History row and in the file name |
| Type | Automated (connector trigger) / Instant (button) / Scheduled (recurrence) |
| Trigger | `<Connector> - ` + trigger name in bold italics (`SharePoint Online - When a file is created or modified (properties only)`); `Recurrence (Monthly)`; `Manual - Flow button` |

## Owner block

"Role (Full Name)" pattern, e.g. `Document Control Member ({{tenant:person-101}})`. Requestor may be a team (`Document Control`). Defaults per department: `department-defaults.md`, always confirmed by the user.

## Sections (template order, 14 sections)

1. **Purpose** – 1–2 paragraphs, 4–8 sentences. Opens "This flow automates / prevents / keeps …". States the business problem and "Its purpose is to remove the manual …". Optional scope limit: "The flow is not part of …", "The flow is limited to …". A second paragraph may name a key component ("Electronic signature is performed through … (see Annex E).").
2. **Brief Description** – 1–2 paragraphs, functional, whole path in order. Openers: "Whenever <event>, the flow …" / "The flow is started by a monthly recurrence." / "A Document Control Member launches the flow on demand …". Ends with the structure: routes, branches, "There are no approval stages and no error-handling paths" / "Permission inheritance is restored at the end of every route."
3. **Brief Process Steps** – 5–14 rows. Step = 1–4 word Title Case phase label ("Trigger & Validation", "Permission Lockdown", "Branch - Reject", "Branch - Cancelled (default)", "Error Handling"). Description = 1–2 functional sentences. Numbers are automatic (never typed).
4. **Platform & Tools Involved** – one row per platform; "Microsoft Power Automate" first ("Orchestration engine that runs the entire cloud flow, including …"). Then SharePoint Online, Microsoft Approvals, DocuSign eSignature, Office 365 Outlook, Microsoft Teams (Flow bot) as used. Function says what that platform does *in this flow*.
5. **Process Map** – one sentence ending "the full process map is provided in Annex D – Flowchart." Start with the reason: "Given the complexity of the process (…)," or "Given that the flow opens two branches …,". Never the template sentence "Due to the simplicity …".
6. **Detailed Description** – 4–9 technical paragraphs in execution order:
   - P1: "The flow is event-driven / time-driven / an instant (button) flow. It subscribes to the SharePoint "<trigger>" trigger on the <library> library, with …" (condition, recurrence, SplitOn, concurrency).
   - Middle: one paragraph per stage (gates, variables, loops, branches, calls). Name the actions. Give parameters that change behaviour (limits, check-in type, headers, recipients).
   - Branch paragraphs may open with the branch name in the text ("Send to Sign branch: …").
   - Last: error handling ("The flow contains no Scope, no action configured to run after a failed … so …" or the safety paths that exist).
7. **Detailed Process Steps** – one row per stage (finer than section 3; the canonical example has 39 rows for 276 actions). Step = short phase label ("First-Version Guard", "Stabilisation Delay", "Edit Cleanup Loop", "Branch - Send to Sign: Envelope Creation"). Description = technical: action names, operation, key parameters and expressions, "Runs after …", "Inside the loop", "True branch". Last row(s): "Error Handling" (what exists or "Not implemented. …").
8. **Responsibilities** – Role | User Profile | Responsibilities / Actions. First row `System | Service Account | Runs the flow automatically; …`. Business roles next (Document Author – Editor / Requestor; approvers; signers; recipients). Last row `IT Support | Power Platform Admin | Monitors execution failures and connection errors (…); maintains the connections …`.
9. **Elements Involved/Affected** – Element | Function - Description | Technical ID/Ref. Element = "<Type> - <Name>" (Site - Document Control, Library - Released Documents, SharePoint Group - …, Power Platform Custom Connector, DocuSign Account, Power Automate Connection - SharePoint Online, Power Automate Flow). Technical ID/Ref with bold labels: `**Name**: …`, `**REST**: …`, `**List ID**: …`, `**Flow ID**: …`, `**Tenant ID**: …`, `**Account**: <email>` (connection emails, flow ID and tenant ID ARE included – user decision).
10. **Relevant Actions** – Action Name (exact, may group twins with " / ") | Details (1–2 lines: operation, filter, parameters, purpose). Key actions only (trigger, gates, loops, calls, notifications, terminates).
11. **Licenses Needed** – Platform | License Type | User Role. Verify connector tier on Microsoft Learn (standard / premium / custom = premium). Patterns: "Standard connectors only (…). No premium connector is used."; "M365 licence covering SharePoint Online, with <permission> on <library>."; "Mailbox-enabled M365 licence."; custom connector → "Power Automate Premium".
12. **Definitions** – 6–14 terms: business terms and platform terms that a reader needs. 1–2 sentences, tie back to the flow ("This flow uses 0, so …", "Used here as …"). First column bold (template).
13. **Flows & Scripts Related** – Flow/Script Name | Relation. One row per related flow or script (template section, kept by user decision 2026-09-29, although the canonical example omits it). Name = the flow display name (`DM_DOCCON | Approval Signature & Release Doc`). Relation = 1–2 sentences: "Upstream / Downstream / Maintenance flow on the same … . It … This flow …". Relations from the wiki (flow pages, `DOCCON` / `HR` hubs) or shared libraries/lists in the exports; if none, one row "None | This flow does not depend on and is not used by other flows or scripts." (confirm with the user).
14. **Revision History** – Revision | Date | Change History. First version: "Initial documented release of the <X> flow (<comma list of the main parts>)." Later versions add one row: "<What changed>."

## Annexes (second section, header "Automated Flow - Annexes")

- **Annex A: Codding** (spelling kept as in the template and the canonical example) – two columns, Platform - Action | Code. One row per action whose expression or parameters matter (conditions, loop exits, REST URIs, composes, email To/Subject, envelope bodies). Code verbatim, `key: value` lines, bullets (`- `) for URI / Headers / Body. Never empty rows.
- **Annex B: Additional Technical Details** – blocks:
  - bold subheading + table "Element / Purpose | ID / Value | Action(s) where applied"; first column = `**<Element>**` + one line purpose.
  - "Connection references" table (Connector | Reference / Connection name | Usage) when useful.
  - bold subheading "Configuration parameters & maintenance notes" + bullets (limits, hard-coded values, risks, what to change when migrating).
- **Annex C: Additional Functional Details** – 3–6 bullet headings ("Approval routing", "Document status transitions", "Notifications", "Restricted folder resolution"), each followed by indented plain-language paragraphs for business readers. No expressions here.
- **Annex D: Flowchart** – italic small intro sentence; "Codification Legend" table (Prefix | BPMN 2.0 element; only the prefixes used) + italic centred key line ("E=Event; G=Gateway; T=Task; C=Catch Event; …"); "Nodes" table (ID | Type | Label; IDs bold); bold "Sequence flows" + the diagram picture + "Figure 1: BPMN Diagram" (hyperlinked only if the user gives the link).
- **Annex E: <Component>** – optional, only for an extra component built for the flow (e.g. a custom connector): phases table, sub-sections E.1…, configuration tables, code.

## BPMN codification catalogue

| Prefix | BPMN 2.0 element | Flow construct |
|---|---|---|
| E-ST | Start Event (Message) | connector trigger (SharePoint, Outlook) |
| E-SN | Start Event (None) | manual button |
| E-TI | Timer Start Event | Recurrence |
| E-EN | End Event (None) | normal end |
| E-TE | Terminate End Event | Terminate action |
| E-BN | Boundary Event | runAfter Failed / TimedOut paths |
| G-EX | Exclusive Gateway (XOR) | Condition, Switch, Do until exit test |
| G-PL | Parallel Gateway (AND) | actions sharing the same predecessor |
| T-SV | Service Task | connector / HTTP / REST call |
| T-SC | Script Task | variables, Compose, Select, Filter array, expressions |
| T-US | User Task | Start and wait for an approval |
| T-SD | Send Task | email, Teams message |
| C-TI | Timer Intermediate Catch Event | Delay inside a loop |
| C-CI | Conditional Intermediate Catch Event | wait for a condition |
| C-MI | Message Intermediate Catch Event | wait for an external status (e.g. polling an envelope) |
| S-MI | Multi-Instance Sub-Process | Apply to each |
| D-ST | Data Store | library / list read or written |
| D-OB | Data Object | variable content produced in the run |
| A-TA | Text Annotation | note on limits or behaviour |

Key line: list the letters used (E=Event; G=Gateway; T=Task; C=Catch Event; S=Sub-Process; D=Data; A=Artifact).

## Length guide (canonical example)

Automated flow with 20–30 actions: 12–16 pages. 250+ actions: 25–30 pages. Brief steps ≈ 8–12 rows; detailed steps ≈ one row per stage (not per action for large flows); definitions 8–14.
