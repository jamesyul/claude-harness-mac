#!/usr/bin/env node
// Claude Code PreToolUse hook (Bash|PowerShell|mcp__.*, plus Write|Edit|MultiEdit|NotebookEdit).
// Power Platform work is limited to the Test environment in powerplatform-test.json.
// Checks, in the command, in any local .ps1/.psm1/.psd1 script it runs, and in MCP tool arguments:
//  - Dataverse URLs (<org>.crm<N>.dynamics.com): only the Test org.
//  - Power Platform / Power Automate / Power Apps / Power Pages URLs with an environment ID
//    (…/environments/<id>, …/play/e/<id>, <id>.environment.api.powerplatform.com) and bare "Default-<guid>"
//    IDs: only the Test environment.
//  - PowerShell -EnvironmentName / -Environment and -OrganizationName values: only Test.
//  - pac CLI calls (pac/pac.exe followed by a pac command group, also through a variable holding pac):
//    the active auth profile must be Test (`pac auth list`), environment parameters (--environment, -env,
//    --env, --source-env, --target-env, -se, -te) must be Test, `pac auth select` only to the Test profile,
//    `pac auth create` only for Test, splatted/variable argument lists are refused (cannot be verified).
//    Local-only pac commands (help, auth list/who, solution init/pack/unpack, ...) are always allowed.
// Never allowed, the Test environment included: deleting or resetting an environment (pac admin delete/reset,
// Remove-*Environment / Remove-CrmInstance cmdlets, REST DELETE of .../environments/<id>, MCP
// *delete_environment / *reset_environment tools).
// Exception (URLs, environment IDs, pac --environment values; never pac profile changes): a non-Test target
// that is in the user's LATEST message, typed in the command itself (not in a script) or in MCP arguments
// -> ask, never allow. Deny instead when the permission mode shows no prompt (bypassPermissions, dontAsk,
// unknown) or the call comes from a subagent / teammate (agent_id). "Latest message" = the identifiers that
// capture-prompt.js (UserPromptSubmit) saved in state/last-prompt-<session_id>.json; fallback: the last
// transcript line with origin.kind === "human" (the transcript may lag; subagent transcripts have none).
// Best effort: shell and Write/Edit writes to .claude/projects (except memory/*.md) and the state folder are
// denied, so the latest message cannot be forged; Write/Edit of ~/.claude/hooks/*.js|json|ps1 and
// ~/.claude/settings(.local).json -> ask. Subagents: agent_id or a transcript under .../subagents/ -> no exception.
// Fails open on its own internal errors, except that a pac call is denied when the active profile cannot be
// verified. Test-only overrides: `--pac-list-file <file>`, `--state-dir <dir>` (CLI flags, never environment
// variables).

const fs = require('fs');
const path = require('path');
const { execFileSync } = require('child_process');

const CONFIG_FILE = path.join(__dirname, 'powerplatform-test.json');
// written by capture-prompt.js (UserPromptSubmit): identifiers in the user's latest prompt, per session
const STATE_DIR = path.join(__dirname, 'state');
const FILE_TOOLS = new Set(['Write', 'Edit', 'MultiEdit', 'NotebookEdit']);
const PAC_GROUPS = 'admin|application|auth|canvas|catalog|connection|connector|copilot|data|env|help|managed-identity|modelbuilder|org|package|pages|paportal|pcf|pipeline|plugin|power-fx|solution|telemetry|test|tool|install';
const DEFAULT_MCP_PP_SERVERS = 'dataverse|powerplatform|power-platform|powerautomate|power-automate|powerapps|power-apps|powerpages|copilotstudio|copilot-studio|dynamics';
const AZURE_CLOUDS = new Set(['azurecloud', 'azurechinacloud', 'azureusgovernment', 'azuregermancloud', 'public', 'usgov', 'usgovhigh', 'dod', 'global', 'usgovdod', 'china']);
// pac commands that never contact an environment
const PAC_LOCAL = new Set([
  'help', 'auth list', 'auth who', 'telemetry', 'install',
  'solution init', 'solution pack', 'solution unpack', 'solution add-reference', 'solution version',
  'pcf init', 'plugin init', 'canvas pack', 'canvas unpack', 'package init',
]);

// Fresh regex instances per use (no shared lastIndex state)
const RE = {
  dataverse: () => /(?:https?:\/\/)?([a-z0-9-]+)\.(?:api\.)?crm\d*\.dynamics\.com/gi,
  url: () => /https?:\/\/([a-z0-9.-]+)(\/[^\s'"`<>)\]},;|\\]*)?/gi,
  defaultEnv: () => /\bDefault-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi,
  guid: () => /\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi,
  envParamPs: () => /(?<![\w-])-Environment(?:Name)?\b\s*[:=]?\s*("[^"]*"|'[^']*'|[^\s;|&)]+)/gi,
  envHashPs: () => /(?<![\w-])EnvironmentName\s*=\s*("[^"]*"|'[^']*'|[^\s;|&)}]+)/gi,
  orgParamPs: () => /-OrganizationName\s*[:=]?\s*("[^"]*"|'[^']*'|[^\s;|&)]+)/gi,
  pacEnvParam: () => /(?:^|[\s,('"])(--environment|-env|--env|--source-env|--target-env|--source-environment|--target-environment|-se|-te)(?:["']?\s*,\s*["']?|\s+|=)("[^"]*"|'[^']*'|[^\s;|&),]+)/gi,
  pacCall: () => new RegExp(`(?:^|[\\s;&|("'\\\\/{\`])pac(?:\\.exe)?["']?\\s+["']?(${PAC_GROUPS})["']?(?![\\w-])(?:\\s+["']?([a-z][\\w-]*)["']?)?`, 'gi'),
  scriptPath: () => /(?:"([^"]+\.ps[dm]?1)"|'([^']+\.ps[dm]?1)'|([^\s'"`;|&()]+\.ps[dm]?1))/gi,
};
const PP_HOST = /(^|\.)(powerautomate\.com|powerapps\.com|powerplatform\.com|powerplatform\.microsoft\.com|flow\.microsoft\.com|bap\.microsoft\.com|copilotstudio\.microsoft\.com|powerva\.microsoft\.com|powerpages\.microsoft\.com)$/i;
const ENV_API_HOST = /^(.+)\.environment\.api\.powerplatform\.com$/i;

// Local audit log of ask/deny decisions for the harness metrics (never pushed, never blocks a decision).
// It stores a fixed rule code, never the reason text: reasons quote URLs, IDs and file paths.
const LOG_FILE = path.join(__dirname, 'state', 'guard-decisions.jsonl');
let logCtx = {};

function ruleCode(reason) {
  const rules = [
    [/is blocked \(chat transcripts|write to chat transcripts/, 'protected-state-write'],
    [/changes the guard hooks/, 'hook-edit'],
    [/deletes an environment|environment deletion\/reset cmdlet|REST DELETE of an environment|deletes or wipes an environment/, 'env-delete'],
    [/never used from a subagent/, 'nontest-subagent'],
    [/shows no prompt/, 'nontest-no-prompt'],
    [/NON-Test environment pasted/, 'nontest-ask'],
    [/only the Test environment/, 'blocked-target'],
    [/whose path cannot be resolved/, 'script-unresolved'],
    [/do not show the Test environment/, 'mcp-unverifiable'],
    [/cannot be verified/, 'unverifiable'],
  ];
  const hit = rules.find(([re]) => re.test(reason));
  return hit ? hit[1] : 'other';
}

function logDecision(decision, reason) {
  try {
    fs.mkdirSync(path.dirname(LOG_FILE), { recursive: true });
    fs.appendFileSync(LOG_FILE, JSON.stringify({
      ts: new Date().toISOString(), guard: 'powerplatform', decision, ...logCtx, rule: ruleCode(String(reason)),
    }) + '\n');
  } catch (e) { /* logging is best effort */ }
}

function decide(decision, reason) {
  logDecision(decision, reason);
  process.stdout.write(JSON.stringify({
    hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: decision, permissionDecisionReason: reason },
  }));
  process.exit(0);
}

const clean = v => String(v || '').trim().replace(/^["']|["']$/g, '').replace(/\/+$/, '').toLowerCase();
const compact = v => clean(v).replace(/[^0-9a-z]/g, '');
// Join PowerShell backtick and bash backslash line continuations so one command stays one segment
const joinContinuations = t => t.replace(/`\r?\n/g, ' ').replace(/\\\r?\n/g, ' ');

function allowedIds(config) {
  const orgs = new Set();
  const ids = new Set();
  for (const u of config.allowedEnvironmentUrls || []) {
    const m = /([a-z0-9-]+)\.(?:api\.)?crm\d*\.dynamics\.com/i.exec(u);
    if (m) orgs.add(m[1].toLowerCase());
    ids.add(clean(u)); ids.add(clean(u).replace(/^https?:\/\//, ''));
  }
  for (const x of [...(config.allowedEnvironmentIds || []), ...(config.allowedOrgIds || []), ...(config.allowedNames || [])]) ids.add(clean(x));
  const envCompact = new Set((config.allowedEnvironmentIds || []).map(compact));
  const orgNames = new Set([...orgs, ...(config.allowedNames || []).map(clean)]);
  return { orgs, ids, envCompact, orgNames };
}

function addIds(text, out) {
  let m;
  const dv = RE.dataverse();
  while ((m = dv.exec(text)) !== null) out.orgs.add(m[1].toLowerCase());
  for (const g of text.match(RE.defaultEnv()) || []) out.ids.add(compact(g));
  for (const g of text.match(RE.guid()) || []) out.ids.add(compact(g));
  const u = RE.url();
  while ((m = u.exec(text)) !== null) {
    const h = ENV_API_HOST.exec(m[1]);
    if (h) out.ids.add(compact(h[1]));
  }
  return out;
}

// Identifiers the user pasted in their own messages: all = any message, latest = only the latest one.
// One pass over the transcript (it can be ~100 MB).
function pastedIds(transcriptPath) {
  const all = { orgs: new Set(), ids: new Set() };
  const latest = { orgs: new Set(), ids: new Set() };
  if (!transcriptPath) return { all, latest };
  try {
    let last = '';
    const data = fs.readFileSync(transcriptPath, 'utf8');
    // visit only the lines that contain "human" (no split of the whole file)
    for (let i = data.indexOf('"human"'); i > -1;) {
      const end = data.indexOf('\n', i);
      const line = data.slice(data.lastIndexOf('\n', i) + 1, end < 0 ? data.length : end);
      i = end < 0 ? -1 : data.indexOf('"human"', end);
      let e;
      try { e = JSON.parse(line); } catch { continue; }
      if (e.type !== 'user' || !e.origin || e.origin.kind !== 'human') continue;
      const c = e.message && e.message.content;
      last = typeof c === 'string' ? c
        : Array.isArray(c) ? c.filter(b => b && b.type === 'text').map(b => b.text).join('\n') : '';
      addIds(last, all);
    }
    addIds(last, latest);
  } catch { /* unreadable transcript: nothing pasted */ }
  return { all, latest };
}

// Environment targets (URLs, IDs, parameters) in a text that are not the Test environment.
// bad = deny; prod = non-Test value the user pasted in their LATEST message (ask). latest = null: no exception
// (scripts, or no latest message).
function findTargets(text, allow, latest) {
  text = text.replace(/(^|[\s'"(=])((?:[a-z0-9-]+\.)*(?:flow\.microsoft\.com|powerapps\.com|bap\.microsoft\.com|powerautomate\.com|powerplatform\.microsoft\.com|powerplatform\.com|powerpages\.microsoft\.com))(?=\/)/gi, '$1https://$2');
  const bad = [];
  const prod = [];
  const isTestId = id => allow.envCompact.has(compact(id)) || allow.ids.has(clean(id));
  const sortId = (id, desc) => { if (!isTestId(id)) (latest && latest.ids.has(compact(id)) ? prod : bad).push(desc); };
  const sortOrg = (org, desc, known = allow.orgs) => { if (!known.has(org)) (latest && latest.orgs.has(org) ? prod : bad).push(desc); };
  let m;
  const dv = RE.dataverse();
  while ((m = dv.exec(text)) !== null) sortOrg(m[1].toLowerCase(), m[0]);
  const u = RE.url();
  while ((m = u.exec(text)) !== null) {
    const host = m[1].toLowerCase();
    const h = ENV_API_HOST.exec(host);
    if (h) { sortId(h[1], m[0]); continue; }
    if (!PP_HOST.test(host)) continue;
    if (/\/(?:environments(?:\/environment)?|play\/e)\/?$/i.test(m[2] || '')) { bad.push(m[0] + ' (environment id not visible: built at runtime)'); continue; }
    const env = /\/(?:environments(?:\/environment)?|play\/e)\/([^\/?#\s'"]+)/i.exec(m[2] || '');
    if (!env) continue;
    let id;
    try { id = decodeURIComponent(env[1]); } catch { bad.push(m[0] + ' (malformed environment id)'); continue; }
    sortId(id, m[0]);
  }
  for (const d of text.match(RE.defaultEnv()) || []) sortId(d, d);
  const ppCmdlet = /\b\w+-(?:Admin\w*|PowerApp\w*|Flow\w*|PowerPlatform\w*|Crm\w*|Dataverse\w*)\b/i.test(text);
  const looksEnv = v => /^default-|^[0-9a-f]{8}-[0-9a-f]{4}-|dynamics\.com|^https?:/i.test(v);
  for (const re of [RE.envParamPs(), RE.envHashPs()]) {
    while ((m = re.exec(text)) !== null) {
      const v = clean(m[1]);
      if (AZURE_CLOUDS.has(v)) continue; // Azure cloud names, not Power Platform
      if (!looksEnv(v) && !ppCmdlet) continue; // e.g. dotnet --environment Development, Connect-MgGraph -Environment Global
      if (v.startsWith('$')) bad.push('-Environment ' + m[1] + ' (variable: cannot verify)');
      else sortId(v, '-Environment ' + m[1]);
    }
  }
  const op = RE.orgParamPs();
  while ((m = op.exec(text)) !== null) sortOrg(clean(m[1]), '-OrganizationName ' + m[1], allow.orgNames);
  return { bad, prod };
}

// Rows of `pac auth list`: index, active flag, profile name (column after Kind), environment URL
let rowsCache = null;
function profileRows(config, pacListFile) {
  if (rowsCache) return rowsCache;
  const out = pacListFile ? fs.readFileSync(pacListFile, 'utf8')
    // pacPath is per machine (Windows: ...\.dotnet\tools\pac.exe); when it is not on this machine, pac from PATH
    : execFileSync(config.pacPath && fs.existsSync(config.pacPath) ? config.pacPath : 'pac', ['auth', 'list'], { encoding: 'utf8', timeout: 20000, windowsHide: true });
  rowsCache = [];
  for (const line of out.split(/\r?\n/)) {
    const m = /^\s*\[(\d+)\]\s+(\*?)\s*(\S+)\s+(.*)$/.exec(line);
    if (!m) continue;
    const rest = m[4];
    const name = /^(\S+)\s+\S+@/.test(rest) ? rest.split(/\s+/)[0] : '';
    rowsCache.push({ index: Number(m[1]), active: m[2] === '*', name, url: (line.match(/https?:\/\/\S+/) || [''])[0], line: line.replace(/\S+@\S+/g, '<user>').trim() });
  }
  return rowsCache;
}

function activeProfile(config, pacListFile) {
  return profileRows(config, pacListFile).find(r => r.active) || null;
}

const SEP = /;|&&|\|\||\||\r?\n/;
function segmentFrom(text, i) {
  const rest = text.slice(i);
  const m = SEP.exec(rest.slice(1));
  return m ? rest.slice(0, m.index + 1) : rest;
}

function isTestValue(raw, allow) {
  const v = clean(raw);
  const host = v.replace(/^https?:\/\//, '');
  return allow.ids.has(v) || allow.ids.has(host) || allow.envCompact.has(compact(v));
}

// pac invocations: direct (pac / pac.exe + group) and through a variable that holds pac
function pacCalls(text) {
  const calls = [];
  let m;
  const direct = RE.pacCall();
  while ((m = direct.exec(text)) !== null) calls.push({ group: m[1].toLowerCase(), verb: (m[2] || '').toLowerCase(), at: m.index });
  // pac with a splatted / variable argument list: pac @args, pac $cmd, pac "${args[@]}"
  const splat = /(?:^|[\s;&|("'\\/])pac(?:\.exe)?["']?\s+["']?([@$][\w{]+)/gi;
  while ((m = splat.exec(text)) !== null) calls.push({ group: m[1].toLowerCase(), verb: '', at: m.index });
  // variables assigned to pac: PowerShell $x = "...pac.exe" / (Get-Command pac).Source ; bash X=/path/pac.exe
  const vars = new Set();
  const psAssign = /\$(\w+)\s*=\s*[^;\n]*\bpac(?:\.exe)?\b/gi;
  while ((m = psAssign.exec(text)) !== null) vars.add(m[1].toLowerCase());
  const shAssign = /(?:^|[\s;])([A-Za-z_]\w*)=["']?[^\s;"']*\bpac(?:\.exe)?\b/g;
  while ((m = shAssign.exec(text)) !== null) vars.add(m[1].toLowerCase());
  const viaVar = new RegExp(`(?:&\\s*|^|[\\s;])\\$\\{?(\\w+)\\}?["']?\\s+["']?(${PAC_GROUPS}|@\\w+|\\$\\w+)["']?(?![\\w-])(?:\\s+["']?([a-z][\\w-]*)["']?)?`, 'gi');
  while ((m = viaVar.exec(text)) !== null) {
    const name = m[1].toLowerCase();
    if (!vars.has(name)) continue;
    calls.push({ group: m[2].toLowerCase(), verb: (m[3] || '').toLowerCase(), at: m.index, indirect: true });
  }
  const indirect = /Start-Process\s+(?:-FilePath\s+)?["']?[^\s"']*\bpac(?:\.exe)?\b|&\s*\(\s*Get-Command\s+["']?pac\b|`[^`]*\bpac\s+\w|\$\(\s*pac\s+\w/gi;
  while ((m = indirect.exec(text)) !== null) calls.push({ group: '?', verb: '', at: m.index, unparsed: true });
  return calls;
}

// constructs that can run pac without the command text showing it
function hiddenPac(text) {
  if (/(?<![\w-])-(?:EncodedCommand|enc|ec)\b/i.test(text)) return 'powershell -EncodedCommand (content not visible)';
  if (/\b(?:iex|Invoke-Expression)\b/i.test(text) && /\bpac\b/i.test(text)) return 'Invoke-Expression with pac (arguments not visible)';
  if (/\b(?:Set-Alias|New-Alias|alias)\b[^;\n]*\bpac\b/i.test(text)) return 'alias for pac (calls not visible)';
  return null;
}

// Environment value (URL, host, org or ID) the user pasted in their latest message
function inLatest(raw, latest) {
  const v = clean(raw);
  const dv = /([a-z0-9-]+)\.(?:api\.)?crm\d*\.dynamics\.com/i.exec(v);
  if (dv) return latest.orgs.has(dv[1].toLowerCase());
  const h = ENV_API_HOST.exec(v.replace(/^https?:\/\//, '').split('/')[0]);
  return latest.ids.has(compact(h ? h[1] : v));
}

// latest: identifiers in the user's latest message (null = no production exception, e.g. inside a script)
function checkPac(text, config, allow, pacListFile, latest = null) {
  const calls = pacCalls(text);
  if (!calls.length) return { bad: [], ask: [], prod: [] };
  const bad = [];
  const askReasons = [];
  const prod = [];
  let needsEnv = false;
  const p = config.allowedPacProfile || {};

  for (const c of calls) {
    const seg = segmentFrom(text, c.at);
    if (/^[@$]/.test(c.group) || /\spac(?:\.exe)?["']?\s+[@$]/i.test(seg)) {
      bad.push('pac called with a variable/splatted argument list (cannot verify the environment; pass literal arguments)');
      continue;
    }
    const key = c.verb ? `${c.group} ${c.verb}` : c.group;
    if (c.unparsed) { needsEnv = true; continue; }
    if (c.group === 'auth' && ['name', 'delete', 'clear'].includes(c.verb)) {
      bad.push(`pac auth ${c.verb} (changes the pac profiles; the user does this manually)`);
      continue;
    }
    if (c.group === 'admin' && ['delete', 'reset'].includes(c.verb)) {
      bad.push(`pac admin ${c.verb} (deletes or wipes an environment; never allowed, the Test environment included)`);
      continue;
    }
    if (c.group === 'pipeline' && c.verb === 'deploy') {
      askReasons.push('pac pipeline deploy (the target stage environment is not visible in the command)');
      continue;
    }
    if (c.group === 'auth' && c.verb === 'select') {
      if ((seg.match(/(?:--index|-i|--name|-n)\s/gi) || []).length > 1) { bad.push('pac auth select with several targets'); continue; }
      const idx = /(?:--index|-i)\s+(\d+)/i.exec(seg);
      const name = /(?:--name|-n)\s+("[^"]*"|'[^']*'|\S+)/i.exec(seg);
      let ok = false;
      try {
        const rows = profileRows(config, pacListFile);
        const row = idx ? rows.find(r => r.index === Number(idx[1])) : name ? rows.find(r => clean(r.name) === clean(name[1])) : null;
        ok = !!row && allow.ids.has(clean(row.url).replace(/^https?:\/\//, ''));
      } catch { ok = false; }
      if (!ok) bad.push('pac auth select to a profile other than Test (use: pac auth select --name ' + p.name + ')');
      continue;
    }
    if (c.group === 'auth' && c.verb === 'create') {
      // every environment/URL value in the segment must be Test (pac takes the last one)
      const envs = [...seg.matchAll(/(?:^|\s)(?:--environment|-env|--url|-u)(?:\s+|=)("[^"]*"|'[^']*'|[^\s;|&)]+)/gi)];
      if (!envs.length || envs.some(e => !isTestValue(e[1], allow))) bad.push('pac auth create without the Test environment');
      continue;
    }
    if (PAC_LOCAL.has(key) || PAC_LOCAL.has(c.group)) continue;
    needsEnv = true;
  }

  // environment parameters anywhere in the command (covers values built in another segment, e.g. arrays)
  const ep = RE.pacEnvParam();
  let m;
  while ((m = ep.exec(text)) !== null) {
    // the pac call this parameter belongs to: the last call starting before it
    const owner = calls.filter(c => c.at <= m.index).sort((a, b) => b.at - a.at)[0];
    if (owner && owner.group === 'auth' && owner.verb === 'create') continue; // checked above
    if (clean(m[2]).startsWith('$')) { bad.push(`${m[1]} ${m[2]} (variable: cannot verify, use the literal Test URL)`); continue; }
    if (isTestValue(m[2], allow)) continue;
    // production exception: one-off --environment value pasted in the user's latest message, confirmed by the
    // user (ask). Only for a parsed pac call; never for auth (profiles) or env/org select, which change the
    // profile's environment for later calls
    const oneOff = owner && !owner.unparsed && !/^[@$?]/.test(owner.group) && owner.group !== 'auth'
      && !(['env', 'org'].includes(owner.group) && owner.verb === 'select');
    if (latest && oneOff && inLatest(m[2], latest)) prod.push(`${m[1]} ${m[2]}`);
    else bad.push(`${m[1]} ${m[2]}`);
  }

  if (needsEnv) {
    let prof = null;
    try {
      prof = activeProfile(config, pacListFile);
      if (!prof) bad.push('no active pac profile');
    } catch (e) {
      bad.push('cannot verify the active pac profile (' + String(e.message).split('\n')[0] + ')');
    }
    if (prof && !allow.ids.has(clean(prof.url).replace(/^https?:\/\//, ''))) bad.push(`active pac profile is not Test: ${prof.line}`);
  }
  return { bad, ask: askReasons, prod };
}

function readScript(file) {
  const buf = fs.readFileSync(file);
  if (buf[0] === 0xff && buf[1] === 0xfe) return buf.slice(2).toString('utf16le');
  if (buf[0] === 0xfe && buf[1] === 0xff) { const b = Buffer.from(buf.slice(2)); b.swap16(); return b.toString('utf16le'); }
  return buf.toString('utf8').replace(/^﻿/, '');
}

function expandPath(raw) {
  const home = process.env.USERPROFILE || process.env.HOME || '~';
  let p = raw.replace(/^~(?=[\\/])/, home)
    .replace(/\$env:USERPROFILE|\$\{env:USERPROFILE\}|\$HOME\b|\$\{HOME\}|%USERPROFILE%/gi, home);
  const gb = /^\/([a-z])\//i.exec(p);
  if (gb) p = gb[1].toUpperCase() + ':/' + p.slice(3);
  return p;
}

function readScripts(command, cwd) {
  const texts = [];
  const unresolved = [];
  let m;
  const sp = RE.scriptPath();
  while ((m = sp.exec(command)) !== null) {
    const raw = expandPath(m[1] || m[2] || m[3]);
    if (/[$%]/.test(raw)) { unresolved.push(raw); continue; }
    const full = path.isAbsolute(raw) ? raw : path.resolve(cwd || process.cwd(), raw);
    try {
      if (fs.statSync(full).size < 5 * 1024 * 1024) texts.push({ file: full, text: readScript(full) });
    } catch { /* not an existing local file: nothing to check */ }
  }
  return { texts, unresolved };
}

function denyMsg(config, where, blocked) {
  const p = config.allowedPacProfile || {};
  return 'Power Platform rule' + where + ': only the Test environment (' + (config.allowedEnvironmentUrls || []).join(', ') +
    ', pac profile "' + p.name + '") may be used. Blocked: ' + [...new Set(blocked)].slice(0, 5).join('; ') +
    '. Use the Test environment; another environment only when its link or ID is in the user\'s latest message (then the user confirms; never by switching the pac profile).';
}

// Best effort: shell writes to chat transcripts (.claude/projects) or to the captured-prompt state folder
// could forge the "latest message" and unlock the production exception. A path counts when ".claude" and
// "projects" (or "hooks" + "state") are adjacent, also split by quotes, "+", "," or spaces (string
// concatenation, Join-Path), or when the command cd's into .claude (or .claude/hooks) and then uses a
// relative "projects" (or "hooks/state", "state"). Auto-memory files (.claude/projects/<project>/memory/)
// stay writable when every visible path points there.
const GLUE = `[\\\\/]?["']?\\s*[+,]?\\s*["']?[\\\\/]?`;
const PROJECTS_PATH = new RegExp(`\\.claude${GLUE}projects(?![\\w])`, 'i');
const STATE_PATH = new RegExp(`\\.claude${GLUE}hooks${GLUE}state(?![\\w])`, 'i');
const CD_CLAUDE = /(?:^|[\s;&|(])(?:cd|pushd|Set-Location|sl)\s+["']?[^\s;&|"']*\.claude(?:[\\\/]+(hooks))?[\\\/]*["']?(?=[\s;&|)]|$)/gi;
const STANDALONE = w => new RegExp(`(?<![\\w.\\\\/-])${w}(?![\\w])`, 'i');
const WRITE_OP = /(?<![-=<])>|\b(?:Out-File|Set-Content|Add-Content|tee|Tee-Object|cp|mv|Copy-Item|Move-Item|New-Item|Rename-Item|Remove-Item|rm|ln|truncate|dd|WriteAll\w*|AppendAll\w*|StreamWriter|writeFile\w*|appendFile\w*|copyFile\w*|renameSync|createWriteStream|write_(?:text|bytes)|shutil\.\w+|os\.(?:rename|replace|remove)|unlink\w*)\b|\bsed\s+(?:-\w+\s+)*-\w*i|\bperl\s+-\w*i|open\s*\([^)]*['"][wax+]/i;
function writesProtected(text) {
  let projects = PROJECTS_PATH.test(text);
  let state = STATE_PATH.test(text);
  let m;
  CD_CLAUDE.lastIndex = 0;
  while ((m = CD_CLAUDE.exec(text)) !== null) {
    if (m[1]) state = state || STANDALONE('state').test(text);
    else {
      projects = projects || STANDALONE('projects').test(text);
      state = state || new RegExp(`(?<![\\w.\\\\/-])hooks${GLUE}state(?![\\w])`, 'i').test(text);
    }
  }
  if (!projects && !state) return false;
  if (!state && !/jsonl/i.test(text)) {
    const paths = text.match(/\.claude[\\\/]+projects[\\\/][^\s'"|;&)]*/gi) || [];
    if (paths.length && paths.every(p => /[\\\/]memory(?:[\\\/]|$)/i.test(p))) return false;
  }
  const t = text.replace(/\d?>\s*(?:\/dev\/null|\$null|nul)(?![\w])/gi, ' ').replace(/\d>&\d/g, ' ');
  return WRITE_OP.test(t);
}

// Write/Edit/MultiEdit/NotebookEdit: same protected folders as writesProtected (memory files stay writable);
// the hooks and settings themselves -> ask (the user sees the change)
function checkFileTool(payload, stateDir) {
  const ti = payload.tool_input || {};
  const raw = String(ti.file_path || ti.notebook_path || '');
  if (!raw) return;
  const p = path.resolve(expandPath(raw)).replace(/\\/g, '/').toLowerCase();
  const sd = path.resolve(stateDir).replace(/\\/g, '/').toLowerCase();
  const inState = p === sd || p.startsWith(sd + '/') || /\/\.claude\/hooks\/state(\/|$)/.test(p);
  const inProjects = /\/\.claude\/projects\//.test(p) && !(/\/memory(\/|$)/.test(p) && !/\.jsonl$/.test(p));
  if (inState || inProjects) {
    decide('deny', 'Power Platform rule: ' + payload.tool_name + ' on ' + raw + ' is blocked (chat transcripts and the captured-prompt state ' +
      'decide the production exception; they are never edited by Claude).');
  }
  if (/\/\.claude\/hooks\/[^\/]+\.(?:js|json|ps1)$/.test(p) || /\/\.claude\/settings(?:\.local)?\.json$/.test(p)) {
    decide('ask', 'Power Platform rule: ' + payload.tool_name + ' on ' + raw + ' changes the guard hooks or their settings. Allow only if you asked for this change.');
  }
}

// Environment deletion or reset is never allowed, the Test environment included (also PowerShell and REST).
// REST: the DELETE method and a bare environment URL (.../environments/<id>, nothing after it) in the same
// command segment.
function deletesEnvironment(text) {
  if (/\b(?:Remove-AdminPowerAppEnvironment|Remove-PowerAppEnvironment|Remove-AdminEnvironment|Remove-PowerPlatformEnvironment|Remove-CrmInstance|Reset-PowerAppEnvironment)\b/i.test(text)) {
    return 'environment deletion/reset cmdlet (never allowed, the Test environment included)';
  }
  for (const seg of text.split(SEP)) {
    const del = /(?:-Method\s+["']?Delete\b|-X\s*["']?DELETE\b|--request\s+["']?DELETE\b|X-HTTP-Method["']?\s*[:=]\s*["']?DELETE\b)/i.test(seg);
    if (del && /\/(?:scopes\/admin\/)?environments\/[^\/?#\s'"]+\/?(?:[?#'"\s]|$)/i.test(seg) && /bap\.microsoft\.com|powerplatform|powerapps|flow\.microsoft\.com/i.test(seg)) {
      return 'REST DELETE of an environment (never allowed, the Test environment included)';
    }
  }
  return null;
}

// modes in which a hook "ask" shows the user a prompt (auto mode: hooks.md "PreToolUse decision control" -
// a hook's "ask" forces a permission prompt; bypassPermissions/dontAsk/unknown: no prompt guaranteed)
const PROMPT_MODES = new Set(['default', 'acceptedits', 'plan', 'auto']);

// Latest user message: the UserPromptSubmit capture (capture-prompt.js) for this session, else the transcript
function latestIds(payload, stateDir) {
  const sid = String(payload.session_id || '').replace(/[^\w-]/g, '');
  if (sid) {
    try {
      const s = JSON.parse(fs.readFileSync(path.join(stateDir, 'last-prompt-' + sid + '.json'), 'utf8'));
      return { orgs: new Set(s.orgs || []), ids: new Set(s.ids || []) };
    } catch { /* no capture for this session: fall back to the transcript */ }
  }
  return pastedIds(payload.transcript_path).latest;
}

// Non-Test target pasted in the latest message: ask, or deny when no prompt can be shown
function decideProd(payload, prod, extra) {
  const list = [...new Set(prod)].slice(0, 3).join('; ');
  if (payload.agent_id || /[\\\/]subagents[\\\/]/i.test(String(payload.transcript_path || ''))) decide('deny', 'Power Platform rule: a NON-Test environment (' + list + ') is never used from a subagent; the main session uses it after your confirmation.');
  if (!PROMPT_MODES.has(String(payload.permission_mode || '').toLowerCase())) {
    decide('deny', 'Power Platform rule: a NON-Test environment (' + list + ') needs your confirmation, but permission mode "' +
      (payload.permission_mode || 'unknown') + '" shows no prompt. Switch to Manual or auto mode and ask again.');
  }
  decide('ask', 'Power Platform rule: NON-Test environment pasted in your latest message (' + list +
    (extra.length ? '; also: ' + [...new Set(extra)].slice(0, 4).join('; ') : '') +
    '). Allow only if you ordered this production run; otherwise deny.');
}

function checkShell(payload, config, allow, pacListFile, stateDir) {
  const command = joinContinuations((payload.tool_input && payload.tool_input.command) || '');
  if (!command) return;
  const latest = latestIds(payload, stateDir);
  const { texts, unresolved } = readScripts(command, payload.cwd);
  const blocked = [];
  const asks = [];
  const prod = [];
  for (const { file, text } of [{ file: null, text: command }, ...texts.map(t => ({ file: t.file, text: joinContinuations(t.text) }))]) {
    const where = b => file ? `${b} (in ${file})` : b;
    if (writesProtected(text)) blocked.push(where('write to chat transcripts or the captured-prompt state (.claude/projects, .claude/hooks/state); to read them, redirect to another path or use the Read tool'));
    const d = deletesEnvironment(text);
    if (d) blocked.push(where(d));
    // scripts never get the production exception: the confirmation prompt shows only the command
    const t = findTargets(text, allow, file ? null : latest);
    for (const b of t.bad) blocked.push(where(b));
    for (const a of t.prod) prod.push(a);
    const r = checkPac(text, config, allow, pacListFile, file ? null : latest);
    for (const b of r.bad) blocked.push(where(b));
    for (const a of r.ask) asks.push(where(a));
    for (const a of r.prod) prod.push(a);
    const h = hiddenPac(text);
    if (h) asks.push(where(h));
  }
  if (blocked.length) decide('deny', denyMsg(config, '', blocked));
  if (prod.length) decideProd(payload, prod, [...asks, ...unresolved.map(u => 'script path not resolvable: ' + u)]);
  if (asks.length) decide('ask', 'Power Platform rule: ' + [...new Set(asks)].slice(0, 3).join('; ') + '. The target environment cannot be verified; allow only if it is the Test environment.');
  if (unresolved.length) {
    decide('ask', 'Power Platform rule: the command runs a script whose path cannot be resolved (' + unresolved.slice(0, 3).join('; ') +
      '), so it cannot be checked for non-Test environments. Allow only if it does not touch Power Platform outside Test.');
  }
}

function checkMcp(payload, config, allow, stateDir) {
  const tool = payload.tool_name || '';
  const server = tool.split('__')[1] || '';
  if ((config.mcpExemptServers || []).some(s => s.toLowerCase() === server.toLowerCase())) return;
  const text = JSON.stringify(payload.tool_input || {});
  const ppServers = new RegExp(config.mcpPowerPlatformServers || DEFAULT_MCP_PP_SERVERS, 'i');
  const browserNav = new RegExp(config.mcpNavigationTools || 'navigate|tabs_create|open_url|goto', 'i');
  // text-only tools (ticket notes, docs, search) may mention production URLs; only tools that can reach
  // Power Platform or open a page are checked
  if (!ppServers.test(server) && !browserNav.test(tool)) return;
  if (ppServers.test(server) && /(?:delete|remove|reset)[_-]?environment(?![a-z0-9_-])/i.test(tool)) {
    decide('deny', 'Power Platform rule (MCP): ' + tool + ' deletes an environment (never allowed, the Test environment included).');
  }
  const t = findTargets(text, allow, latestIds(payload, stateDir));
  if (t.bad.length) decide('deny', denyMsg(config, ' (MCP ' + tool + ')', t.bad));
  if (t.prod.length) decideProd(payload, t.prod, []);
  if (ppServers.test(server)) {
    const low = text.toLowerCase();
    const hasTest = [...allow.orgs].some(o => low.includes(o)) || [...allow.envCompact].some(id => compact(text).includes(id));
    if (!hasTest) decide('ask', 'Power Platform rule (MCP): ' + tool + ' can reach Power Platform but its arguments do not show the Test environment. Allow only if the target is Test.');
  }
}

let input = '';
process.stdin.on('data', c => { input += c; });
process.stdin.on('end', () => {
  try {
    const config = JSON.parse(fs.readFileSync(CONFIG_FILE, 'utf8'));
    if (!config.enabled) process.exit(0);
    const i = process.argv.indexOf('--pac-list-file');
    const pacListFile = i > -1 ? process.argv[i + 1] : null; // tests only
    const j = process.argv.indexOf('--state-dir');
    const stateDir = j > -1 ? process.argv[j + 1] : STATE_DIR; // tests only
    const allow = allowedIds(config);
    const payload = JSON.parse(input || '{}');
    logCtx = { tool: payload.tool_name,
      subagent: !!(payload.agent_id || /[\\\/]subagents[\\\/]/i.test(String(payload.transcript_path || ''))) };
    const tool = payload.tool_name || '';
    if (tool.startsWith('mcp__')) checkMcp(payload, config, allow, stateDir);
    else if (FILE_TOOLS.has(tool)) checkFileTool(payload, stateDir);
    else checkShell(payload, config, allow, pacListFile, stateDir);
  } catch (e) {
    process.stderr.write('guard-powerplatform-test: ' + e.message + '\n');
  }
  process.exit(0);
});
