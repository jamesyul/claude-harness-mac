#!/usr/bin/env node
// Claude Code UserPromptSubmit hook. Saves the Power Platform identifiers of the prompt the user just
// submitted (Dataverse orgs, environment IDs/GUIDs, environment API hosts), never the prompt text itself,
// to state/last-prompt-<session_id>.json next to this script. guard-powerplatform-test.js reads it as the
// user's "latest message" (more reliable than the transcript, which is written asynchronously).
// The old file is removed first, so a failed capture falls back to the transcript instead of a stale prompt.
// Never blocks the prompt: prints nothing and always exits 0. Test-only override: `--state-dir <dir>`.

const fs = require('fs');
const path = require('path');
const crypto = require('crypto');

const STALE_DAYS = 7; // capture files of sessions idle this long are removed

// Same extraction as addIds() in guard-powerplatform-test.js (keep both in sync)
const compact = v => String(v || '').trim().toLowerCase().replace(/[^0-9a-z]/g, '');
function extract(text) {
  const orgs = new Set();
  const ids = new Set();
  let m;
  const dv = /(?:https?:\/\/)?([a-z0-9-]+)\.(?:api\.)?crm\d*\.dynamics\.com/gi;
  while ((m = dv.exec(text)) !== null) orgs.add(m[1].toLowerCase());
  for (const g of text.match(/\bDefault-[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi) || []) ids.add(compact(g));
  for (const g of text.match(/\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b/gi) || []) ids.add(compact(g));
  const u = /https?:\/\/([a-z0-9.-]+)(\/[^\s'"`<>)\]},;|\\]*)?/gi;
  while ((m = u.exec(text)) !== null) {
    const h = /^(.+)\.environment\.api\.powerplatform\.com$/i.exec(m[1]);
    if (h) ids.add(compact(h[1]));
  }
  return { orgs: [...orgs], ids: [...ids] };
}

let input = '';
process.stdin.on('data', c => { input += c; });
process.stdin.on('end', () => {
  try {
    const j = process.argv.indexOf('--state-dir');
    const dir = j > -1 ? process.argv[j + 1] : path.join(__dirname, 'state');
    const payload = JSON.parse(input || '{}');
    const sid = String(payload.session_id || '').replace(/[^\w-]/g, '');
    if (!sid) process.exit(0);
    fs.mkdirSync(dir, { recursive: true });
    const file = path.join(dir, 'last-prompt-' + sid + '.json');
    try { fs.unlinkSync(file); } catch { /* none yet */ }
    const prompt = String(payload.prompt || '');
    const out = { ts: new Date().toISOString(), promptSha256: crypto.createHash('sha256').update(prompt).digest('hex'), ...extract(prompt) };
    fs.writeFileSync(file + '.tmp', JSON.stringify(out));
    fs.renameSync(file + '.tmp', file);
    const cutoff = Date.now() - STALE_DAYS * 86400000;
    for (const f of fs.readdirSync(dir)) {
      const p = path.join(dir, f);
      if (/^last-prompt-.*\.json(?:\.tmp)?$/.test(f) && fs.statSync(p).mtimeMs < cutoff) fs.unlinkSync(p);
    }
  } catch (e) {
    process.stderr.write('capture-prompt: ' + e.message + '\n');
  }
  process.exit(0);
});
