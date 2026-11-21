---
name: microsoft-graph
description: Call Microsoft Graph (REST v1.0/beta) and the Microsoft Graph PowerShell SDK for Entra ID users/groups, Teams, Exchange mail/calendar, OneDrive, and SharePoint sites/lists/drives. Use when the user mentions Microsoft Graph, graph.microsoft.com, Connect-MgGraph, Get-Mg*/Invoke-MgGraphRequest, app registrations and Graph permissions (scopes, Sites.Selected), access tokens for Graph, $batch, delta queries, throttling 429, or file uploads to SharePoint/OneDrive via Graph.
---

# Microsoft Graph

Base URLs: `https://graph.microsoft.com/v1.0` (production) and `/beta` (preview, may change: avoid in production scripts).
Explorer for testing: https://developer.microsoft.com/graph/graph-explorer

## 1. Authentication

| Scenario | Flow | Permission type |
|---|---|---|
| Interactive script run by a user | Delegated, auth code / device code | Delegated scopes (e.g. `User.Read.All`) |
| Unattended automation | App-only, client credentials | Application permissions + admin consent |
| Least-privilege SharePoint automation | App-only with `Sites.Selected` + per-site grant | Application |

- Prefer a **certificate** over a client secret for app-only. Never hard-code secrets. Use a cert store or Key Vault.
- Request the minimum scopes. Check each endpoint's "Permissions" table in the docs.

### PowerShell SDK (works in 5.1 and 7)
```powershell
Install-Module Microsoft.Graph -Scope CurrentUser        # or only sub-modules, e.g. Microsoft.Graph.Users
# Delegated
Connect-MgGraph -Scopes 'User.Read.All','Group.Read.All' -NoWelcome
# App-only with certificate
Connect-MgGraph -ClientId $appId -TenantId $tenantId -CertificateThumbprint $thumb -NoWelcome
Get-MgContext   # verify account, scopes, auth type
```
- The full `Microsoft.Graph` module is large and slow to import. Install only the sub-modules you need.
- Raw calls with SDK auth: `Invoke-MgGraphRequest -Method GET -Uri 'v1.0/users?$top=5' -OutputType PSObject`.
- Single quotes around URIs containing `$select`/`$filter`, or escape as `` `$ ``.

### Raw token (client credentials, REST)
```powershell
$body = @{
  client_id     = $appId
  scope         = 'https://graph.microsoft.com/.default'
  client_secret = $secret          # or client_assertion (JWT signed with cert)
  grant_type    = 'client_credentials'
}
$tok = (Invoke-RestMethod -Method Post -Uri "https://login.microsoftonline.com/$tenantId/oauth2/v2.0/token" -Body $body).access_token
$h = @{ Authorization = "Bearer $tok" }
```
Tokens last about 60-90 minutes. Long jobs must refresh (the SDK does it automatically; MSAL `AcquireTokenSilent` also does).

## 2. Query parameters
- `$select` ALWAYS: fewer bytes, faster, and fewer throttling units.
- `$filter`, `$top` (page size, max varies: 999 for users/groups), `$orderby`, `$expand`, `$search`.
- **Advanced queries** on directory objects (users, groups, devices) such as `$count`, `endsWith`, `ne`, `not`, and `$search` require the header `ConsistencyLevel: eventual` AND `$count=true`:
```powershell
Get-MgUser -Filter "endsWith(mail,'@contoso.com')" -ConsistencyLevel eventual -CountVariable c -All
```
- SDK cmdlets: use `-All` to auto-page, `-Property` for `$select`, `-PageSize` for `$top`.

## 3. Paging (REST)
```powershell
$uri = 'https://graph.microsoft.com/v1.0/users?$select=id,displayName,mail&$top=999'
$all = New-Object System.Collections.Generic.List[object]
do {
    $r = Invoke-RestMethod -Uri $uri -Headers $h
    $all.AddRange([object[]]$r.value)
    $uri = $r.'@odata.nextLink'
} while ($uri)
```
Never build skip tokens yourself. Follow `@odata.nextLink` as-is.

## 4. Throttling and resilience
- 429 or 503/504 means: read the `Retry-After` header (seconds), wait, then retry. Use exponential backoff if the header is missing.
- Reduce calls with `$select`, `$batch`, delta queries, and caching of IDs.
- In PS 7: `Invoke-RestMethod -MaximumRetryCount 5 -RetryIntervalSec 5`. In 5.1: a manual loop (see the `powershell-5-1` skill).

## 5. JSON batching ($batch)
Up to **20 requests per batch**. Each response has its own status. Retry only the failed ones (429 inside a batch has its own Retry-After).
```powershell
$batch = @{ requests = @(
  @{ id = '1'; method = 'GET'; url = '/users/alice@contoso.com?$select=id' }
  @{ id = '2'; method = 'GET'; url = '/groups?$filter=displayName eq ''HR''&$select=id' }
)}
$r = Invoke-RestMethod -Method Post -Uri 'https://graph.microsoft.com/v1.0/$batch' -Headers $h `
     -ContentType 'application/json' -Body ($batch | ConvertTo-Json -Depth 10)
$r.responses | Sort-Object { [int]$_.id } | ForEach-Object { "$($_.id): $($_.status)" }
```
Use `dependsOn = @('1')` to order dependent requests.

## 6. Delta queries (sync changes only)
`GET /users/delta?$select=displayName,mail`: follow `@odata.nextLink` until `@odata.deltaLink` appears. Store that deltaLink and call it next time to get only the changes. Supported for users, groups, drive items, messages, events, and more.

## 7. SharePoint via Graph
```text
GET /sites/{hostname}:/sites/{site-path}                      -> site id (hostname,siteCollectionId,webId)
GET /sites/{site-id}/lists?$select=id,displayName
GET /sites/{site-id}/lists/{list-id}/items?$expand=fields($select=Title,Status)&$top=200
POST /sites/{site-id}/lists/{list-id}/items   body: { "fields": { "Title": "x" } }
PATCH /sites/{site-id}/lists/{list-id}/items/{id}/fields  body: { "Status": "Done" }
GET /sites/{site-id}/drives                                   -> document libraries
GET /drives/{drive-id}/root:/Folder/Sub:/children
PUT /drives/{drive-id}/root:/Folder/file.pdf:/content         (simple upload, small files)
POST /drives/{drive-id}/root:/Folder/big.zip:/createUploadSession  (large files)
```
- Filtering list items on non-indexed columns needs the header `Prefer: HonorNonIndexedQueriesWarningMayFailRandomly`. Better: index the column.
- Upload sessions: send chunks in multiples of **320 KiB** (327,680 bytes), up to 60 MiB per chunk, with `Content-Range`. Resume using `nextExpectedRanges`.
- Graph does NOT cover everything in SharePoint (e.g. fine-grained item permissions, role definitions, site designs, some list settings). For those, use the SharePoint REST API (skill `sharepoint-rest`) or PnP (skill `sppnp`).

### Sites.Selected (least privilege)
1. App registration gets the application permission `Sites.Selected` (admin consent). It has access to NO site by default.
2. An admin grants a specific site:
```http
POST /sites/{site-id}/permissions
{ "roles": ["write"], "grantedToIdentities": [{ "application": { "id": "<appId>", "displayName": "My App" } }] }
```
(Or with PnP: `Grant-PnPAzureADAppSitePermission -AppId <id> -DisplayName 'My App' -Site <url> -Permissions Write`.)
Roles: `read`, `write`, `fullcontrol` (`manage` is also available on newer endpoints).

## 8. Common tasks (SDK)
```powershell
Get-MgUser -UserId alice@contoso.com -Property id,displayName,accountEnabled
Get-MgGroupMember -GroupId $gid -All | ForEach-Object { $_.AdditionalProperties.userPrincipalName }
New-MgGroupMember -GroupId $gid -DirectoryObjectId $userId
Get-MgUserMessage -UserId $upn -Filter "isRead eq false" -Top 10 -Property subject,from
Send-MgUserMail -UserId $upn -BodyParameter $mailBody
Get-MgTeamChannel -TeamId $teamId
```
Returned objects often put extra properties in `.AdditionalProperties` (a dictionary). Check there when a property appears empty.

## 9. Checklist
- [ ] Minimum permissions; app-only with a certificate; `Sites.Selected` when only a few sites are needed.
- [ ] `$select` on every call; `-All` or a nextLink loop for lists.
- [ ] Retry on 429/503 honoring `Retry-After`.
- [ ] `$batch` when making many small independent calls.
- [ ] v1.0 in production; beta only when required, and comment why.
- [ ] No tokens or secrets in logs or output.
