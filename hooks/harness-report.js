#!/usr/bin/env node
// Harness metrics report: reads the task log (SecondBrain/wiki/_task-log.md) and the local guard decision log
// (~/.claude/hooks/state/guard-decisions.jsonl) and prints a Markdown report to stdout. Read-only.
// Usage: node harness-report.js [--task-log <file>] [--guard-log <file>] [--harness-log <file>] [--raw-dir <dir>]
//        [--since YYYY-MM-DD] [--today YYYY-MM-DD] [--adoption YYYY-MM-DD]
// Adoption date: --adoption, else the `adopted` "Harness metrics" row of _harness-log.md.

const fs = require('fs');
const os = require('os');
const path = require('path');

const arg = (name, def) => { const i = process.argv.indexOf(name); return i > -1 ? process.argv[i + 1] : def; };
const TASK_LOG = arg('--task-log', path.join(os.homedir(), 'SecondBrain', 'wiki', '_task-log.md'));
const GUARD_LOG = arg('--guard-log', path.join(os.homedir(), '.claude', 'hooks', 'state', 'guard-decisions.jsonl'));
const RAW_DIR = arg('--raw-dir', path.join(os.homedir(), 'SecondBrain', 'raw'));
const HARNESS_LOG = arg('--harness-log', path.join(os.homedir(), 'SecondBrain', 'wiki', '_harness-log.md'));
const adoptionFromLog = () => {
  if (!fs.existsSync(HARNESS_LOG)) return null;
  const m = /^\|\s*(\d{4}-\d{2}-\d{2})\s*\|.*Harness metrics.*\|\s*adopted\s*\|\s*$/m.exec(fs.readFileSync(HARNESS_LOG, 'utf8'));
  return m ? m[1] : null;
};
const ADOPTION = arg('--adoption', adoptionFromLog());
const SINCE = arg('--since', '0000-00-00');
const TODAY = arg('--today', new Date().toISOString().slice(0, 10));
const REFLECTOR_MIN = 3;
const REFLECTOR_DAYS = 30;
const WINDOW_START = new Date(Date.parse(TODAY) - REFLECTOR_DAYS * 86400000).toISOString().slice(0, 10);

const pct = (a, b) => (b ? Math.round((100 * a) / b) + '%' : '-');
const count = (map, key) => map.set(key, (map.get(key) || 0) + 1);

// --- Task log -------------------------------------------------------------------------------------------
// Cells are split on unescaped pipes (descriptions may hold "\|"). Metrics are the last five cells of rows
// with 10+ cells, so an unescaped pipe in an old description never shifts into the metric columns.
const rows = fs.readFileSync(TASK_LOG, 'utf8').split(/\r?\n/)
  .filter(l => /^\|\s*\d{4}-\d{2}-\d{2}\s*\|/.test(l))
  .map(l => l.split(/(?<!\\)\|/).slice(1, -1).map(c => c.trim()))
  .map(c => {
    const [conf, corrected, review, findings, inputs] = c.length >= 10 ? c.slice(-5) : ['', '', '', '', ''];
    // "power-automate + main" counts under the first (building) agent
    const who = c[2].split('+')[0].trim();
    return { date: c[0], kind: c[1], who: /^main/.test(who) ? 'main' : who, conf, corrected, review, findings, inputs };
  })
  .filter(r => r.date >= SINCE);
const measured = rows.filter(r => r.review || r.conf || r.corrected);

const out = [];
out.push(`# Harness report (${TODAY})`, '');
out.push(`Task log: ${rows.length} rows since ${SINCE}, ${measured.length} with metrics.`, '');

// Rows dated from the adoption on with a metric cell left empty: the columns are not being filled
if (!ADOPTION) out.push('Metrics not adopted yet: empty cells are not counted.', '');
else {
  const incomplete = rows.filter(r => r.date >= ADOPTION && !(r.conf && r.corrected && r.review && r.findings && r.inputs));
  out.push(`Rows with empty metric cells since adoption (${ADOPTION}): ${incomplete.length}${incomplete.length ? ' (' + incomplete.map(r => `${r.date} ${r.who} ${r.kind}`).join(', ') + ')' : ''}.`, '');
}

const agents = new Map();
for (const r of measured) {
  const a = agents.get(r.who) || { n: 0, reviewed: 0, pass1: 0, multi: 0, corrected: 0, inputs: 0, cats: new Map(), catRows: new Map() };
  a.n++;
  const m = r.review.match(/^(PASS|FIX|BLOCK)(?:>\w+)*\s+(\d+)$/i);
  if (m) {
    a.reviewed++;
    const rounds = Number(m[2]);
    if (rounds === 1 && /^PASS/i.test(r.review)) a.pass1++;
    if (rounds >= 2) a.multi++;
  }
  if (/^yes$/i.test(r.corrected)) a.corrected++;
  a.inputs += Number(r.inputs) || 0;
  // one count per task, even if a category is listed twice in the same row
  for (const c of new Set(r.findings.split(',').map(s => s.trim().toLowerCase()).filter(c => c && c !== '-'))) {
    count(a.cats, c);
    a.catRows.set(c, [...(a.catRows.get(c) || []), r.date]);
  }
  agents.set(r.who, a);
}

out.push('## Per agent', '', '| Agent | Tasks | Reviewed | PASS round 1 | 2+ rounds | Corrected | NEEDS INPUT rounds | Top findings |', '|---|---|---|---|---|---|---|---|');
for (const [who, a] of [...agents].sort((x, y) => y[1].n - x[1].n)) {
  const top = [...a.cats].sort((x, y) => y[1] - x[1]).slice(0, 3).map(([c, n]) => `${c} (${n})`).join(', ') || '-';
  out.push(`| ${who} | ${a.n} | ${a.reviewed} | ${pct(a.pass1, a.reviewed)} | ${pct(a.multi, a.reviewed)} | ${pct(a.corrected, a.n)} | ${a.inputs} | ${top} |`);
}

// Reflector (candidates only): same finding category in 3+ tasks of the same agent within 30 days, or the same
// literal error in 2+ error records
out.push('', `## Reflector candidates (same category in ${REFLECTOR_MIN}+ tasks within ${REFLECTOR_DAYS} days, or same error in 2+ records)`, '');
const cands = [];
for (const [who, a] of agents) {
  for (const c of a.cats.keys()) {
    const dates = a.catRows.get(c).filter(d => d >= WINDOW_START && d <= TODAY);
    if (dates.length >= REFLECTOR_MIN) cands.push(`- ${who}: \`${c}\` x${dates.length} (${dates.join(', ')})`);
  }
}
const errors = new Map();
for (const dir of [RAW_DIR, path.join(RAW_DIR, 'processed')]) {
  if (!fs.existsSync(dir)) continue;
  for (const f of fs.readdirSync(dir).filter(n => / - Error - .*\.md$/.test(n))) {
    const m = /^- Error:\s*(.+?)\s*$/m.exec(fs.readFileSync(path.join(dir, f), 'utf8'));
    if (m) count(errors, m[1].toLowerCase());
  }
}
for (const [e, n] of errors) if (n >= 2) cands.push(`- error x${n}: ${e.slice(0, 100)}`);
out.push(...(cands.length ? cands : ['None.']));

// Calibration: declared confidence vs share of decisions the user corrected
out.push('', '## Calibration (ROUTING confidence vs corrected)', '', '| Conf | Tasks | Corrected | Corrected % |', '|---|---|---|---|');
for (const level of ['high', 'medium', 'low']) {
  const rs = measured.filter(r => r.conf.toLowerCase() === level);
  const c = rs.filter(r => /^yes$/i.test(r.corrected)).length;
  out.push(`| ${level} | ${rs.length} | ${c} | ${pct(c, rs.length)} |`);
}

// --- Guard decisions ------------------------------------------------------------------------------------
out.push('', '## Guard decisions (ask/deny)', '');
let events = [];
if (fs.existsSync(GUARD_LOG)) {
  events = fs.readFileSync(GUARD_LOG, 'utf8').split(/\r?\n/).filter(Boolean)
    .map(l => { try { return JSON.parse(l); } catch (e) { return null; } })
    .filter(e => e && (e.ts || '').slice(0, 10) >= SINCE);
}
if (!events.length) out.push('No decisions logged.');
else {
  out.push('| Guard | Decision | Count | From subagents |', '|---|---|---|---|');
  const groups = new Map();
  for (const e of events) count(groups, `${e.guard}|${e.decision}`);
  for (const [k, n] of groups) {
    const [g, d] = k.split('|');
    const sub = events.filter(e => e.guard === g && e.decision === d && e.subagent).length;
    out.push(`| ${g} | ${d} | ${n} | ${sub} |`);
  }
  const rules = new Map();
  for (const e of events) count(rules, `${e.guard} ${e.decision}: ${e.rule || 'unknown'}`);
  out.push('', 'Top rules:', ...[...rules].sort((x, y) => y[1] - x[1]).slice(0, 5).map(([r, n]) => `- (${n}) ${r}`));
}

process.stdout.write(out.join('\n') + '\n');
