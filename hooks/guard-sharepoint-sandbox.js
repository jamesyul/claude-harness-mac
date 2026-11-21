#!/usr/bin/env node
// Claude Code PreToolUse hook (Bash|PowerShell|mcp__.*).
// Default: SharePoint work is limited to the sandbox sites in sharepoint-sandbox.json (allowedSites).
// Exception: a site collection the USER pasted in their own chat messages (transcript lines with
// origin.kind === "human"); URLs found in files, tool results, web pages or agent reports never count.
// Bash/PowerShell: checks the command and any local .ps1/.psm1/.psd1 script it runs.
// MCP tools: checks all arguments (URLs with or without scheme, incl. Graph "host:/sites/x" form); for
// SharePoint-capable MCP servers whose arguments carry no verifiable URL (e.g. opaque Graph IDs) it asks
// the user. MCP servers in mcpExemptServers (e.g. claude-in-chrome) are not checked.
// Never: deleting a sandbox site itself (Remove-PnPTenantSite/Remove-SPOSite & co., CSOM RemoveSite /
// RemoveDeletedSite / <ctx>.Web.DeleteObject(), SPSiteManager/GroupSiteManager delete, REST DELETE of
// <site>/_api/web|site, MCP delete-site tools), also when the target cannot be verified. Deleting another
// site (one the user pasted) asks. Group deletion (Remove-PnPMicrosoft365Group & co., Graph DELETE
// /groups/<id>) and locking the sandbox (-LockState NoAccess/ReadOnly) ask. Checked per command segment.
// Inside the sandbox, lists, items, files and subsites may still be deleted.
// On its own internal errors it denies calls that look SharePoint-related (or run a local PowerShell script it
// could not check) and allows the rest, so a guard bug never bricks the shell. Claude in Chrome stays exempt.
// A crash before that handler, or a hook timeout, still lets the call through (Claude Code default).

const fs = require('fs');
const path = require('path');

const CONFIG_FILE = path.join(__dirname, 'sharepoint-sandbox.json');
const SP_URL = /https?:\/\/[a-z0-9-]+\.sharepoint\.com(?:\/[^\s'"`<>)\]},;|]*)?/gi;
const SCRIPT_PATH = /(?:"([^"]+\.ps[dm]?1)"|'([^']+\.ps[dm]?1)'|([^\s'"`;|&()]+\.ps[dm]?1))/gi;
// Scheme optional; Graph addressing "contoso.sharepoint.com:/sites/x" also matches (the ":" is dropped)
const SP_ANY = /(?:https?:\/\/)?([a-z0-9-]+\.sharepoint\.com):?(\/[^\s'"`<>)\]},;|?#\\]*)?/gi;
const DEFAULT_MCP_SP_SERVERS = 'sharepoint|graph|m365|microsoft365|microsoft-365|microsoft_365|onedrive|pnp|office365|o365';
// Calls worth denying when the guard itself fails. PowerShell is case-insensitive, so cmdlets match by verb:
// that keeps English words such as "well-spoken" out without missing connect-pnponline.
const SP_RELATED = /sharepoint\.com|graph\.microsoft\.com|\/_api\/|Microsoft\.SharePoint|\.ps[dm]?1\b|-(?:Site|Drive)Id\b|\bb![A-Za-z0-9_-]{40,}|\b(?:add|clear|connect|convert|copy|disable|disconnect|enable|export|find|get|grant|import|invoke|move|new|publish|register|remove|rename|request|reset|resolve|restore|revoke|send|set|start|stop|submit|sync|test|unregister|update)-(?:pnp|spo|mg)[a-z]*\b/i;

// True when a failing guard must deny this call. Only the tool and its arguments count, because cwd and
// transcript_path can hold project names; the raw text is used only when the input is not valid JSON.
function deniedOnFailure(rawInput) {
  let tool = '';
  let text = rawInput;
  try {
    const p = JSON.parse(rawInput || '{}');
    tool = String(p.tool_name || '');
    text = tool + ' ' + JSON.stringify(p.tool_input || {});
    logCtx = logContext(p); // the guard may have failed before it set this
  } catch { /* not JSON: check the raw text */ }
  if (tool.startsWith('mcp__claude-in-chrome__')) return false;
  const server = tool.startsWith('mcp__') ? tool.split('__')[1] || '' : '';
  return (!!server && new RegExp(DEFAULT_MCP_SP_SERVERS, 'i').test(server)) || SP_RELATED.test(text);
}
// Local audit log of ask/deny decisions for the harness metrics (never pushed, never blocks a decision).
// It stores a fixed rule code, never the reason text: reasons quote URLs and file paths.
const LOG_FILE = path.join(__dirname, 'state', 'guard-decisions.jsonl');
let logCtx = {};

function logContext(payload) {
  return { tool: payload.tool_name,
    subagent: !!(payload.agent_id || /[\\\/]subagents[\\\/]/i.test(String(payload.transcript_path || ''))) };
}

function ruleCode(reason) {
  const rules = [
    [/internal error/, 'internal-error'],
    [/protected folder/, 'protected-path'],
    [/would delete the sandbox site/, 'mcp-sandbox-site-delete'],
    [/itself is never deleted/, 'sandbox-site-delete'],
    [/Tool .* targets:/, 'mcp-blocked-target'],
    [/Blocked target/, 'blocked-target'],
    [/no URL to verify/, 'mcp-unverifiable'],
    [/rule \(MCP\)/, 'mcp-ask'],
    [/rule:/, 'ask-target'],
  ];
  const hit = rules.find(([re]) => re.test(reason));
  return hit ? hit[1] : 'other';
}

function logDecision(decision, reason) {
  try {
    fs.mkdirSync(path.dirname(LOG_FILE), { recursive: true });
    fs.appendFileSync(LOG_FILE, JSON.stringify({
      ts: new Date().toISOString(), guard: 'sharepoint', decision, ...logCtx, rule: ruleCode(String(reason)),
    }) + '\n');
  } catch (e) { /* logging is best effort */ }
}

function decide(decision, reason) {
  logDecision(decision, reason);
  process.stdout.write(JSON.stringify({
    hookSpecificOutput: {
      hookEventName: 'PreToolUse',
      permissionDecision: decision,
      permissionDecisionReason: reason,
    },
  }));
  process.exit(0);
}

function normalize(url) {
  return url.toLowerCase().replace(/\/+$/, '');
}

function isAllowed(url, allowed) {
  const u = normalize(url);
  // ":" covers Graph addressing such as ".../sites/{{tenant:site-1}}:/drive"
  return allowed.some(a => u === a || u.startsWith(a + '/') || u.startsWith(a + '?') || u.startsWith(a + ':'));
}

// Site collection root of a SharePoint URL: https://host/sites/<name> (or /teams/<name>), else https://host
function siteRoot(url) {
  const m = /^(?:https?:\/\/)?([a-z0-9-]+\.sharepoint\.com)(\/(?:sites|teams)\/[^\/?#:\s]+)?/i.exec(url);
  return m ? normalize('https://' + m[1] + (m[2] || '')) : null;
}

// Site collections the user pasted in their own messages (read lazily, only when a URL is outside the sandbox)
let userSitesCache = null;
function userSites(transcriptPath) {
  if (userSitesCache) return userSitesCache;
  userSitesCache = new Set();
  if (!transcriptPath) return userSitesCache;
  try {
    for (const line of fs.readFileSync(transcriptPath, 'utf8').split('\n')) {
      if (!line.includes('"human"') || !line.includes('sharepoint.com')) continue;
      let e;
      try { e = JSON.parse(line); } catch { continue; }
      if (e.type !== 'user' || !e.origin || e.origin.kind !== 'human') continue;
      const c = e.message && e.message.content;
      const text = typeof c === 'string' ? c
        : Array.isArray(c) ? c.filter(b => b && b.type === 'text').map(b => b.text).join('\n') : '';
      let m;
      SP_ANY.lastIndex = 0;
      while ((m = SP_ANY.exec(text)) !== null) {
        const r = siteRoot('https://' + m[1] + (m[2] || ''));
        if (r) userSitesCache.add(r);
      }
    }
  } catch { /* unreadable transcript: no user-provided sites */ }
  return userSitesCache;
}

// Allowed if inside a sandbox site, or inside a site collection the user pasted themselves
function isPermitted(url, allowed, transcriptPath) {
  if (isAllowed(url, allowed)) return true;
  const root = siteRoot(url);
  return !!root && userSites(transcriptPath).has(root) && isAllowed(url, [root]);
}

// Text of the user's own messages (for IDs the user pasted themselves)
let userTextCache = null;
function userText(transcriptPath) {
  if (userTextCache !== null) return userTextCache;
  userTextCache = '';
  if (!transcriptPath) return userTextCache;
  try {
    for (const line of fs.readFileSync(transcriptPath, 'utf8').split('\n')) {
      if (!line.includes('"human"')) continue;
      let e;
      try { e = JSON.parse(line); } catch { continue; }
      if (e.type !== 'user' || !e.origin || e.origin.kind !== 'human') continue;
      const c = e.message && e.message.content;
      userTextCache += '\n' + (typeof c === 'string' ? c
        : Array.isArray(c) ? c.filter(b => b && b.type === 'text').map(b => b.text).join('\n') : '');
    }
  } catch { /* unreadable transcript */ }
  userTextCache = userTextCache.toLowerCase();
  return userTextCache;
}

// Graph / Mg addressing by ID, which carries no site URL: /sites/{guid}, /sites/{host},{guid},{guid},
// /drives/b!..., -SiteId/-DriveId, /sites/root, OneDrive (/me/drive, /users/x/drive), group drives/sites.
// A drive ID is "b!" + base64url(site GUID + web GUID + list GUID), so its site GUID is decoded and checked.
// Allowed: site GUIDs in allowedSiteIds, and IDs the user pasted in their own message.
// Returns { blocked: [...], ask: [...], verified: <an allowed ID was found> }.
const GUID = '[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}';
function driveSiteId(driveId) {
  try {
    const b = Buffer.from(driveId.slice(2).replace(/-/g, '+').replace(/_/g, '/'), 'base64');
    if (b.length < 16) return null;
    const h = i => b[i].toString(16).padStart(2, '0');
    const r = idx => idx.map(h).join('');
    return [r([3, 2, 1, 0]), r([5, 4]), r([7, 6]), r([8, 9]), r([10, 11, 12, 13, 14, 15])].join('-');
  } catch { return null; }
}
function graphTargets(text, allowed, config, transcriptPath) {
  const ids = (config.allowedSiteIds || []).map(s => s.toLowerCase());
  const hosts = allowed.map(a => (/^https?:\/\/([^\/]+)/i.exec(a) || [])[1]).filter(Boolean);
  const blocked = [];
  const ask = [];
  let verified = false;
  const pasted = id => userText(transcriptPath).includes(id.toLowerCase());
  const checkSite = (guid, host, shown) => {
    if (host && !hosts.includes(host.toLowerCase()) && !pasted(shown)) { blocked.push(shown + ' (host outside the sandbox)'); return; }
    if (ids.includes(guid.toLowerCase())) verified = true;
    else if (!pasted(guid) && !pasted(shown)) blocked.push(shown + ' (site ID is not the sandbox)');
  };
  let m;
  // composite site IDs anywhere: host,siteGuid,webGuid (commas may be URL-encoded)
  const composite = new RegExp('([a-z0-9-]+\\.sharepoint\\.com)(?:,|%2c)(' + GUID + ')(?:,|%2c)' + GUID, 'gi');
  while ((m = composite.exec(text)) !== null) checkSite(m[2], m[1], m[0]);
  // bare site GUID after /sites/ or -SiteId
  const bare = new RegExp('(?:\\/sites\\/|-SiteId\\s+["\']?)(' + GUID + ')(?![,%0-9a-f-])', 'gi');
  while ((m = bare.exec(text)) !== null) checkSite(m[1], null, m[1]);
  // drive IDs anywhere
  const drive = /\bb![A-Za-z0-9_-]{40,}/g;
  while ((m = drive.exec(text)) !== null) {
    const site = driveSiteId(m[0]);
    if (!site) ask.push('drive ID ' + m[0].slice(0, 20) + '... (cannot decode its site)');
    else if (ids.includes(site)) verified = true;
    else if (!pasted(m[0])) blocked.push('drive ' + m[0].slice(0, 20) + '... (belongs to site ' + site + ', not the sandbox)');
  }
  // tenant root site, OneDrive, group drives and sites
  // (Graph paths: after v1.0/ or beta/, or a quoted relative URI as in Invoke-MgGraphRequest -Uri "/me/drive")
  const G = '(?:(?:v1\\.0|beta)\\/|["\'\\s=]\\/|^\\/)';
  if (new RegExp(G + 'sites\\/root\\b|-SiteId\\s+["\']?root\\b', 'im').test(text)) blocked.push('Graph sites/root (tenant root site)');
  if (new RegExp(G + '(?:me|users\\/[^\\/\\s\'"]+)\\/drives?\\b', 'im').test(text)) blocked.push('Graph OneDrive (/me/drive or /users/<id>/drive)');
  const grp = new RegExp(G + 'groups\\/([^\\/\\s\'"?]+)\\/(?:drives?|sites)\\b', 'gim');
  while ((m = grp.exec(text)) !== null) if (!pasted(m[1])) blocked.push('Graph group site/drive /groups/' + m[1]);
  // site enumeration (read-only, reaches every site): ask
  if (new RegExp(G + 'sites(?:\\?|\\/getAllSites\\b|\\/delta\\b|["\'\\s]|$)|\\bGet-MgAllSite\\b|\\bGet-MgSite\\s+[^;|]*-Search\\b', 'im').test(text)) ask.push('Graph site enumeration/search across the tenant');
  // IDs in variables cannot be verified: ask
  if (/(?:\/(?:sites|drives)\/\$|-(?:Site|Drive)Id\s+\$)/i.test(text)) ask.push('Graph site/drive ID in a variable (cannot be verified)');
  return { blocked, ask, verified };
}

function readScripts(command, cwd) {
  const texts = [];
  let m;
  SCRIPT_PATH.lastIndex = 0;
  while ((m = SCRIPT_PATH.exec(command)) !== null) {
    const raw = (m[1] || m[2] || m[3]).replace(/^~(?=[\\/])/, process.env.USERPROFILE || require('os').homedir());
    const full = path.isAbsolute(raw) ? raw : path.resolve(cwd || process.cwd(), raw);
    try {
      if (fs.statSync(full).size < 5 * 1024 * 1024) texts.push({ file: full, text: fs.readFileSync(full, 'utf8') });
    } catch { /* not a readable local file: ignore */ }
  }
  return texts;
}

// The sandbox sites themselves (e.g. {{tenant:site-1}}) are never deleted; lists, items, files and subsites inside them
// may be. Deleting another site (one the user pasted) asks. Checked per command segment; segments that only
// ask for help (Get-Help, Get-Command, help) are skipped. Returns { deny: [...], ask: [...] }.
const SITE_DELETE_OPS = /\b(?:Remove-PnPTenantSite|Remove-PnPSite|Remove-SPOSite|Remove-SPODeletedSite|Remove-PnPTenantDeletedSite|Clear-PnPTenantRecycleBinItem)\b|\.(?:RemoveSite|RemoveDeletedSite)\s*\(/i;
const GROUP_DELETE_CMDLETS = /\b(?:Remove-PnPMicrosoft365Group|Remove-PnPTeamsTeam|Remove-MgGroup|Remove-UnifiedGroup|Remove-PnPDeletedMicrosoft365Group)\b/i;
const DELETE_METHOD = /(?:-Method\s+["']?Delete\b|-X\s*["']?DELETE\b|--request\s+["']?DELETE\b|X-HTTP-Method["']?\s*[:=]\s*["']?DELETE\b|\.delete\s*\()/i;
const SEGMENT = /;|&&|\|\||\||\r?\n/;
function siteDeletion(text, allowed) {
  const deny = [];
  const ask = [];
  // targets: the sandbox (or nothing verifiable) -> deny; only other sites -> ask
  const sortTargets = (urls, what) => {
    if (!urls.length || urls.some(u => allowed.includes(siteRoot(u)))) deny.push(what + ' on a sandbox site or an unverifiable target');
    else ask.push(what + ' of ' + [...new Set(urls.map(siteRoot))].join(', ') + ' (site deletion)');
  };
  for (const seg of text.split(SEGMENT)) {
    if (/^\s*(?:Get-Help|Get-Command|help|man)\b/i.test(seg)) continue;
    let m;
    if ((m = SITE_DELETE_OPS.exec(seg)) !== null) sortTargets(seg.match(SP_URL) || [], m[0].replace(/\s*\($/, '('));
    if (/_api\/(?:SPSiteManager|GroupSiteManager)\/delete/i.test(seg)) {
      const site = /siteUrl["']?\s*[:=]\s*["']?(https?:\/\/[^"'\s;},]+)/i.exec(seg);
      sortTargets(site ? [site[1]] : [], 'SPSiteManager/GroupSiteManager delete');
    }
    if (/\.Web\.DeleteObject\s*\(/i.test(seg)) deny.push('CSOM <context>.Web.DeleteObject() (deletes the connected site\'s root web)');
    if (DELETE_METHOD.test(seg)) {
      // absolute: the web URL before /_api/web|site must not be a sandbox site root (subsites may be deleted)
      const abs = /(https?:\/\/[a-z0-9-]+\.sharepoint\.com(?:\/[^\s'"?]*?)?)\/_api\/(?:web|site)\/?(?=["'\s?]|$)/gi;
      while ((m = abs.exec(seg)) !== null) {
        if (allowed.includes(normalize(m[1]))) deny.push('REST DELETE of the site itself (' + m[0] + ')');
      }
      // relative to the connected site (Invoke-PnPSPRestMethod -Url /_api/web): target cannot be verified
      if (/(?<=^|[\s'"=(])\/?_api\/(?:web|site)\/?(?=["'\s?]|$)/i.test(seg)) deny.push('REST DELETE of /_api/web or /_api/site relative to the connected site');
      if (/graph\.microsoft\.com\/[^\s'"]*\/groups\/[^\/\s'"?]+\/?(?=["'\s?]|$)/i.test(seg)) ask.push('Graph DELETE of a group (also deletes its SharePoint site)');
    }
    if (GROUP_DELETE_CMDLETS.test(seg)) ask.push('group deletion cmdlet (a group-connected site such as the sandbox would be deleted too)');
    // locking the sandbox site (NoAccess / ReadOnly) makes it unusable: ask
    if (/\b(?:Set-PnPTenantSite|Set-SPOSite)\b/i.test(seg) && /-LockState\s+["']?(?:NoAccess|ReadOnly)\b/i.test(seg)) {
      const urls = seg.match(SP_URL) || [];
      if (!urls.length || urls.some(u => allowed.includes(siteRoot(u)))) ask.push('site lock (-LockState NoAccess/ReadOnly) on the sandbox site');
    }
  }
  return { deny, ask };
}

// Folders with real personal data inside the sandbox (config protectedPaths). A call is denied when its text names
// such a folder and is SharePoint-related; the wording alone (a note, a grep) is not. Spaces may be URL-encoded.
function protectedPath(text, config) {
  if (!SP_RELATED.test(text)) return null;
  return (config.protectedPaths || []).find(p => new RegExp(p.trim().split(/\s+/)
    .map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('(?:\\s|%20|\\+)+'), 'i').test(text)) || null;
}

function denyProtected(found) {
  decide('deny', 'SharePoint sandbox rule: protected folder "' + found + '" holds real personal data and is off limits for Claude, ' +
    'even in the sandbox. Use the CodSta library for tests.');
}

function checkShell(payload, config, allowed) {
  const command = (payload.tool_input && payload.tool_input.command) || '';
  if (!command) return;

  const sources = [{ file: null, text: command }, ...readScripts(command, payload.cwd)];
  for (const { text } of sources) {
    const found = protectedPath(text, config);
    if (found) denyProtected(found);
  }
  const blocked = [];
  const deletes = [];
  const asks = [];
  for (const { file, text } of sources) {
    for (const url of text.match(SP_URL) || []) {
      if (!isPermitted(url, allowed, payload.transcript_path)) blocked.push(file ? `${url} (in ${file})` : url);
    }
    // Graph path addressing without a scheme: sites/<host>:/sites/<name>
    let m;
    const graphPath = /\/sites\/([a-z0-9-]+\.sharepoint\.com)(?!,|%2c)(:?\/[^\s'"`<>)\]},;|?#\\]*)?/gi;
    while ((m = graphPath.exec(text)) !== null) {
      const url = 'https://' + m[1] + (m[2] || '').replace(/^:/, '');
      if (!isPermitted(url, allowed, payload.transcript_path)) blocked.push(file ? `${m[0]} (in ${file})` : m[0]);
    }
    const g = graphTargets(text, allowed, config, payload.transcript_path);
    for (const x of g.blocked) blocked.push(file ? `${x} (in ${file})` : x);
    for (const x of g.ask) asks.push(file ? `${x} (in ${file})` : x);
    const d = siteDeletion(text, allowed);
    for (const x of d.deny) deletes.push(file ? `${x} (in ${file})` : x);
    for (const x of d.ask) asks.push(file ? `${x} (in ${file})` : x);
  }

  if (deletes.length) {
    decide('deny', 'SharePoint sandbox rule: the sandbox site (' + config.allowedSites.join(', ') + ') itself is never deleted. Blocked: ' +
      [...new Set(deletes)].slice(0, 5).join('; ') + '. Lists, items, files and subsites inside it may be deleted.');
  }

  if (blocked.length) {
    decide('deny',
      'SharePoint sandbox rule: only ' + config.allowedSites.join(', ') +
      ' or a site the user pasted in their own message may be used. Blocked target(s): ' +
      [...new Set(blocked)].slice(0, 5).join('; ') +
      '. Use the sandbox site, or ask the user to send the link of the site they want to use.'
    );
  }
  if (asks.length) {
    decide('ask', 'SharePoint sandbox rule: ' + [...new Set(asks)].slice(0, 3).join('; ') +
      '. Allow only if the target is not the sandbox site (' + config.allowedSites.join(', ') + ').');
  }
}

function checkMcp(payload, config, allowed) {
  const tool = payload.tool_name || '';
  const server = tool.split('__')[1] || '';
  if ((config.mcpExemptServers || []).some(s => s.toLowerCase() === server.toLowerCase())) return;
  const text = JSON.stringify(payload.tool_input || {});
  const protectedFound = protectedPath(tool + ' ' + text, config);
  if (protectedFound) denyProtected(protectedFound);

  const found = [];
  let m;
  SP_ANY.lastIndex = 0;
  while ((m = SP_ANY.exec(text)) !== null) found.push('https://' + m[1] + (m[2] || ''));

  // never delete the sandbox site itself through an MCP tool
  // (tools that delete items/files/lists pass the site URL too, so only site-deleting tool names count)
  if (/(?:delete|remove)[_-]?(?:site|web)(?![a-z0-9_-])/i.test(tool)) {
    if (!found.length || found.some(u => allowed.includes(siteRoot(u)))) {
      decide('deny', 'SharePoint sandbox rule (MCP): ' + tool + ' would delete the sandbox site (' + config.allowedSites.join(', ') +
        ') itself. Lists, items, files and subsites inside it may be deleted.');
    }
  }

  const g = graphTargets(text, allowed, config, payload.transcript_path);
  const blocked = found.filter(u => !isPermitted(u, allowed, payload.transcript_path)).concat(g.blocked);
  if (blocked.length) {
    decide('deny',
      'SharePoint sandbox rule (MCP): only ' + config.allowedSites.join(', ') +
      ' or a site the user pasted in their own message may be used. Tool ' + tool + ' targets: ' +
      [...new Set(blocked)].slice(0, 5).join('; ') +
      '. Use the sandbox site, or ask the user to send the link of the site they want to use.'
    );
  }

  // SharePoint-capable MCP server with no verifiable sandbox URL in its arguments: let the user decide
  if (g.ask.length) {
    decide('ask', 'SharePoint sandbox rule (MCP): ' + tool + ': ' + [...new Set(g.ask)].slice(0, 3).join('; ') +
      '. Allow only if the target is the sandbox (' + config.allowedSites.join(', ') + ').');
  }
  const spServers = new RegExp(config.mcpSharePointServers || DEFAULT_MCP_SP_SERVERS, 'i');
  if (spServers.test(server) && found.length === 0 && !g.verified) {
    decide('ask',
      'SharePoint sandbox rule (MCP): ' + tool + ' can reach SharePoint but its arguments have no URL to verify ' +
      'against the allowed sites (' + config.allowedSites.join(', ') + '). Allow only if the target is the sandbox.'
    );
  }
}

let input = '';
process.stdin.on('data', c => { input += c; });
process.stdin.on('end', () => {
  try {
    const config = JSON.parse(fs.readFileSync(CONFIG_FILE, 'utf8'));
    if (!config.enabled) process.exit(0);
    const allowed = config.allowedSites.map(normalize);

    const payload = JSON.parse(input || '{}');
    logCtx = logContext(payload);
    if ((payload.tool_name || '').startsWith('mcp__')) checkMcp(payload, config, allowed);
    else checkShell(payload, config, allowed);
  } catch (e) {
    process.stderr.write('guard-sharepoint-sandbox: ' + e.message + '\n');
    if (deniedOnFailure(input)) {
      decide('deny', 'SharePoint sandbox guard internal error, so this SharePoint-related call cannot be verified: ' + e.message +
        '. Tell the user; fix ~/.claude/hooks/guard-sharepoint-sandbox.js or sharepoint-sandbox.json. Do not work around the guard.');
    }
  }
  process.exit(0);
});
