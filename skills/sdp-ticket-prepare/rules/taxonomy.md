# Taxonomy: Category > Sub Category > Item

Read 2026-09-29 from ServiceDesk Plus (portal `itdesk`, read-only MCP). The full tree is admin configuration (`categories` returns `UNAUTHORISED` for a technician) and the picklist API returns only the first 10 values of each field, so this file keeps what the team really uses plus what could be verified.

## What IT Support EMEA uses (Cloud Software)
- Group ITsupport EMEA has 444 tickets in **Cloud Software**. In the latest 50: Sub Category **SharePoint** in 40, empty in 10; Item **Access** in 3, empty in the rest.
- Yul's own 13 tickets: all Cloud Software › SharePoint, Item empty (one without Sub Category).

```
- Cloud Software
  - SharePoint
    - Access        ← access / permission requests
```

Rules:
- SharePoint work → Category `Cloud Software`, Sub Category `SharePoint`.
- Access or permission requests on SharePoint → Item `Access`; otherwise leave Item empty (normal for this team).
- Other SharePoint Items may exist but could not be listed; do not invent one. If a different Item seems right, ask Yul.
- Not SharePoint → ask Yul for Category / Sub Category (examples of other categories in the instance: Active Directory, Admin By Request, Analytics, AntiVirus, Business Systems, Client Hardware, Client Licensing, Client Software, Email, … — partial list).

When a new Category / Sub Category / Item is confirmed by Yul, add it to the tree above.
