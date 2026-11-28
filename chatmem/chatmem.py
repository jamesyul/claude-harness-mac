"""chatmem - shared memory across Claude Code chats.

Each finished chat becomes a session note (summary, decisions, errors,
commands, facts, pending) linked to the wiki topics it touched. A local SQLite FTS5 index over the notes and the extracted
chat text answers "what did I talk about X" in one call.

Commands:
  process <transcript.jsonl> [--no-summary] [--force]
  catchup [--skip <session_id>] [--limit N] [--no-summary]
  index [--n N]
  rerender     (rebuild notes from the stored model JSON, no model call)
  recall <term> [<term> ...] [--exact "literal"] [--k N]
  hook-start   (SessionStart hook: reads hook JSON on stdin)
  hook-end     (SessionEnd hook: reads hook JSON on stdin)

Paths: environment variable, else chatmem.json next to this script, else the sandbox default.
  sessions   CHATMEM_SESSIONS  folder for notes (and the hidden .index/ unless index is set)
  projects   CHATMEM_PROJECTS  Claude transcripts root (default ~/.claude/projects)
  index      CHATMEM_INDEX     search index, chat text copies, model JSON, DB (default <sessions>/.index)
  wiki       CHATMEM_WIKI      wiki folder, read-only (default ~/SecondBrain/wiki)
  model      CHATMEM_MODEL     summary model alias (default sonnet)
  rg         CHATMEM_RG        ripgrep binary (default: rg on PATH, else a Python scan)
"""
import datetime
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HOME = os.path.expanduser('~')


def _settings():
    try:
        with io.open(os.path.join(HERE, 'chatmem.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


_S = _settings()


def _path(key, env, default):
    return os.environ.get(env) or _S.get(key) or default


SESSIONS = _path('sessions', 'CHATMEM_SESSIONS', os.path.join(HERE, 'store', 'sessions'))
PROJECTS = _path('projects', 'CHATMEM_PROJECTS', os.path.join(HOME, '.claude', 'projects'))
WIKI = _path('wiki', 'CHATMEM_WIKI', os.path.join(HOME, 'SecondBrain', 'wiki'))
MODEL = _path('model', 'CHATMEM_MODEL', 'sonnet')
RG = _path('rg', 'CHATMEM_RG', shutil.which('rg') or '')
IDX = _path('index', 'CHATMEM_INDEX', os.path.join(SESSIONS, '.index'))   # chat text, model JSON, DB: keep it out of the vault
PRIVATE_SESSIONS = _path('private_sessions', 'CHATMEM_PRIVATE_SESSIONS',   # notes with personal points (keep_personal): local only
                         os.path.join(os.path.dirname(SESSIONS), 'private', 'sessions'))
TEXT = os.path.join(IDX, 'text')
JSONDIR = os.path.join(IDX, 'json')
LOCKS = os.path.join(IDX, 'locks')
DB = os.path.join(IDX, 'chatmem.db')
LOG = os.path.join(IDX, 'chatmem.log')
CONFIG = os.path.join(IDX, 'config.json')
WORK = os.path.join(IDX, 'work')

TOOL_MAX = 1500          # characters kept per tool call / tool result in the text store
PROMPT_BUDGET = 400000   # characters of chat text per summary call; longer chats are summarized in chunks
MIN_USER_PROMPTS = 2     # shorter chats get indexed but no note
QUIET_SECONDS = 120      # catchup does not index transcripts written in the last 2 minutes
SUMMARY_QUIET = 3 * 3600 # catchup summarizes only chats idle for 3 h (open chats in other windows are left to their SessionEnd)
MAX_FAILS = 3            # summary attempts per transcript version before catchup gives up
NO_WINDOW = 0x08000000 if os.name == 'nt' else 0   # CREATE_NO_WINDOW


# ---------------------------------------------------------------- helpers

def log(msg):
    os.makedirs(IDX, exist_ok=True)
    with io.open(LOG, 'a', encoding='utf-8') as f:
        f.write(datetime.datetime.now().isoformat(timespec='seconds') + ' ' + msg + '\n')


def config():
    try:
        with io.open(CONFIG, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def keep_personal():
    """config.json "keep_personal": true (personal machine) keeps personal chats, with their notes in PRIVATE_SESSIONS."""
    return bool(config().get('keep_personal'))


PERSONAL_DROP = 'Never write a personal point anywhere in the note.'
PERSONAL_KEEP = 'Keep personal points in the note like any other point (the note stays local).'


def excluded(project_dir):
    p = project_dir.lower()
    return any(e.lower() in p for e in config().get('exclude_projects', []))


SECRET_KEYS = r'(?:client[_ -]?secret|secret|password|passwd|pwd|api[_ -]?key|access[_ -]?key|token|bearer)'
SECRET_PATTERNS = [
    re.compile(r'(?i)(zohomcp\.[a-z.]+/mcp/)([0-9a-f]{16,})'),  # MCP server URLs act as credentials
    re.compile(r'(?i)(' + SECRET_KEYS + r'["\']?\s*[:=]\s*["\']?)([^\s"\'<>,;]{8,})'),
    re.compile(r'(?i)(-{1,2}' + SECRET_KEYS.replace('[_ -]', '[-_]?') + r'\s+["\']?)([^\s"\'(\[{<][^\s"\']{7,})'),
    re.compile(r'(?i)(Authorization:\s*(?:Bearer|Basic)\s+)([A-Za-z0-9._~+/=-]{12,})'),
    re.compile(r'(eyJ[A-Za-z0-9_-]{10,}\.)([A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})'),
    re.compile(r'(?i)([?&](?:sig|code|access_token|refresh_token|client_secret)=)([^&\s"\'<>]{8,})'),
    re.compile(r'(?i)((?:AccountKey|SharedAccessKey|SharedAccessSignature)=)([^;\s"\']{8,})'),
    re.compile(r'(-----BEGIN [A-Z ]*PRIVATE KEY-----)([\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)'),
    re.compile(r'()\b((?:ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{20,}|sk-ant-[A-Za-z0-9_-]{20,}|xox[bpas]-[A-Za-z0-9-]{10,})'),
]


def redact(text):
    for p in SECRET_PATTERNS:
        text = p.sub(lambda m: m.group(1) + '[REDACTED]', text)
    return text


def connect():
    os.makedirs(TEXT, exist_ok=True)
    db = sqlite3.connect(DB, timeout=30)
    db.execute('pragma journal_mode=wal')
    db.executescript('''
        create table if not exists sessions(
            sid text primary key, project text, cwd text, title text,
            first_ts text, last_ts text, user_prompts integer,
            transcript text, mtime real, note text, summarized_mtime real);
        create virtual table if not exists msg using fts5(sid unindexed, role unindexed, ts unindexed, body);
        create virtual table if not exists notes using fts5(sid unindexed, path unindexed, title, topics, body);
    ''')
    cols = [r[1] for r in db.execute('pragma table_info(sessions)')]
    if 'fails' not in cols:
        db.execute('alter table sessions add column fails integer default 0')
    return db


def acquire(name, stale=1800):
    """Exclusive lock file; None when another process holds it."""
    os.makedirs(LOCKS, exist_ok=True)
    lp = os.path.join(LOCKS, name + '.lock')
    try:
        os.close(os.open(lp, os.O_CREAT | os.O_EXCL))
        return lp
    except FileExistsError:
        if time.time() - os.path.getmtime(lp) > stale:
            os.remove(lp)
            return acquire(name, stale)
        return None


def wait_lock(name):
    for _ in range(100):
        lp = acquire(name, stale=60)
        if lp:
            return lp
        time.sleep(0.1)
    raise RuntimeError('lock busy: ' + name)


# ---------------------------------------------------------------- extraction

NOISE = re.compile(r'^\s*(<(system-reminder|local-command|command-name|command-message|command-args|local-command-stdout|task-notification)'
                   r'|Base directory for this skill:|# Claude in Chrome browser automation|Caveat: The messages below)', re.I)
NOT_A_PROMPT = re.compile(r'^(\[result\]|\[tool |\[Image|\[Request interrupted|Another Claude session sent a message)')


def block_parts(content, tool_max=TOOL_MAX):
    """Parts of a message content as (kind, text); kind = text | tool | result."""
    if isinstance(content, str):
        return [] if NOISE.match(content) else [('text', content)]
    parts = []
    for b in content or []:
        if not isinstance(b, dict):
            continue
        t = b.get('type')
        if t == 'text':
            s = b.get('text', '')
            if s.strip() and not NOISE.match(s):
                parts.append(('text', s))
        elif t == 'tool_use':
            parts.append(('tool', '[tool ' + b.get('name', '') + '] '
                          + json.dumps(b.get('input', {}), ensure_ascii=False)[:tool_max]))
        elif t == 'tool_result':
            c = b.get('content')
            if isinstance(c, list):
                c = ' '.join(x.get('text', '') for x in c if isinstance(x, dict))
            parts.append(('result', '[result] ' + str(c or '')[:tool_max]))
    return parts


def read_transcript(path):
    """Return (meta, rows); rows = [(role, ts, parts)] for user/assistant messages, secrets redacted."""
    meta = {'sid': os.path.basename(path)[:-6], 'cwd': '', 'title': '', 'user_prompts': 0}
    rows = []
    with io.open(path, encoding='utf-8', errors='replace') as fh:
        for line in fh:
            try:
                o = json.loads(line)
            except ValueError:
                continue
            typ = o.get('type')
            if typ == 'ai-title':
                meta['title'] = o.get('aiTitle') or o.get('title') or meta['title']
                continue
            if typ not in ('user', 'assistant') or o.get('isSidechain'):
                continue
            meta['cwd'] = meta['cwd'] or o.get('cwd', '')
            parts = [(k, redact(s)) for k, s in block_parts((o.get('message') or {}).get('content'))]
            if not parts:
                continue
            if typ == 'user' and parts[0][0] == 'text' and not NOT_A_PROMPT.match(parts[0][1]):
                meta['user_prompts'] += 1
            rows.append((typ, o.get('timestamp', ''), parts))
    if rows:
        meta['first_ts'], meta['last_ts'] = rows[0][1], rows[-1][1]
    return meta, rows


def row_text(parts, tool_max=None):
    out = []
    for k, s in parts:
        if k == 'text' or tool_max is None:
            out.append(s)
        elif tool_max > 0:
            out.append(s[:tool_max])
    return '\n'.join(out)


def chat_text(rows, tool_max=None):
    out = []
    for r, ts, parts in rows:
        t = row_text(parts, tool_max)
        if t.strip():
            out.append('## ' + r + ' ' + ts + '\n' + t + '\n')
    return ''.join(out)


def summary_chunks(rows):
    """Chat text for the summary model: full; else tool parts cut to 200 chars;
    else tool parts dropped (every prompt and reply kept); else that text in
    chunks of PROMPT_BUDGET (summarized one by one, then merged)."""
    for tool_max in (None, 200, 0):
        text = chat_text(rows, tool_max)
        if len(text) <= PROMPT_BUDGET:
            return [text]
    chunks, cur = [], ''
    for r, ts, parts in rows:
        t = row_text(parts, 0)
        if not t.strip():
            continue
        piece = '## ' + r + ' ' + ts + '\n' + t[:PROMPT_BUDGET] + '\n'
        if cur and len(cur) + len(piece) > PROMPT_BUDGET:
            chunks.append(cur)
            cur = ''
        cur += piece
    return chunks + ([cur] if cur else [])


# ---------------------------------------------------------------- summary

def wiki_titles():
    """Wiki page titles (all subfolders except _*): {lowercase: canonical}."""
    titles = {}
    if os.path.isdir(WIKI):
        for root, dirs, files in os.walk(WIKI):
            dirs[:] = [d for d in dirs if not d.startswith(('_', '.'))]
            for f in files:
                if f.endswith('.md') and not f.startswith('_'):
                    titles.setdefault(f[:-3].lower(), f[:-3])
    return titles


PROMPT = '''You write the memory note of one finished Claude Code chat for the user's second brain.
The user is IT support (SharePoint, Power Automate, PowerShell, DocuSign). The chat is below, with
"## user <timestamp>" / "## assistant <timestamp>" headers; [tool ...] and [result] lines are tool calls.
{part}
Return ONLY a JSON object (no code fence) with these keys, all text in English:
{
 "personal": "none | some | all",
 "title": "short specific title, max 80 chars",
 "summary": "3-6 sentences: what the user wanted, what was done, the outcome",
 "topics": [{"page": "<exact title from WIKI PAGES, or a short new topic name>", "points": [{"text": "what this chat added on that topic", "ts": "<timestamp>"}]}],
 "decisions": [{"text": "decision and why", "who": "user|assistant|role", "ts": "<timestamp>"}],
 "errors": [{"error": "literal error text", "cause": "...", "fix": "... or not solved", "ts": "<timestamp>"}],
 "commands": [{"text": "command or code copied verbatim", "purpose": "...", "ts": "<timestamp>"}],
 "facts": [{"text": "reusable fact: IDs, paths, URLs, settings, numbers", "ts": "<timestamp>"}],
 "pending": [{"text": "open item at the end of the chat", "ts": "<timestamp>"}]
}

Rules:
- Faithful: only what the chat says. Mark guesses with "(unverified)". Keep error messages, IDs, paths and commands verbatim.
- "ts" = the timestamp of the message the item comes from.
- topics: 1-5, most specific first. Use the exact WIKI PAGES title when one fits.
- Never write secrets (passwords, client secrets, tokens, keys): write [REDACTED].
- Refer to other people by role (manager, technical writer, approver), never by first name, surname or email. Inside verbatim error text replace another person's name or email with <role> (e.g. checked out for editing by <technical writer>). File names and paths stay verbatim.
- Personal = the user's private life: housing, own pay, salary or banks, own HR self-service (own vacation, own
  bank account in HR tools), health, family. Never write a personal point anywhere in the note.
  "personal": "all" when the whole chat is personal, "some" when you left personal parts out, else "none".
- Empty list when nothing applies. Skip small talk.

WIKI PAGES:
{titles}

CHAT:
{chat}
'''

MERGE_PROMPT = '''Below are the titles and summaries written for consecutive parts of ONE long chat, in order.
Write one title (max 80 chars) and one 3-6 sentence summary for the whole chat.
Return ONLY a JSON object: {"title": "...", "summary": "..."}

PARTS:
{parts}
'''


def merge_parts(parts, titles):
    """Merge per-part notes in Python (lists concatenated, exact duplicates dropped,
    topic points grouped by canonical page; pending = the last part's)."""
    merged = {'title': parts[-1].get('title', ''), 'summary': ' '.join(p.get('summary', '') for p in parts)}
    for k in ('decisions', 'errors', 'commands', 'facts'):
        seen, items = set(), []
        for p in parts:
            for i in p.get(k, []):
                key = json.dumps(i, sort_keys=True, ensure_ascii=False)
                if key not in seen:
                    seen.add(key)
                    items.append(i)
        merged[k] = items
    topics = {}
    for p in parts:
        for t in p.get('topics', []):
            page = canonical(t.get('page', ''), titles)
            entry = topics.setdefault(page.lower(), {'page': page, 'points': []})
            entry['points'] += [x for x in t.get('points', []) if x not in entry['points']]
    merged['topics'] = sorted(topics.values(), key=lambda t: -len(t['points']))[:5]
    merged['pending'] = parts[-1].get('pending', [])
    kinds = [p.get('personal', 'none') for p in parts]
    merged['personal'] = 'all' if all(k == 'all' for k in kinds) else 'some' if any(k != 'none' for k in kinds) else 'none'
    return merged

LIST_KEYS = ('topics', 'decisions', 'errors', 'commands', 'facts', 'pending')


def normalize(data):
    """Coerce model output to the expected shape (strings become {"text": ...})."""
    if not isinstance(data, dict):
        raise ValueError('model output is not a JSON object')
    out = {'title': str(data.get('title') or ''), 'summary': str(data.get('summary') or '')}
    personal = str(data.get('personal') or 'none').strip().lower()
    out['personal'] = personal if personal in ('none', 'some', 'all') else 'none'
    for k in LIST_KEYS:
        items = data.get(k) or []
        if not isinstance(items, list):
            items = [items]
        norm = []
        for i in items:
            if isinstance(i, str):
                i = {'text': i}
            if not isinstance(i, dict):
                continue
            i = dict((a, b if isinstance(b, (list, dict)) else ('' if b is None else str(b))) for a, b in i.items())
            if k == 'topics':
                pts = i.get('points') or []
                pts = pts if isinstance(pts, list) else [pts]
                i['points'] = [p if isinstance(p, dict) else {'text': str(p)} for p in pts]
                i['points'] = [dict(text=str(p.get('text', '')), ts=str(p.get('ts', ''))) for p in i['points']]
            norm.append(i)
        out[k] = norm
    return out


def run_model(prompt):
    os.makedirs(WORK, exist_ok=True)
    env = dict(os.environ, CHATMEM_CHILD='1')
    cmd = ['claude', '-p', '--restricted', '--tools', '', '--strict-mcp-config',
           '--no-session-persistence', '--model', MODEL, '--output-format', 'json']
    p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding='utf-8',
                       cwd=WORK, env=env, timeout=900, creationflags=NO_WINDOW)
    if p.returncode != 0:
        raise RuntimeError('claude -p failed: ' + (p.stderr or p.stdout)[:500])
    out = json.loads(p.stdout)
    res = out.get('result', '').strip()
    res = re.sub(r'^```(?:json)?\s*|\s*```$', '', res)
    return normalize(json.loads(res[res.find('{'):res.rfind('}') + 1])), out.get('total_cost_usd') or 0


def summarize(rows, titles, lock_path=None):
    chunks = summary_chunks(rows)
    names = '\n'.join(sorted(titles.values()))
    prompt = PROMPT.replace(PERSONAL_DROP, PERSONAL_KEEP) if keep_personal() else PROMPT
    parts, cost = [], 0
    for n, chunk in enumerate(chunks):
        if lock_path:
            os.utime(lock_path, None)   # keep the session lock fresh during long runs
        part = '' if len(chunks) == 1 else '\nThis is part %d of %d of a long chat.\n' % (n + 1, len(chunks))
        data, c = run_model(prompt.replace('{part}', part).replace('{titles}', names).replace('{chat}', chunk))
        parts.append(data)
        cost += c
    if len(parts) == 1:
        return parts[0], cost, 1
    merged = merge_parts(parts, titles)
    try:
        ts, c = run_model(MERGE_PROMPT.replace('{parts}', '\n\n'.join(
            '%d. %s: %s' % (i + 1, p.get('title', ''), p.get('summary', '')) for i, p in enumerate(parts))))
        merged['title'], merged['summary'] = ts.get('title') or merged['title'], ts.get('summary') or merged['summary']
        cost += c
    except Exception as e:   # keep the Python merge; only title/summary would improve
        log('merge title/summary failed %r' % e)
    return merged, cost, len(parts)


def safe_name(s):
    s = re.sub(r'\s*:\s+', ' - ', s)
    s = re.sub(r'[\\/:*?"<>|#^\[\]]', '-', s).strip(' .-')
    return re.sub(r'\s+', ' ', s)[:90] or 'untitled'


def canonical(page, titles):
    """Wiki title with its real case when the page exists, else the page as given."""
    return titles.get(page.strip().lower(), page.strip())


def link(page, titles):
    page = canonical(page, titles)
    return '[[' + page + ']]' if page.lower() in titles else page


def stamp(ts):
    return ' (' + ts + ')' if ts else ''


def render_note(meta, data, titles, note_name):
    sid = meta['sid']
    topics = [t.get('page', '') for t in data.get('topics', []) if t.get('page')]
    fm = ['---', 'type: session',
          'session_id: ' + sid,
          'date: ' + meta.get('first_ts', '')[:10],
          'first_message: ' + meta.get('first_ts', ''),
          'last_message: ' + meta.get('last_ts', ''),
          'cwd: "' + meta.get('cwd', '').replace('\\', '/') + '"',
          'transcript: "' + meta['transcript'].replace('\\', '/') + '"',
          'topics: [' + ', '.join('"' + link(t, titles) + '"' for t in topics) + ']',
          'model: ' + MODEL,
          'ingested: false',
          '---', '']
    out = fm + ['# ' + (data.get('title') or note_name), '', data.get('summary', ''), '']

    def section(name, items, fmt):
        if items:
            out.extend(['## ' + name, ''] + [fmt(i) for i in items] + [''])

    section('Topics', data.get('topics', []),
            lambda t: '- ' + link(t.get('page', ''), titles)
            + ''.join('\n  - ' + p['text'] + stamp(p['ts']) for p in t.get('points', [])))
    section('Decisions', data.get('decisions', []),
            lambda d: '- ' + d.get('text', '') + ' (' + ', '.join(x for x in (d.get('who', ''), d.get('ts', '')) if x) + ')')
    section('Errors', data.get('errors', []),
            lambda e: '- `' + e.get('error', '').replace('`', "'") + '` - cause: ' + e.get('cause', '')
            + ' - fix: ' + e.get('fix', '') + stamp(e.get('ts', '')))
    if data.get('commands'):
        out.extend(['## Commands', ''])
        for c in data['commands']:
            out.extend(['- ' + c.get('purpose', '') + stamp(c.get('ts', '')), '', '```', c.get('text', ''), '```', ''])
    section('Facts', data.get('facts', []), lambda f: '- ' + f.get('text', '') + stamp(f.get('ts', '')))
    section('Pending', data.get('pending', []), lambda p: '- [ ] ' + p.get('text', '') + stamp(p.get('ts', '')))
    return redact('\n'.join(out))


# ---------------------------------------------------------------- commands

SESSION_LOCK_STALE = 3 * 3600   # longer than any summary (parts x 900 s timeout); refreshed between model calls


def process(path, summary=True, force=False, wait=0):
    """Index (and summarize) one transcript under a per-session lock.
    wait = seconds to wait for a busy lock (hook-end waits; catch-up skips)."""
    path = os.path.abspath(path)
    sid = os.path.basename(path)[:-6]
    deadline = time.time() + wait
    lp = acquire('session-' + sid, SESSION_LOCK_STALE)
    while not lp and time.time() < deadline:
        time.sleep(10)
        lp = acquire('session-' + sid, SESSION_LOCK_STALE)
    if not lp:
        log('process %s busy (another process holds it)' % sid)
        return 'busy'
    try:
        return _process(path, summary, force, lp)
    finally:
        os.remove(lp)


def _process(path, summary, force, lock_path=None):
    meta, rows = read_transcript(path)
    if not rows:
        return 'empty'
    meta['transcript'] = path
    meta['project'] = os.path.basename(os.path.dirname(path))
    mtime = os.path.getmtime(path)
    db = connect()
    with io.open(os.path.join(TEXT, meta['sid'] + '.txt'), 'w', encoding='utf-8') as f:
        f.write(chat_text(rows))
    prev = db.execute('select note, summarized_mtime, fails, mtime from sessions where sid=?', (meta['sid'],)).fetchone()
    note, sm, fails, old_mtime = prev if prev else (None, None, 0, None)
    fails = 0 if old_mtime != mtime else (fails or 0)
    db.execute('delete from msg where sid=?', (meta['sid'],))
    db.executemany('insert into msg values (?,?,?,?)', [(meta['sid'], r, ts, row_text(p)) for r, ts, p in rows])
    db.execute('insert or replace into sessions values (?,?,?,?,?,?,?,?,?,?,?,?)',
               (meta['sid'], meta['project'], meta['cwd'], meta['title'], meta.get('first_ts'),
                meta.get('last_ts'), meta['user_prompts'], path, mtime, note, sm, fails))
    db.commit()
    status = 'indexed'
    if summary and meta['user_prompts'] >= MIN_USER_PROMPTS and (force or not sm or mtime > sm):
        titles = wiki_titles()
        t0 = time.time()
        try:
            data, cost, nparts = summarize(rows, titles, lock_path)
        except Exception:
            db.execute('update sessions set fails=? where sid=?', (fails + 1, meta['sid']))
            db.commit()
            raise
        keep = keep_personal()
        if data.get('personal') == 'all' and not keep:   # personal chat: nothing of it stays in the vault
            forget(db, meta['sid'], note)
            db.execute('update sessions set note=null, summarized_mtime=? where sid=?', (mtime, meta['sid']))
            db.commit()
            log('process %s personal: no note' % meta['sid'])
            return 'personal: no note'
        name = (meta.get('first_ts', '')[:10] + ' - ' + safe_name(data.get('title') or meta['title'] or 'chat')
                + ' (' + meta['sid'][:8] + ')')
        folder = PRIVATE_SESSIONS if keep and data.get('personal') != 'none' else SESSIONS   # personal points stay local
        os.makedirs(folder, exist_ok=True)
        new_note = os.path.join(folder, name + '.md')
        old = ingest_status(note)
        if note and note != new_note and os.path.exists(note):
            os.remove(note)   # title or folder changed on re-summary
        note = new_note
        md = keep_ingest(render_note(meta, data, titles, name), old, False)   # new content: ingest again
        with io.open(note, 'w', encoding='utf-8', newline='\n') as f:
            f.write(md)
        os.makedirs(JSONDIR, exist_ok=True)   # model output kept: notes can be re-rendered without a model call
        with io.open(os.path.join(JSONDIR, meta['sid'] + '.json'), 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
        db.execute('delete from notes where sid=?', (meta['sid'],))
        db.execute('insert into notes values (?,?,?,?,?)',
                   (meta['sid'], note, data.get('title', ''),
                    ', '.join(canonical(t.get('page', ''), titles) for t in data.get('topics', [])), md))
        db.execute('update sessions set note=?, summarized_mtime=?, fails=0 where sid=?', (note, mtime, meta['sid']))
        db.commit()
        status = 'summarized %.0fs $%.3f%s' % (time.time() - t0, cost, '' if nparts == 1 else ' (%d parts)' % nparts)
    log('process %s %s' % (meta['sid'], status))
    return status


def forget(db, sid, note):
    """Remove every trace of a session from the vault: note, chat text copy, model JSON, index rows."""
    for path in (note, os.path.join(TEXT, sid + '.txt'), os.path.join(JSONDIR, sid + '.json')):
        if path and os.path.exists(path):
            os.remove(path)
    db.execute('delete from notes where sid=?', (sid,))
    db.execute('delete from msg where sid=?', (sid,))
    db.execute("update sessions set title='' where sid=?", (sid,))   # the title comes from the first prompt


def rerender():
    """Rebuild every note and note index row from the stored model JSON (no model call)."""
    db = connect()
    titles = wiki_titles()
    n = 0
    for (sid, note, transcript) in db.execute('select sid, note, transcript from sessions where note is not null').fetchall():
        jp = os.path.join(JSONDIR, sid + '.json')
        if not (os.path.exists(jp) and os.path.exists(transcript)):
            continue
        data = normalize(json.load(io.open(jp, encoding='utf-8')))
        meta, _ = read_transcript(transcript)
        meta['transcript'] = transcript
        name = os.path.basename(note)[:-3]
        md = keep_ingest(render_note(meta, data, titles, name), ingest_status(note), True)   # same content
        with io.open(note, 'w', encoding='utf-8', newline='\n') as f:
            f.write(md)
        db.execute('delete from notes where sid=?', (sid,))
        db.execute('insert into notes values (?,?,?,?,?)', (sid, note, data.get('title', ''),
                   ', '.join(canonical(t.get('page', ''), titles) for t in data.get('topics', [])), md))
        n += 1
    db.commit()
    return n


def transcripts():
    out = []
    if not os.path.isdir(PROJECTS):
        return out
    for proj in os.listdir(PROJECTS):
        d = os.path.join(PROJECTS, proj)
        if os.path.isdir(d) and not excluded(proj):
            out += [os.path.join(d, f) for f in os.listdir(d) if f.endswith('.jsonl')]
    return out


def catchup(skip=None, limit=3, summary=True):
    """Index every changed transcript; summarize up to `limit` that need it (oldest first)."""
    cutoff = config().get('cutoff', '9999')
    db = connect()
    known = dict((r[0], r[1:]) for r in db.execute(
        'select sid, mtime, summarized_mtime, user_prompts, fails from sessions'))
    now = time.time()
    to_index, to_sum = [], []
    for p in transcripts():
        sid = os.path.basename(p)[:-6]
        m = os.path.getmtime(p)
        if sid == skip or now - m < QUIET_SECONDS or datetime.datetime.fromtimestamp(m).isoformat() < cutoff:
            continue
        idle = now - m >= SUMMARY_QUIET
        k = known.get(sid)
        if not k or k[0] != m:
            to_index.append((m, p))
        elif summary and idle and (k[2] or 0) >= MIN_USER_PROMPTS and (k[1] or 0) < m and (k[3] or 0) < MAX_FAILS:
            to_sum.append((m, p))
    done = []
    for m, p in sorted(to_index):
        try:
            # index first; a summary (idle chats only) counts against the limit
            s = process(p, summary=summary and now - m >= SUMMARY_QUIET
                        and len([d for d in done if d[1].startswith('summarized')]) < limit)
        except Exception as e:  # one bad transcript must not block the rest
            log('catchup error %s %r' % (p, e))
            s = 'error'
        done.append((p, s))
    for m, p in sorted(to_sum):
        if len([d for d in done if d[1].startswith('summarized')]) >= limit:
            break
        try:
            s = process(p, summary=True)
        except Exception as e:
            log('catchup error %s %r' % (p, e))
            s = 'error'
        done.append((p, s))
    return done


def index_text(n=12):
    db = connect()
    rows = db.execute('select first_ts, note, title from sessions where note is not null '
                      'order by last_ts desc limit ?', (n,)).fetchall()
    if not rows:
        return ''
    total = db.execute('select count(*) from sessions where note is not null').fetchone()[0]
    lines = ['Shared chat memory (chatmem): recent chats, newest first. Notes in ' + SESSIONS.replace('\\', '/')
             + '. To find what was said in another chat, use /recall <topic>.']
    for ts, note, title in rows:
        nt = db.execute('select title, topics from notes where path=?', (note,)).fetchone()
        lines.append('- ' + (ts or '')[:10] + ' ' + (nt[0] if nt else title) + ' | topics: '
                     + (nt[1] if nt else '') + ' | ' + os.path.basename(note))
    uningested = 0
    for f in os.listdir(SESSIONS):
        if f.endswith('.md'):
            with io.open(os.path.join(SESSIONS, f), encoding='utf-8') as fh:
                uningested += 'ingested: false' in fh.read(2000)
    lines.append('%d session notes in total, %d not yet ingested into the wiki (/brain-ingest).' % (total, uningested))
    return '\n'.join(lines)


def fts_query(terms):
    out = []
    for t in terms:
        t = t.strip()
        if not t:
            continue
        if t.endswith('*') and re.fullmatch(r'[\w-]+\*', t):
            out.append('"' + t[:-1].replace('"', '') + '"*')
        else:
            out.append('"' + t.replace('"', '') + '"')
    return ' OR '.join(out)


def rg_exact(literal):
    """Short ids (8 chars) of chats whose text or note contains the literal (case-insensitive)."""
    files = []
    if RG:
        try:
            dirs = [TEXT, SESSIONS] + ([PRIVATE_SESSIONS] if os.path.isdir(PRIVATE_SESSIONS) else [])
            p = subprocess.run([RG, '-l', '-i', '-F', '-e', literal, '--'] + dirs, capture_output=True,
                               text=True, encoding='utf-8', timeout=30, creationflags=NO_WINDOW)
            files = p.stdout.splitlines() if p.returncode in (0, 1) else None   # 2 = rg error
        except OSError:
            files = None
    if not RG or files is None:   # no ripgrep: substring scan inside SQLite (same data)
        db = connect()
        db.create_function('pylower', 1, lambda s: (s or '').lower(), deterministic=True)   # Unicode-aware, unlike lower()
        low = literal.lower()
        return set(r[0][:8] for r in db.execute(
            'select distinct sid from msg where instr(pylower(body), ?) > 0 '
            'union select sid from notes where instr(pylower(body), ?) > 0', (low, low)))
    sids = set()
    for f in files:
        b = os.path.basename(f.strip())
        m = re.search(r'\(([0-9a-f]{8})\)\.md$', b)
        sids.add(m.group(1) if m else b[:8])
    return sids


def ingest_status(note):
    """(ingested, ingested_into) from a note's frontmatter; /brain-ingest sets both."""
    done, into = False, ''
    if note and os.path.exists(note):
        for l in io.open(note, encoding='utf-8').read(3000).split('\n---\n', 1)[0].split('\n'):
            if l.startswith('ingested:'):
                done = l.split(':', 1)[1].strip() == 'true'
            elif l.startswith('ingested_into:'):
                into = l.split(':', 1)[1].strip()
    return done, into


def keep_ingest(md, old, same_content):
    """Carry ingested_into over a re-render; keep ingested: true only when the content did not change."""
    done, into = old
    if into:
        md = md.replace('ingested: false\n', 'ingested: false\ningested_into: ' + into + '\n', 1)
    if done and same_content:
        md = md.replace('ingested: false\n', 'ingested: true\n', 1)
    return md


def context_block(db, sid, words, query, max_hits):
    """Summary and matching lines of a chat's note; for chats without a note,
    the best matching passages of the chat text."""
    note = db.execute('select note, title from sessions where sid=?', (sid,)).fetchone()
    nt = db.execute('select title from notes where sid=?', (sid,)).fetchone()
    out = ['## CONTEXT ' + sid[:8] + ' - ' + ((nt and nt[0]) or note[1] or '')]
    if note and note[0] and os.path.exists(note[0]):
        body = io.open(note[0], encoding='utf-8').read().split('\n---\n', 1)[-1]
        lines = body.split('\n')
        summary = next((l for l in lines if l and not l.startswith('#')), '')
        out.append('Summary: ' + summary)
        done, into = ingest_status(note[0])
        if done or into:
            out.append(('Ingested into the wiki: ' if done else 'Partly ingested (newer content not yet): ')
                       + (into or '(nothing kept)') + ' - the wiki is curated and wins; read it for the current state.')
        section, hits = '', []
        for i, l in enumerate(lines):
            if l.startswith('## '):
                section = l[3:]
                continue
            if section == 'Topics' and l.startswith('- '):
                topic = l
                continue
            if not (l.startswith('- ') or l.startswith('  - ')) or not any(w in l.lower() for w in words):
                continue
            block = [l]
            if section == 'Topics' and l.startswith('  - '):
                block = [topic.split('\n')[0] + ':', l]
            if section == 'Commands' and i + 2 < len(lines) and lines[i + 2].startswith('```'):
                end = next((j for j in range(i + 3, len(lines)) if lines[j] == '```'), i + 2)
                block += lines[i + 2:end + 1]
            hits.append('[' + section + '] ' + '\n'.join(block))
        hits.sort(key=lambda h: -sum(w in h.lower() for w in words))
        out += hits[:max_hits] or ['(no note line matches the terms; read the note)']
    elif query:
        out.append('(no note: best passages of the chat text)')
        for role, ts, body in db.execute('select role, ts, body from msg where msg match ? and sid=? '
                                         'order by bm25(msg) limit 4', (query, sid)):
            out.append('## ' + role + ' ' + ts + '\n' + body[:900].strip())
    out.append('')
    return out


def recall(terms, exact=None, k=6):
    db = connect()
    q = fts_query(terms)
    score = {}
    snippets = {}
    if q:
        for sid, s, snip in db.execute(
                "select sid, bm25(notes, 0, 0, 3.0, 2.0, 1.0), snippet(notes, 4, '**', '**', ' ... ', 24) "
                'from notes where notes match ? order by 2 limit 50', (q,)):
            score[sid] = score.get(sid, 0) + 2 * s          # bm25 is negative: lower = better
            snippets.setdefault(sid, []).append(('note', '', snip))
        best = {}   # per chat, only its 3 best messages count: long chats must not win by volume
        for sid, ts, role, s, snip in db.execute(
                "select sid, ts, role, bm25(msg), snippet(msg, 3, '**', '**', ' ... ', 24) "
                'from msg where msg match ? order by 4 limit 400', (q,)):
            if len(best.setdefault(sid, [])) < 3:
                best[sid].append(s)
                snippets.setdefault(sid, []).append((role, ts, snip))
        for sid, ss in best.items():
            score[sid] = score.get(sid, 0) + sum(ss) / 3
    for e in exact or []:
        for short in rg_exact(e):
            for (sid,) in db.execute('select sid from sessions where sid like ?', (short + '%',)):
                score[sid] = score.get(sid, 0) - 20
                snippets.setdefault(sid, []).append(('exact', '', '"' + e + '" found in this chat'))
    ranked = sorted(score, key=score.get)[:k]
    out = ['# recall: ' + (q or '') + ((' + exact ' + ', '.join(exact)) if exact else ''), '']
    if not ranked:
        out.append('No matching chats.')
    words = [w.lower().rstrip('*') for t in terms for w in re.findall(r'[\w&*-]{3,}', t)] + [e.lower() for e in exact or []]
    for n, sid in enumerate(ranked[:2]):   # inline the best content so the answer needs no extra file reads
        out.extend(context_block(db, sid, words, q, 12 if n == 0 else 6))
    for sid in ranked:
        r = db.execute('select title, first_ts, last_ts, note, transcript, cwd from sessions where sid=?', (sid,)).fetchone()
        nt = db.execute('select title, topics from notes where sid=?', (sid,)).fetchone()
        out.append('## ' + (nt[0] if nt else r[0] or sid) + '  (' + (r[1] or '')[:16] + ' -> ' + (r[2] or '')[:16] + ')')
        out.append('- session: ' + sid + ' | cwd: ' + (r[5] or ''))
        if nt:
            out.append('- topics: ' + nt[1])
        out.append('- note: ' + (r[3] or '(none)'))
        out.append('- text: ' + os.path.join(TEXT, sid + '.txt'))
        for role, ts, snip in snippets.get(sid, [])[:4]:
            out.append('  - [' + role + (' ' + ts[:19] if ts else '') + '] ' + snip.replace('\n', ' '))
        out.append('')
    return '\n'.join(out)


# ---------------------------------------------------------------- hooks

def spawn(args):
    """Start chatmem in a detached background process (survives the hook)."""
    if os.environ.get('CHATMEM_NO_SPAWN') == '1':   # tests
        return
    flags = 0
    if os.name == 'nt':
        flags = 0x00000008 | 0x00000200 | 0x01000000  # DETACHED_PROCESS | NEW_PROCESS_GROUP | BREAKAWAY_FROM_JOB
    cmd = [sys.executable, '-I', os.path.abspath(__file__)] + args
    kw = dict(stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
              cwd=HERE, close_fds=True, env=dict(os.environ, CHATMEM_CHILD='1'))
    try:
        subprocess.Popen(cmd, creationflags=flags, **kw)
    except OSError:
        subprocess.Popen(cmd, creationflags=flags & ~0x01000000, **kw)


def read_hook_input():
    try:
        return json.loads(sys.stdin.read() or '{}')
    except ValueError:
        return {}


def hook_end():
    h = read_hook_input()
    tp = h.get('transcript_path')
    if tp and os.path.exists(tp) and not excluded(os.path.basename(os.path.dirname(tp))):
        spawn(['process', tp, '--wait', '1800'])   # if catch-up holds the chat, wait for it instead of skipping
        log('hook-end %s reason=%s' % (h.get('session_id'), h.get('reason')))


def hook_start():
    h = read_hook_input()
    spawn(['catchup', '--skip', h.get('session_id') or '-', '--limit', '3'])
    text = index_text()
    if text:
        print(json.dumps({'hookSpecificOutput': {'hookEventName': 'SessionStart', 'additionalContext': text}}))
    log('hook-start %s source=%s' % (h.get('session_id'), h.get('source')))


# ---------------------------------------------------------------- main

def main(argv):
    if os.environ.get('CHATMEM_CHILD') == '1' and argv[:1] in (['hook-start'], ['hook-end']):
        return 0   # summary runs never trigger hooks of their own
    if not argv:
        print(__doc__)
        return 1
    cmd, rest = argv[0], argv[1:]

    def opt(name, default=None):
        if name in rest:
            i = rest.index(name)
            v = rest[i + 1]
            del rest[i:i + 2]
            return v
        return default

    def flag(name):
        if name in rest:
            rest.remove(name)
            return True
        return False

    if cmd == 'process':
        try:
            wait = int(opt('--wait', 0))
            print(process(rest[0], summary=not flag('--no-summary'), force=flag('--force'), wait=wait))
        except Exception as e:   # detached runs have no console: the log is the only trace
            log('process error %s %r' % (rest[0], e))
            print('error', e)
            return 1
    elif cmd == 'catchup':
        skip, limit, nos = opt('--skip'), int(opt('--limit', 3)), flag('--no-summary')
        for p, s in catchup(skip, limit, summary=not nos):
            print(s, p)
    elif cmd == 'index':
        print(index_text(int(opt('--n', 12))))
    elif cmd == 'rerender':
        print('re-rendered', rerender())
    elif cmd == 'recall':
        exact = []
        while '--exact' in rest:
            exact.append(opt('--exact'))
        k = int(opt('--k', 6))
        print(recall(rest, exact, k))
    elif cmd == 'hook-start':
        hook_start()
    elif cmd == 'hook-end':
        hook_end()
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    sys.exit(main(sys.argv[1:]))
