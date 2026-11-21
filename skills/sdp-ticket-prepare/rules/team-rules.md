# Team rules (ServiceDesk Plus, IT Support EMEA)

Used by the `sdp-ticket` agent and the `sdp-ticket-prepare` skill. Moved here from the retired `ticket` skill (`reglas_equipo.md`) on 2026-09-29, translated and completed with values read from ServiceDesk Plus Cloud (portal `itdesk`, read-only MCP `sdp-readonly`, 2026-09-29).

## Default fields ("los de siempre")

Yul's usual Request Details. If Yul says "los de siempre" or sends no screenshot, assume these and mark them `OK` in PROPERTIES:

| Field | Default |
|---|---|
| Request Type | Service Request |
| Mode | E-Mail |
| Site | {{tenant:sdp-site-101}} |
| Group | ITsupport EMEA |
| Technician | Yul Cardenas Caso |
| Impact | Low |
| Urgency | Low |
| Priority | P4 |
| Category | Cloud Software |
| Sub Category | SharePoint (change it if the request is not about SharePoint) |
| Item | empty; use `Access` when the request is about access/permissions to SharePoint (see `taxonomy.md`) |
| Level | empty |
| Service Category | empty |
| Emails to Notify | helpdesk_emea@{{tenant:company-102}}.com |

Low/Low → P4 is the normal case (12 of Yul's 13 tickets). If the request affects several users or blocks work, say that Impact/Urgency should go up.

## Allowed values (exact, case-sensitive; read 2026-09-29)
- **Impact:** Affects Business, Affects Department, Affects Group, Affects User, High, Low, Medium.
- **Urgency:** Critical, High, Low, Medium, Normal, Urgent.
- **Priority:** Crucial, High, Low, Medium, Normal, P1, P2, P3, P4.
- Two scales coexist (P1-P4 and Low/Medium/High/…). Observed mapping in Yul's tickets: Impact Low + Urgency Low → **P4**; Impact Affects Group + Urgency Normal → **Medium** (ticket 97914). The full Impact × Urgency → Priority matrix is admin configuration and cannot be read with a technician account: do not invent other combinations; ask Yul.
- If a value is not in these lists, re-check with `getFieldAllowedValues` (module `requests`) before using it.

## Closing
- Usual flow: Yul sends the reply to the user and right after sets Status = Closed, only when everything is complete. The agent never closes.
- **Resolution:** not enforced at closing (tickets 98355, 99254 and 99288 were closed with an empty Resolution). Still recommended: suggest a one-line Resolution in CLOSING when the ticket is resolved.
- **Closing Code:** unknown (closure rules are admin configuration, not readable with a technician account). Do not set it unless Yul gives the value.

## Worklog facts (from the worklog schema, 2026-09-29)
- Only **Owner** is mandatory in the API; the form also asks for Time Taken To Resolve.
- **Include non operational hours defaults to CHECKED** in this instance (`default_value: true`): LEAVE IT CHECKED (Yul's rule, 2026-09-30). Unchecking it makes SDP count operational hours only, and it moves the Executed Time start back by days or resets the time to 0 min (ticket 99486). Past worklogs have it checked too (98355, 99174, 99254, 99288).
- **Executed Time: leave the defaults.** The form opens with the start empty and the end set to now. Do not type either one.
- What Yul fills: Time Taken To Resolve (minutes) and Description (one paragraph: what was done, e.g. which filters were applied, and the cause; impersonal past tense, never "Yul confirmed", see SKILL.md Step 2). Nothing else.
- Time is recorded in minutes (past worklogs: 1, 5, 7, 10 min); no minimum unit is configured that we know of.
- Worklog Type: see `worklog-types.md` (leave empty).

## Portal
- Portal `itdesk`, domain `helpdesk.{{tenant:company-102}}.com` (display name "{{tenant:company-102}} Helpdesk", time zone America/Toronto).
- Ticket URL for the browser (worklog): expected pattern `https://helpdesk.{{tenant:company-102}}.com/app/itdesk/ui/requests/<internal id>/details` (unverified: if it does not open the ticket, ask Yul for the URL).
