---
name: sharepoint-rest
description: Use the SharePoint Online REST API (/_api) for webs, lists, items, files, folders, permissions, users/groups, search and batching, from PowerShell (5.1 or 7), PnP (Invoke-PnPSPRestMethod), SPFx or plain HTTP. Use when the user mentions _api, SharePoint REST, odata=verbose/nometadata, X-RequestDigest, contextinfo, GetByTitle, RenderListDataAsStream, breakroleinheritance, roleassignments, $batch in SharePoint, the 5000 list view threshold, or when Graph or PnP cmdlets can't do something efficiently. Complements the sppnp skill.
---

# SharePoint Online REST API

Base: `https://{tenant}.sharepoint.com/sites/{site}/_api/`
Use REST when it saves calls or reaches features that Graph or PnP cmdlets don't expose (item-level permissions, role definitions, RenderListDataAsStream, search). For PnP/CSOM architecture in the user's master script, also load the `sppnp` skill.

## 1. Headers and OData modes
```text
Accept:        application/json;odata=nometadata     <- lightest; preferred
Content-Type:  application/json;odata=nometadata     <- for POST bodies
```
- `odata=verbose` wraps results in `d.results` and requires `__metadata` on writes. Use it only when the entity type must be explicit.
- `odata=minimalmetadata` returns `odata.nextLink`. With `nometadata`, the next link is also `odata.nextLink`.

## 2. Authentication options

| Context | How |
|---|---|
| PnP session (5.1 `-UseWebLogin`, or 7 `-Interactive`) | `Invoke-PnPSPRestMethod` handles cookies/token and the digest |
| App-only (Entra ID) | **Certificate required**. Token scope `https://{tenant}.sharepoint.com/.default`. Client-secret tokens are rejected by SharePoint REST |
| SPFx | `this.context.spHttpClient` (auth handled) |
| Cookie auth (browser) | POST/PUT/MERGE/DELETE need `X-RequestDigest` |

Azure ACS app-only (`AppRegNew.aspx` client id+secret) is retired for SharePoint Online (April 2026). Do not propose it.

### Via PnP (easiest, works with the user's 5.1 + UseWebLogin setup)
```powershell
$web = Invoke-PnPSPRestMethod -Method Get -Url "/_api/web?`$select=Title,Url"
Invoke-PnPSPRestMethod -Method Post -Url "/_api/web/lists/getbytitle('Tasks')/items" `
    -Content @{ Title = 'New task' } -ContentType 'application/json;odata=nometadata'
```
`-Url` can be site-relative. The request digest is handled automatically.

### Raw with bearer token
```powershell
$h = @{ Authorization = "Bearer $token"; Accept = 'application/json;odata=nometadata' }
Invoke-RestMethod -Uri "$siteUrl/_api/web/lists?`$select=Title,Id,ItemCount&`$filter=Hidden eq false" -Headers $h
```
With a bearer token no X-RequestDigest is needed.

### Request digest (cookie auth only)
```text
POST /_api/contextinfo  -> FormDigestValue (valid ~30 min; refresh for long jobs)
Header: X-RequestDigest: <FormDigestValue>
```

## 3. Lists and items
```text
GET  _api/web/lists/getbytitle('Tasks')?$select=Id,ItemCount,EntityTypeName
GET  _api/web/lists(guid'{id}')/items?$select=Id,Title,Author/Title&$expand=Author&$filter=Status eq 'Open'&$top=5000
GET  _api/web/lists/getbytitle('Tasks')/items(12)
POST _api/web/lists/getbytitle('Tasks')/items                       body: { "Title": "x" }
POST _api/web/lists/getbytitle('Tasks')/items(12)                   headers: X-HTTP-Method: MERGE, IF-MATCH: *
POST _api/web/lists/getbytitle('Tasks')/items(12)                   headers: X-HTTP-Method: DELETE, IF-MATCH: *
POST _api/web/lists/getbytitle('Tasks')/items(12)/recycle()         (to recycle bin instead of hard delete)
POST _api/web/lists/getbytitle('Tasks')/items(12)/ValidateUpdateListItem()   (sets system fields: Editor, Modified; bNewDocumentUpdate=true avoids a new version)
```
- Use internal field names (e.g. `Due_x0020_Date`). Get them with `_api/web/lists/getbytitle('X')/fields?$select=Title,InternalName,TypeAsString&$filter=Hidden eq false`.
- Lookup/person fields: write to `{Field}Id` (e.g. `AssignedToId`). Read with `$expand=AssignedTo&$select=AssignedTo/Title,AssignedTo/EMail`.
- Multi-value fields (nometadata): `"AssignedToId": [11, 15]`.
- `IF-MATCH: *` overwrites. Pass the item's `odata.etag` instead for optimistic concurrency.

### Large lists (> 5000 items: the list view threshold)
- `$top` max is 5000. Page with `odata.nextLink` (or `__next` in verbose).
- `$filter`/`$orderby` must use **indexed** columns, otherwise you get error 500/"threshold" once the list is past 5000 items.
- Fastest bulk read is **RenderListDataAsStream**, which returns rendered values and paging tokens:
```text
POST _api/web/lists/getbytitle('Docs')/RenderListDataAsStream
{ "parameters": { "ViewXml": "<View Scope='RecursiveAll'><ViewFields><FieldRef Name='FileRef'/><FieldRef Name='Modified'/></ViewFields><RowLimit Paged='TRUE'>5000</RowLimit></View>", "RenderOptions": 2 } }
```
Next page: repeat with `?Paged=TRUE&p_ID=<lastId>` from `NextHref` in the response.

## 4. Files and folders
```text
GET  _api/web/GetFolderByServerRelativePath(decodedurl='/sites/x/Shared Documents/Sub')/Files?$select=Name,ServerRelativeUrl,Length
GET  _api/web/GetFileByServerRelativePath(decodedurl='/sites/x/Shared Documents/a.pdf')/$value     (download)
POST _api/web/GetFolderByServerRelativePath(decodedurl='/sites/x/Shared Documents')/Files/AddUsingPath(decodedurl='a.pdf',overwrite=true)   body: binary
POST _api/web/folders/AddUsingPath(decodedurl='/sites/x/Shared Documents/NewFolder')
POST _api/web/GetFileByServerRelativePath(decodedurl='...')/ListItemAllFields   (MERGE metadata)
```
- Prefer the `*ByServerRelativePath` / `AddUsingPath` / `decodedurl` variants. They support `#` and `%` in names, which the older `ByServerRelativeUrl`/`add(url=)` endpoints do not.
- Large files (above ~250 MB, or for reliability above ~10 MB): chunked `StartUpload(uploadId=guid'...')`, then `ContinueUpload(uploadId,fileOffset)`, then `FinishUpload(uploadId,fileOffset)` on the file created empty first.
- Copy/move across sites: `POST _api/site/CreateCopyJobs` (async) or `SP.MoveCopyUtil.MoveFileByPath`.

## 5. Permissions
```text
GET  _api/web/lists/getbytitle('Docs')/items(5)?$select=HasUniqueRoleAssignments
GET  _api/web/lists/getbytitle('Docs')/items(5)/roleassignments?$expand=Member,RoleDefinitionBindings
POST _api/web/lists/getbytitle('Docs')/items(5)/breakroleinheritance(copyRoleAssignments=false,clearSubscopes=true)
POST _api/web/lists/getbytitle('Docs')/items(5)/roleassignments/addroleassignment(principalid=11,roledefid=1073741827)
POST _api/web/lists/getbytitle('Docs')/items(5)/roleassignments/removeroleassignment(principalid=11,roledefid=1073741827)
POST _api/web/lists/getbytitle('Docs')/items(5)/resetroleinheritance
POST _api/web/ensureuser     body: { "logonName": "i:0#.f|membership|alice@contoso.com" }   -> principal Id
GET  _api/web/roledefinitions?$select=Id,Name
GET  _api/web/sitegroups/getbyname('Site Members')/users?$select=Id,Title,Email
```
Default role definition ids: Full Control 1073741829, Design 1073741828, Edit 1073741830, Contribute 1073741827, Read 1073741826 (verify per site via `roledefinitions`; custom levels differ).
Breaking inheritance on many items hurts performance and the ~50k unique scopes per list limit. Prefer permissions at folder or library level.

## 6. Users, groups and search
```text
GET _api/web/currentuser?$select=Id,Title,Email,IsSiteAdmin
GET _api/web/siteusers?$filter=PrincipalType eq 1&$select=Id,Title,Email
GET _api/search/query?querytext='contentclass:STS_Site'&selectproperties='Title,Path'&rowlimit=500&startrow=0&trimduplicates=false
```
Search is the cheapest way to enumerate sites or files across the tenant (it respects the caller's permissions and has index latency of minutes).

## 7. Batching ($batch)
`POST _api/$batch` with a `multipart/mixed` body. Up to 100 operations per batch is the practical limit. Group writes into changesets. PnP makes this easier: `$b = New-PnPBatch; Add-PnPListItem -Batch $b ...; Invoke-PnPBatch $b`.
Skeleton (the line breaks are significant; use CRLF):
```text
--batch_{guid}
Content-Type: application/http
Content-Transfer-Encoding: binary

GET https://tenant.sharepoint.com/sites/x/_api/web/lists/getbytitle('A')/items?$top=1 HTTP/1.1
Accept: application/json;odata=nometadata

--batch_{guid}--
```
Header: `Content-Type: multipart/mixed; boundary=batch_{guid}`.

## 8. Throttling and good citizenship
- 429/503: honor `Retry-After`; never tight-loop retries.
- Decorate traffic with `User-Agent: NONISV|YourCompany|YourScript/1.0`. Decorated app traffic gets better throttling treatment.
- Always `$select` and filter server-side. Avoid N+1 per-item calls; use `$expand`, batch, or RenderListDataAsStream.
- Run heavy jobs off-hours. App-only has higher resource-unit quotas than delegated calls.

## 9. Common errors
| Error | Cause / fix |
|---|---|
| 403 "The security validation for this page is invalid" | Missing or expired `X-RequestDigest` (cookie auth). Refresh contextinfo |
| 401 with app-only token | Token from a client secret, or wrong audience. Use a certificate and the `https://{tenant}.sharepoint.com/.default` scope |
| 500 "exceeds the list view threshold" | Filter or order on a non-indexed column in a list with >5000 items. Index it, or use RenderListDataAsStream with paging |
| 400 "property does not exist on type SP.Data.XListItem" | Wrong internal field name, or the lookup was written without the `Id` suffix |
| 412 Precondition Failed | ETag mismatch. Re-read the item or use `IF-MATCH: *` |
| 404 on GetFolderByServerRelativeUrl | Encoding of special characters. Use the `ByServerRelativePath(decodedurl=...)` variants |
