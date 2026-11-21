"""vault-search core: section-level BM25 index over the SecondBrain vault (stdlib only).

The vault is only read. The index lives outside the vault (default <local data folder>/vault-search/index.db:
%LOCALAPPDATA% on Windows, ~/Library/Application Support on macOS, ~/.local/share on Linux).
CLI: python vault_search.py index|search|read|neighbors|status ...  (see --help)
"""
import argparse
import io
import os
import re
import sqlite3
import sys
import threading
import time

def _default_vault():
    """~/SecondBrain (Windows name) or ~/SecBrain (repository name), whichever exists."""
    for name in ('SecondBrain', 'SecBrain'):
        p = os.path.expanduser('~/' + name)
        if os.path.isdir(p):
            return p
    return os.path.expanduser('~/SecondBrain')


def _data_dir():
    """Per-user local data folder: %LOCALAPPDATA% (Windows), ~/Library/Application Support (macOS),
    $XDG_DATA_HOME or ~/.local/share (Linux)."""
    if sys.platform == 'win32':
        return os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    if sys.platform == 'darwin':
        return os.path.expanduser('~/Library/Application Support')
    return os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')


VAULT = os.path.abspath(os.environ.get('VAULT_SEARCH_VAULT') or _default_vault())
DB = os.environ.get('VAULT_SEARCH_DB') or os.path.join(_data_dir(), 'vault-search', 'index.db')

ZONES = {'wiki': 'wiki', 'raw': 'raw', 'sessions': 'sessions', 'outputs': 'outputs', '_docs': 'docs', 'private': 'private'}
ZONE_WEIGHT = {'wiki': 1.0, 'outputs': 0.8, 'raw': 0.8, 'sessions': 0.6, 'docs': 0.5, 'private': 1.0}
SMALL = ('wiki', 'outputs', 'raw', 'sessions')      # refreshed before every search
SKIP_DIRS = {'.git', '.obsidian', '.trash', '__pycache__', 'node_modules', '.index', '_templates'}
MAX_CHUNK = 3000        # characters (~750 tokens)
MAX_READ = 16000        # characters (~4000 tokens) returned by read()
MIN_SECTION = 200       # shorter sections are merged into the previous one
META_WEIGHT = 0.5       # wiki pages whose name starts with "_" (index, logs) rank lower
TIER_FACTOR = (1.0, 0.6, 0.3)   # lexical tiers: all terms, all but one, any term (multiplies the BM25 score)
RRF_K = 10              # reciprocal rank fusion constant: low, so a zone's best hit can beat another zone's 5th
# Engines (environment overrides are for benchmarks and rollback; the index must be rebuilt after a change)
DOCS_ENGINE = os.environ.get('VAULT_SEARCH_DOCS_ENGINE', 'tantivy')          # tantivy | sqlite
SEMANTIC = os.environ.get('VAULT_SEARCH_SEMANTIC', '1') == '1'
SEM_ZONES = ('wiki', 'outputs', 'raw', 'sessions', 'private')
SEM_MODEL = 'sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2'    # Apache-2.0, local, 384 dims
SEM_WEIGHT = float(os.environ.get('VAULT_SEARCH_SEM_WEIGHT', '0.5'))   # bench: best MRR at 0.5-0.7
SEM_MIN = float(os.environ.get('VAULT_SEARCH_SEM_MIN', '0.30'))              # cosine below this is noise
TANTIVY_HEAP = int(os.environ.get('VAULT_SEARCH_TANTIVY_HEAP', str(300_000_000)))  # 1 thread; peak 127 MB with x1 docs
INLINE_REFRESH = True   # the MCP server sets False and refreshes in a background thread
STOP = set('''a al and are as at be by de del do does el en es for from how i in is it la las los me mi my of on or por
que qué se the this to un una what why y como cómo con cual cuál donde dónde para pero sobre tengo hay'''.split())

# Same secret patterns as ~/.claude/chatmem/chatmem.py (keep both in sync)
SECRET_KEYS = r'(?:client[_ -]?secret|secret|password|passwd|pwd|api[_ -]?key|access[_ -]?key|token|bearer)'
SECRET_PATTERNS = [
    re.compile(r'(?i)(zohomcp\.[a-z.]+/mcp/)([0-9a-f]{16,})'),
    re.compile(r'(?i)(' + SECRET_KEYS + r'["\']?\s*[:=]\s*["\']?)([^\s"\'<>,;]{8,})'),
    re.compile(r'(?i)(-{1,2}' + SECRET_KEYS.replace('[_ -]', '[-_]?') + r'\s+["\']?)([^\s"\'(\[{<][^\s"\']{7,})'),
    re.compile(r'(?i)(Authorization:\s*(?:Bearer|Basic)\s+)([A-Za-z0-9._~+/=-]{12,})'),
    re.compile(r'(eyJ[A-Za-z0-9_-]{10,}\.)([A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,})'),
    re.compile(r'(?i)([?&](?:sig|code|access_token|refresh_token|client_secret)=)([^&\s"\'<>]{8,})'),
    re.compile(r'(?i)((?:AccountKey|SharedAccessKey|SharedAccessSignature)=)([^;\s"\']{8,})'),
    re.compile(r'(-----BEGIN [A-Z ]*PRIVATE KEY-----)([\s\S]*?-----END [A-Z ]*PRIVATE KEY-----)'),
    re.compile(r'()\b((?:ghp|gho|ghs|github_pat)_[A-Za-z0-9_]{20,}|sk-ant-[A-Za-z0-9_-]{20,}|xox[bpas]-[A-Za-z0-9-]{10,})'),
]
HEADING = re.compile(r'^(#{1,4})\s+(.+?)\s*#*\s*$')
FENCE = re.compile(r'^\s*(```|~~~)')
WIKILINK = re.compile(r'\[\[([^\]|#\n]+)')


def redact(text):
    for p in SECRET_PATTERNS:
        text = p.sub(lambda m: m.group(1) + '[REDACTED]', text)
    return text


# ---------------------------------------------------------------- database

def connect(timeout=30):
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    db = sqlite3.connect(DB, timeout=timeout)
    db.execute('pragma journal_mode=wal')
    db.execute('pragma synchronous=normal')
    db.executescript('''
        create table if not exists files(path text primary key, zone text, mtime real, size integer, title text,
            type text, tags text, updated text, confidence text, review integer);
        create index if not exists files_zone on files(zone);
        create table if not exists chunk_data(id integer primary key, path text, zone text, ord integer,
            title text, heading text, tags text, body text);
        create index if not exists chunk_path on chunk_data(path);
        create index if not exists chunk_zone on chunk_data(zone);
        create table if not exists links(src text, dst text);
        create index if not exists links_src on links(src);
        create index if not exists links_dst on links(dst);
        create table if not exists names(name text, path text);
        create index if not exists names_name on names(name);
        create index if not exists names_path on names(path);
        create table if not exists meta(k text primary key, v text);
        create table if not exists vecs(id integer primary key, zone text, v blob);
        create index if not exists vecs_zone on vecs(zone);
    ''')
    for zone in ZONE_WEIGHT:             # one FTS table per zone: a zone search never filters other zones' rows
        db.execute(f"create virtual table if not exists fts_{zone} using fts5(title, heading, tags, body, "
                   f"content='chunk_data', content_rowid='id', tokenize='porter unicode61 remove_diacritics 2')")
    return db


_local = threading.local()


def conn():
    """One SQLite connection per thread (the MCP server answers tools from worker threads)."""
    c = getattr(_local, 'db', None)
    if c is None or getattr(_local, 'path', None) != DB:
        if c is not None:
            c.close()
        c = _local.db = connect()
        _local.path = DB
    return c


def fts_of(zone):
    return 'fts_' + zone


def engine_of(zone):
    """Lexical engine of a zone: SQLite FTS5 for the small, often edited zones; Tantivy for the large _docs."""
    return DOCS_ENGINE if zone == 'docs' else 'sqlite'


# ---------------------------------------------------------------- Tantivy (docs) and embeddings, loaded lazily

_tantivy = {}


def tantivy_dir():
    return os.path.join(os.path.dirname(DB), 'tantivy-docs')


def tantivy_index(create=False):
    """The Tantivy docs index of the current DB location (one per process). Only the indexer creates it
    (create=True); a search on a missing index gets None, so the reindex trigger in refresh() stays intact."""
    d = tantivy_dir()
    if d not in _tantivy:
        if not create and not os.path.isdir(d):
            return None
        import tantivy
        sb = tantivy.SchemaBuilder()
        sb.add_integer_field('id', stored=True, indexed=True)
        sb.add_text_field('path', stored=False, tokenizer_name='raw')
        for f in ('title', 'heading', 'tags', 'body'):
            sb.add_text_field(f, stored=False, tokenizer_name='vs')
        os.makedirs(d, exist_ok=True)
        idx = tantivy.Index(sb.build(), path=d, reuse=True)
        idx.register_tokenizer('vs', tantivy.TextAnalyzerBuilder(tantivy.Tokenizer.simple())
                               .filter(tantivy.Filter.lowercase()).filter(tantivy.Filter.ascii_fold())
                               .filter(tantivy.Filter.stemmer('english')).build())
        _tantivy[d] = idx
    return _tantivy[d]


_model = {}


def models_dir():
    return os.environ.get('VAULT_SEARCH_MODELS') or os.path.join(os.path.dirname(DB), 'models')


# int8 ONNX export of SEM_MODEL (dynamic quantization, 118 MB) and the model's own SentencePiece vocabulary (5 MB).
# Measured here: HF `tokenizers` needs ~250 MB resident for the 250k-token vocabulary, `sentencepiece` ~43 MB, with
# identical token ids on the text of all 1,490 vault sections; the int8 session ~133 MB against ~330 MB for the fp16 export.
SEM_REPO = os.environ.get('VAULT_SEARCH_SEM_REPO', 'Xenova/paraphrase-multilingual-MiniLM-L12-v2')
SEM_ONNX = os.environ.get('VAULT_SEARCH_SEM_ONNX', 'onnx/model_quantized.onnx')
SPM_REPO, SPM_FILE = SEM_MODEL, 'sentencepiece.bpe.model'
SEM_ID = f'{SEM_REPO}/{SEM_ONNX}'   # stored in meta: vectors of another model are rebuilt
SEM_MAX_TOKENS = 128    # the model's input limit


def embedder():
    """(tokenizer, ONNX session, input names), loaded once. ONNX Runtime directly (no fastembed at run time).
    Measured here: ORT_ENABLE_ALL 22 ms per query / ~620 MB resident; ORT_DISABLE_ALL 82 ms / ~576 MB. The memory
    arena stays off so indexing batches do not grow the process. unload_idle_model() frees it after SEM_IDLE."""
    with _model_lock:                        # a search and the refresh thread may both ask for the first load
        if 'm' not in _model:
            _model['m'] = _load_model()
        return _model['m']


_model_lock = threading.Lock()
ALLOW_DOWNLOAD = False   # only `index` may download the model; searches stay offline (no network wait if missing)


def _load_model():
    """Read the cached model files; download them only when ALLOW_DOWNLOAD (CLI `index`)."""
    os.environ.setdefault('HF_HUB_DISABLE_TELEMETRY', '1')
    import warnings
    warnings.filterwarnings('ignore', message='.*symlinks.*')
    import onnxruntime as ort
    import sentencepiece as spm
    from huggingface_hub import hf_hub_download

    def fetch(repo, name):
        try:                                 # offline after the first download
            return hf_hub_download(repo, name, cache_dir=models_dir(), local_files_only=True)
        except Exception:
            if not ALLOW_DOWNLOAD:
                raise
            return hf_hub_download(repo, name, cache_dir=models_dir())
    sp = spm.SentencePieceProcessor(model_file=fetch(SPM_REPO, SPM_FILE))
    so = ort.SessionOptions()
    so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    so.enable_cpu_mem_arena = False
    so.intra_op_num_threads = 2
    sess = ort.InferenceSession(fetch(SEM_REPO, SEM_ONNX), so, providers=['CPUExecutionProvider'])
    return sp, sess, [i.name for i in sess.get_inputs()]


def token_ids(sp, text):
    """XLM-R ids from SentencePiece: <s>=0 <pad>=1 </s>=2 <unk>=3, pieces shifted by 1 (fairseq offset)."""
    pieces = [i + 1 if i else 3 for i in sp.encode(text)]
    return [0] + pieces[:SEM_MAX_TOKENS - 2] + [2]


SEM_IDLE = int(os.environ.get('VAULT_SEARCH_SEM_IDLE', '600'))   # seconds; 0 = keep the model loaded


def unload_idle_model():
    """Free the model (~480 MB resident) after SEM_IDLE seconds without use; the next search reloads it (~3 s).
    Each Claude Code session runs its own server, so an idle session should not keep the model."""
    with _model_lock:
        if SEM_IDLE and 'm' in _model and time.time() - _model.get('last', 0) > SEM_IDLE:
            _model.clear()
            import gc
            gc.collect()
            return True
    return False


def embed(texts, batch=32):
    """float32 unit vectors, one row per text (mean pooling over the attention mask)."""
    import numpy as np
    sp, sess, inputs = embedder()
    _model['last'] = time.time()
    out = []
    for i in range(0, len(texts), batch):
        seqs = [token_ids(sp, t) for t in texts[i:i + batch]]
        width = max(len(q) for q in seqs)
        ids = np.array([q + [1] * (width - len(q)) for q in seqs], dtype=np.int64)      # pad with <pad> = 1
        mask = np.array([[1] * len(q) + [0] * (width - len(q)) for q in seqs], dtype=np.int64)
        feed = {'input_ids': ids, 'attention_mask': mask}
        if 'token_type_ids' in inputs:
            feed['token_type_ids'] = np.zeros_like(ids)
        hidden = sess.run(None, feed)[0]
        m = mask[..., None].astype(np.float32)
        out.append((hidden * m).sum(axis=1) / np.maximum(m.sum(axis=1), 1e-9))
    v = np.concatenate(out).astype(np.float32)
    v /= np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
    return v


# ---------------------------------------------------------------- parsing

def zone_of(rel):
    parts = rel.split('/')
    if len(parts) == 1:
        return 'wiki'                      # root notes (CLAUDE.md, README.md)
    return ZONES.get(parts[0])


def frontmatter(text):
    """(dict, body) for a simple YAML front matter block; values stay strings or lists of strings."""
    if not text.startswith('---'):
        return {}, text
    end = re.search(r'\n---[ \t]*(\n|$)', text[3:])
    if not end:
        return {}, text
    block, body = text[3:3 + end.start()], text[3 + end.end():]
    meta, key = {}, None
    for line in block.splitlines():
        m = re.match(r'^([A-Za-z_][\w-]*):\s*(.*)$', line)
        if m:
            key, val = m.group(1).lower(), m.group(2).strip()
            if val.startswith('[') and val.endswith(']'):
                meta[key] = [v.strip().strip('"\'') for v in val[1:-1].split(',') if v.strip()]
            else:
                meta[key] = val.strip('"\'')
        elif key and re.match(r'^\s+-\s+', line):
            if not isinstance(meta.get(key), list):
                meta[key] = []
            meta[key].append(re.sub(r'^\s+-\s+', '', line).strip().strip('"\''))
    return meta, body


def as_list(v):
    return v if isinstance(v, list) else ([v] if v else [])


def sections(body):
    """Yield (heading_path, text) per Markdown section; headings inside code fences are ignored."""
    stack, buf, in_fence = [], [], False
    for line in body.splitlines():
        if FENCE.match(line):
            in_fence = not in_fence
        m = None if in_fence else HEADING.match(line)
        if m:
            yield ' > '.join(h for _, h in stack), '\n'.join(buf).strip()
            level = len(m.group(1))
            stack = [(lv, h) for lv, h in stack if lv < level] + [(level, m.group(2).strip())]
            buf = []
        else:
            buf.append(line)
    yield ' > '.join(h for _, h in stack), '\n'.join(buf).strip()


def split_long(text):
    if len(text) <= MAX_CHUNK:
        return [text]
    out, cur = [], ''
    for para in re.split(r'\n\s*\n', text):
        while len(para) > MAX_CHUNK:            # one huge paragraph (tables, code)
            if cur:
                out.append(cur)
                cur = ''
            out.append(para[:MAX_CHUNK])
            para = para[MAX_CHUNK:]
        if len(cur) + len(para) + 2 > MAX_CHUNK and cur:
            out.append(cur)
            cur = ''
        cur = (cur + '\n\n' + para) if cur else para
    if cur:
        out.append(cur)
    return out


def parse_file(full, rel, zone):
    with io.open(full, encoding='utf-8', errors='replace') as f:
        text = f.read()
    meta, body = frontmatter(text)
    stem = os.path.splitext(os.path.basename(rel))[0]
    h1 = re.search(r'^#\s+(.+)$', body, re.M)
    title = str(meta.get('title') or (h1.group(1).strip() if h1 else stem))
    aliases = as_list(meta.get('aliases'))
    tags = ' '.join(as_list(meta.get('tags')) + aliases)
    title_col = ' '.join(dict.fromkeys([stem, title]))
    chunks = []
    for heading, sec in sections(body):
        if heading == title or heading.startswith(title + ' > '):
            heading = heading[len(title) + 3:]          # the H1 repeats the title: drop it
        if not sec:
            continue
        if zone != 'docs':
            sec = redact(sec)
        if len(sec) < MIN_SECTION and chunks and len(chunks[-1][3]) + len(sec) < MAX_CHUNK:
            prev = chunks[-1]                            # tiny section: append it to the previous one
            chunks[-1] = (prev[0], prev[1], prev[2], prev[3] + '\n\n' + (heading.split(' > ')[-1] + ': ' if heading else '') + sec)
            continue
        for piece in split_long(sec):
            chunks.append((title_col, heading, tags, piece))
    links = [] if zone == 'docs' else sorted({l.strip().lower() for l in WIKILINK.findall(body)})
    names = {stem.lower(), title.lower()} | {a.lower() for a in aliases}
    info = (title, str(meta.get('type') or ''), tags, str(meta.get('updated') or meta.get('date') or ''),
            str(meta.get('confidence') or ''), 1 if str(meta.get('review') or '').lower() == 'true' else 0)
    return info, chunks, links, names


# ---------------------------------------------------------------- indexing

def scan(zone):
    """{rel_path: (mtime, size)} of the .md files of a zone on disk (os.scandir: cached stats on Windows)."""
    out = {}
    if zone == 'wiki':
        for e in os.scandir(VAULT):
            if e.is_file() and e.name.lower().endswith('.md'):
                st = e.stat()
                out[e.name] = (st.st_mtime, st.st_size)
    folder = next(k for k, v in ZONES.items() if v == zone)
    stack = [(os.path.join(VAULT, folder), folder)]
    while stack:
        top, rel = stack.pop()
        try:
            entries = list(os.scandir(top))
        except OSError:
            continue
        for e in entries:
            if e.is_dir(follow_symlinks=False):
                if e.name not in SKIP_DIRS and not e.name.startswith('.'):
                    stack.append((e.path, rel + '/' + e.name))
            elif e.name.lower().endswith('.md'):
                st = e.stat()
                out[rel + '/' + e.name] = (st.st_mtime, st.st_size)
    return out


def drop(db, path, zone):
    if engine_of(zone) == 'sqlite':
        fts = fts_of(zone)
        for row in db.execute('select id, title, heading, tags, body from chunk_data where path=?', (path,)).fetchall():
            db.execute(f"insert into {fts}({fts}, rowid, title, heading, tags, body) values('delete', ?, ?, ?, ?, ?)", row)
    db.execute('delete from vecs where id in (select id from chunk_data where path=?)', (path,))
    db.execute('delete from chunk_data where path=?', (path,))
    for t, col in (('files', 'path'), ('links', 'src'), ('names', 'path')):
        db.execute(f'delete from {t} where {col}=?', (path,))


def add(db, path, zone, mtime, size, pending):
    """Store one note; sections for Tantivy and for embeddings are queued in `pending` and written by refresh()."""
    info, chunks, links, names = parse_file(os.path.join(VAULT, path), path, zone)
    db.execute('insert into files values(?,?,?,?,?,?,?,?,?,?)', (path, zone, mtime, size) + info)
    fts = fts_of(zone)
    for n, (title, heading, tags, body) in enumerate(chunks):
        cid = db.execute('insert into chunk_data(path, zone, ord, title, heading, tags, body) values(?,?,?,?,?,?,?)',
                         (path, zone, n, title, heading, tags, body)).lastrowid
        if engine_of(zone) == 'sqlite':
            db.execute(f'insert into {fts}(rowid, title, heading, tags, body) values(?,?,?,?,?)',
                       (cid, title, heading, tags, body))
        else:
            pending['tantivy'].append((cid, path, title, heading, tags, body))
        if SEMANTIC and zone in SEM_ZONES:
            pending['vec'].append((cid, f'{title} > {heading}: {body}'))
    db.executemany('insert into links values(?,?)', [(path, l) for l in links])
    db.executemany('insert into names values(?,?)', [(n, path) for n in names if n])


TANTIVY_COMMIT_EVERY = int(os.environ.get('VAULT_SEARCH_COMMIT_EVERY', '10000'))   # sections; SQLite commits at
# the same points, so both stores stay consistent, an interrupted run resumes there, and the retry buffer (the
# operations since the last commit) stays small whatever the size of _docs


class TantivyBatch:
    """One Tantivy writer per refresh of the docs zone. Operations since the last commit are kept, so a failed add
    or commit (the 'index writer was killed ... io::Error' seen on this laptop) is retried once with a new writer.
    The retry runs after the except block: inside it the traceback still holds the dead writer and its lock."""

    def __init__(self):
        self.w, self.ops, self.docs = None, [], 0

    def _writer(self):
        if self.w is None:
            self.w = tantivy_index(create=True).writer(heap_size=TANTIVY_HEAP, num_threads=1)
        return self.w

    def _apply(self, ops):
        import tantivy
        w = self._writer()
        for op in ops:
            if op[0] == 'del':
                w.delete_documents_by_term('path', op[1])
            else:
                cid, path, title, heading, tags, body = op[1]
                w.add_document(tantivy.Document(id=cid, path=path, title=title, heading=heading, tags=tags, body=body))

    def add(self, deletes, docs):
        ops = [('del', p) for p in deletes] + [('add', d) for d in docs]
        self.ops += ops
        self.docs += len(docs)
        failed = False
        try:
            self._apply(ops)
        except Exception:
            failed = True
        if failed:
            self._retry()

    def due(self):
        return self.docs >= TANTIVY_COMMIT_EVERY

    def commit(self):
        if not self.ops:
            return
        failed = False
        try:
            self._writer().commit()
        except Exception:
            failed = True
        if failed:
            self._retry()
            self._writer().commit()        # a second failure propagates: refresh() leaves SQLite uncommitted
        self.ops, self.docs = [], 0

    def _retry(self):
        w, self.w = self.w, None
        if w is not None:
            try:
                w.rollback()
            except Exception:
                pass
        del w
        import gc
        gc.collect()                       # drop the dead writer so its directory lock is released
        time.sleep(1)
        self._apply(self.ops)              # a second failure propagates: refresh() leaves SQLite uncommitted

    def close(self):
        if self.w is not None:
            self.commit()
            self.w.wait_merging_threads()
            self.w = None


_sem_down = {'until': 0.0, 'logged': False}


def semantic_ok():
    """False while the embedding model is failing (missing files, blocked download, ONNX error): lexical only."""
    return SEMANTIC and time.time() >= _sem_down['until']


def semantic_failed(e):
    _sem_down['until'] = time.time() + 300          # retry in 5 min
    _embed_due.update(SEM_ZONES)                    # sections may be left without vectors: check again later
    if not _sem_down['logged']:
        print(f'vault-search: semantic layer off for now ({type(e).__name__}: {e}); lexical search only', file=sys.stderr)
        _sem_down['logged'] = True


def flush(db, zone, pending, changed_paths, tb):
    """Write the queued embeddings (SQLite) and Tantivy documents of one zone."""
    if pending['vec'] and semantic_ok():
        ids, texts = zip(*pending['vec'])
        try:
            vecs = embed(list(texts))
        except Exception as e:             # sections stay without vectors; refresh() embeds them when the model works
            semantic_failed(e)
        else:
            _sem_down['logged'] = False
            db.executemany('insert or replace into vecs values(?,?,?)', [(i, zone, v.tobytes()) for i, v in zip(ids, vecs)])
            db.execute('insert or replace into meta values(?, ?)', ('vecver:' + zone, str(time.time_ns())))
    if tb is not None and (changed_paths or pending['tantivy']):
        tb.add(changed_paths, pending['tantivy'])
    pending['vec'].clear()
    pending['tantivy'].clear()


def refresh(db, zones, verbose=False):
    """Bring the index in line with the disk for the given zones. Returns (changed, removed)."""
    changed = removed = 0
    if SEMANTIC:
        row = db.execute("select v from meta where k='sem_model'").fetchone()
        if not row or row[0] != SEM_ID:     # vectors from another model are not comparable: embed again
            db.execute('delete from vecs')
            db.execute("insert or replace into meta values('sem_model', ?)", (SEM_ID,))
            db.commit()
            _embed_due.update(SEM_ZONES)
    for zone in zones:
        disk = scan(zone)
        known = {p: (m, s) for p, m, s in db.execute('select path, mtime, size from files where zone=?', (zone,))}
        gone = [p for p in known if p not in disk]
        if engine_of(zone) == 'tantivy' and known and not os.path.isdir(tantivy_dir()):
            known = {}                     # Tantivy index missing (new engine or deleted): reindex the zone
        todo = [p for p, v in disk.items() if known.get(p) != v]
        if not todo and not gone:
            if zone in _embed_due:         # only after start, a model change or a model failure: no query otherwise
                embed_missing(db, zone)
            continue                       # nothing else to write: do not take the write lock
        tb = TantivyBatch() if engine_of(zone) == 'tantivy' else None
        pending, batch = {'tantivy': [], 'vec': []}, []
        for n, p in enumerate(gone + todo, 1):
            drop(db, p, zone)
            batch.append(p)
            if p in disk:
                try:
                    add(db, p, zone, *disk[p], pending)
                except OSError:
                    continue
            if n % 500 == 0:
                flush(db, zone, pending, batch, tb)
                batch = []
                if tb is None or tb.due():
                    if tb is not None:
                        tb.commit()
                    db.commit()
                if verbose:
                    print(f'  {zone}: {n}/{len(todo) + len(gone)}', file=sys.stderr)
        flush(db, zone, pending, batch, tb)
        if tb is not None:
            tb.close()
        db.execute('insert or replace into meta values(?, ?)', ('indexed:' + zone, time.strftime('%Y-%m-%d %H:%M:%S')))
        db.execute('insert or replace into meta values(?, ?)', ('vecver:' + zone, str(time.time_ns())))
        db.commit()
        embed_missing(db, zone)
        changed, removed = changed + len(todo), removed + len(gone)
    return changed, removed


_embed_due = set(SEM_ZONES)     # zones whose "sections without vectors" check is due (start, model change, failure)


def embed_missing(db, zone):
    """Embed the sections of a zone that have no vector (new model, earlier model failure, index built without the
    semantic layer). Only those sections, not the whole zone."""
    if not (semantic_ok() and zone in SEM_ZONES):
        return
    missing = db.execute('select c.id, c.title, c.heading, c.body from chunk_data c left join vecs v '
                         'on v.id = c.id where c.zone=? and v.id is null', (zone,)).fetchall()
    if missing:
        flush(db, zone, {'tantivy': [], 'vec': [(i, f'{t} > {h}: {b}') for i, t, h, b in missing]}, [], None)
        db.commit()
    if semantic_ok():                      # flush() may have switched the layer off: then keep the check due
        _embed_due.discard(zone)


def watched(rel):
    """Zone of a vault-relative path if a file event on it matters (an .md note of a small zone), else None."""
    low = rel.replace(os.sep, '/').lower()
    zone = zone_of(low)
    if zone not in SMALL + ('private',) or not low.endswith('.md'):
        return None
    if any(p in SKIP_DIRS or p.startswith('.') for p in low.split('/')[:-1]):
        return None
    return zone


def _exact_stat(full):
    """(mtime, size) of a file whose name is on disk with this exact spelling, else None. NTFS is case-insensitive:
    after a case-only rename, os.stat still finds the old spelling, so the parent folder listing decides."""
    folder, name = os.path.split(full)
    try:
        for e in os.scandir(folder):
            if e.name == name and e.is_file():
                st = e.stat()
                return (st.st_mtime, st.st_size)
    except OSError:
        pass
    return None


def refresh_paths(db, rels, zones):
    """Index only the given vault-relative paths (from file-system events), in the given zones. Cost depends on the
    number of changed files, not on the vault size. Returns the number of notes added, changed or removed."""
    by_zone = {}
    for rel in rels:
        rel = rel.replace(os.sep, '/')
        zone = watched(rel)
        if zone in zones:
            by_zone.setdefault(zone, set()).add(rel)
    changed = 0
    for zone, paths in by_zone.items():
        pending, batch = {'tantivy': [], 'vec': []}, []
        for p in sorted(paths):
            row = db.execute('select mtime, size from files where path=?', (p,)).fetchone()
            cur = _exact_stat(os.path.join(VAULT, p))
            if cur:                        # case-only rename (X.md <-> x.md): drop the row with the old spelling
                for (other,) in db.execute('select path from files where lower(path) = lower(?) and path <> ?', (p, p)).fetchall():
                    drop(db, other, zone)
                    batch.append(other)
                    row = None
            if (row and cur and tuple(row) == cur) or (row is None and cur is None):
                continue                   # unchanged, or created and deleted again
            drop(db, p, zone)
            batch.append(p)
            if cur:
                try:
                    add(db, p, zone, *cur, pending)
                except OSError:
                    pass
            changed += 1
        if batch:
            pending['vec'].clear()         # keywords first: searchable now, even while the model (re)loads
            db.execute('insert or replace into meta values(?, ?)', ('indexed:' + zone, time.strftime('%Y-%m-%d %H:%M:%S')))
            db.execute('insert or replace into meta values(?, ?)', ('vecver:' + zone, str(time.time_ns())))
            db.commit()
            embed_missing(db, zone)        # then the vectors of the new sections
    return changed


class Watcher:
    """File-system events for the small zones (watchdog; ReadDirectoryChangesW on Windows). Cost when nothing
    changes: none (no scan). Changed notes are queued and indexed with refresh_paths(); a created, deleted or moved
    folder asks for a full scan. Events outside the indexed notes (_docs, .git, .obsidian, sessions/.index) are ignored."""

    def __init__(self):
        self.paths, self.full = set(), False
        self.lock, self.wake = threading.Lock(), threading.Event()
        self.observer = None

    def start(self):
        try:
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer
        except ImportError:
            return False
        me = self

        class Handler(FileSystemEventHandler):
            def on_any_event(self, e):
                if e.event_type not in ('created', 'modified', 'deleted', 'moved'):
                    return
                for p in (e.src_path, getattr(e, 'dest_path', '') or ''):
                    if not p:
                        continue
                    rel = os.path.relpath(p, VAULT).replace(os.sep, '/')
                    if rel.startswith('..'):
                        continue
                    if e.is_directory:
                        parts = rel.lower().split('/')
                        if e.event_type != 'modified' and zone_of(rel.lower() + '/x.md') in SMALL + ('private',) \
                                and not any(q in SKIP_DIRS or q.startswith('.') for q in parts):
                            me.mark(full=True)
                    elif watched(rel):
                        me.mark(rel)
        try:
            obs = Observer()
            obs.schedule(Handler(), VAULT, recursive=True)
            obs.start()
        except Exception as e:
            print(f'vault-search: file watcher unavailable ({e}); polling instead', file=sys.stderr)
            return False
        self.observer = obs
        return True

    def mark(self, rel=None, full=False):
        with self.lock:
            if full:
                self.full = True
            else:
                self.paths.add(rel)
        self.wake.set()

    def take(self):
        """(paths, full) queued since the last call. The wake flag is cleared first, so an event that arrives
        while the caller is indexing wakes the next round instead of being lost."""
        self.wake.clear()
        with self.lock:
            paths, full = self.paths, self.full
            self.paths, self.full = set(), False
        return paths, full

    def alive(self):
        """False when the observer or one of its emitter threads died (watchdog 6 does not restart them: an
        exception in the handler or an OSError from ReadDirectoryChangesW ends the thread silently)."""
        obs = self.observer
        return obs is not None and obs.is_alive() and all(e.is_alive() for e in getattr(obs, 'emitters', []))

    def stop(self):
        if self.observer is not None:
            self.observer.stop()
            self.observer.join(timeout=5)
            self.observer = None


# ---------------------------------------------------------------- search

MAX_TERMS = 8           # longer queries keep their first 8 distinct terms


def query_words(q):
    words = [w.replace('"', '') for w in re.findall(r'[\w][\w.\-]*', q.lower()) if len(w) > 1 and w not in STOP]
    return list(dict.fromkeys(words))[:MAX_TERMS]


def sqlite_lexical(db, zone, words, limit):
    """Chunk ids, best first, in relaxation tiers: 0 = all terms (AND), 1 = all but one term (AND), 2 = any term (OR).
    AND tiers read only rows holding every term, so their cost tracks the matches, not the corpus. OR runs only when
    the AND tiers found too little (for docs: nothing). The tier multiplies the BM25 score (TIER_FACTOR)."""
    fts = fts_of(zone)
    sql = f'select rowid, bm25({fts}, 4.0, 3.0, 2.0, 1.0) s from {fts} where {fts} match ? order by s limit ?'
    found = {}

    def run(terms, op, tier):
        for rowid, s in db.execute(sql, (f' {op} '.join(f'"{w}"' for w in terms), limit)):
            found.setdefault(rowid, s * TIER_FACTOR[tier])        # bm25 < 0: lower = better

    run(words, 'AND', 0)
    if not found:
        # Terms absent from this zone (e.g. Spanish words in the English docs) empty every AND tier and would force
        # the costly OR tier: drop them and retry. Probed only here, so plain matching queries pay nothing.
        present = [w for w in words if db.execute(f'select 1 from {fts} where {fts} match ? limit 1', (f'"{w}"',)).fetchone()]
        if not present:
            return []
        if present != words:
            words = present
            run(words, 'AND', 0)
    if len(words) >= 3 and len(found) < limit:
        for i in range(len(words)):
            run(words[:i] + words[i + 1:], 'AND', 1)
    if len(words) > 1 and (not found if zone == 'docs' else len(found) < limit):
        run(words, 'OR', 2)
    return sorted(found, key=found.get)


def docs_consistency(db):
    """(docs sections in SQLite, documents in Tantivy): equal when both stores agree."""
    n_sql = db.execute("select count(*) from chunk_data where zone='docs'").fetchone()[0]
    idx = tantivy_index()
    if idx is None:
        return n_sql, 0
    idx.reload()
    return n_sql, idx.searcher().num_docs


def tantivy_lexical(words, limit):
    """Chunk ids, best first: all terms (AND), then any term (OR) to fill up. Block-max WAND keeps both cheap."""
    idx = tantivy_index()
    if idx is None:                        # docs not indexed yet: `index --zone docs` builds it
        return []
    idx.reload()
    s = idx.searcher()
    text = ' '.join(f'"{w}"' for w in words)
    out = []
    for conj in (True, False):
        q = idx.parse_query(text, ['title', 'heading', 'tags', 'body'],
                            field_boosts={'title': 4.0, 'heading': 3.0, 'tags': 2.0, 'body': 1.0},
                            conjunction_by_default=conj)
        for _, addr in s.search(q, limit).hits:
            cid = s.doc(addr)['id'][0]
            if cid not in out:
                out.append(cid)
        if len(out) >= limit or len(words) == 1:
            break
    return out[:limit]


_matrix = {}


def semantic(db, zone, qvec, limit):
    """Chunk ids, best first, by cosine similarity (numpy over the zone's vectors, cached per process)."""
    import numpy as np
    # Cache key: a version written by every refresh that touches the zone (also from another process), so an edited
    # page whose section ids are reused never keeps its old vectors.
    ver = db.execute('select v from meta where k=?', ('vecver:' + zone,)).fetchone()
    key = (ver[0] if ver else '',) + tuple(db.execute('select count(*), max(id) from vecs where zone=?', (zone,)).fetchone())
    if not key[1]:
        return []
    cached = _matrix.get((DB, zone))
    if not cached or cached[0] != key:
        rows = db.execute('select id, v from vecs where zone=?', (zone,)).fetchall()
        ids = np.array([r[0] for r in rows])
        mat = np.frombuffer(b''.join(r[1] for r in rows), dtype=np.float32).reshape(len(rows), -1)
        cached = _matrix[(DB, zone)] = (key, ids, mat)
    _, ids, mat = cached
    sims = mat @ qvec
    top = np.argsort(-sims)[:limit]
    return [int(ids[i]) for i in top if sims[i] >= SEM_MIN]


def make_snippet(body, words, n=28):
    toks = body.split()
    stems = [w[:max(4, len(w) - 2)] for w in words]
    pos = next((i for i, t in enumerate(toks) if any(s in t.lower() for s in stems)), 0) if stems else 0
    start = max(0, pos - n // 3)
    return ('... ' if start else '') + ' '.join(toks[start:start + n]) + (' ...' if start + n < len(toks) else '')


def scope_zones(scope):
    if scope == 'all':
        return ['wiki', 'outputs', 'raw', 'sessions', 'docs']
    if scope == 'docs':
        return ['docs']
    if scope not in ('wiki', 'raw', 'sessions', 'outputs', 'private'):
        raise ValueError('scope must be wiki, raw, sessions, outputs, docs, all or private')
    return [scope]


_last_refresh = {}


def refresh_small(db, zones):
    """File-time check of the small zones (at most every 2 s); on a lock conflict search the current index."""
    stale = [z for z in zones if z in SMALL + ('private',) and time.time() - _last_refresh.get(z, 0) > 2]
    if not stale:
        return
    try:
        db.execute('pragma busy_timeout=2000')
        refresh(db, stale)
        for z in stale:
            _last_refresh[z] = time.time()
    except sqlite3.OperationalError:
        db.rollback()              # another indexer holds the lock: search the current index
        for z in stale:            # and do not wait for the lock again on every search
            _last_refresh[z] = time.time() + 30
    finally:
        db.execute('pragma busy_timeout=30000')


def search(query, scope='wiki', k=8, db=None):
    """Hybrid search: per zone a lexical list (SQLite FTS5 or Tantivy) and, for the small zones, a semantic list;
    all lists fused with weighted reciprocal rank fusion, then page penalties and at most 2 sections per page."""
    k = max(1, min(int(k), 20))
    zones = scope_zones(scope)
    db = db or conn()
    if INLINE_REFRESH:
        refresh_small(db, zones)
    words = query_words(query)
    limit = k * 6
    qvec = None
    if semantic_ok() and query.strip() and any(z in SEM_ZONES for z in zones):
        try:
            qvec = embed([query])[0]
            _sem_down['logged'] = False
        except Exception as e:             # model missing or broken: answer with the lexical lists only
            semantic_failed(e)
    lists = []                                  # (weight, ids best first, kind)
    for zone in zones:
        if words:
            if engine_of(zone) == 'tantivy':
                ids = tantivy_lexical(words, limit)
            else:
                ids = sqlite_lexical(db, zone, words, limit)
            lists.append((ZONE_WEIGHT[zone], ids, 'lex'))
        if qvec is not None and zone in SEM_ZONES:
            lists.append((ZONE_WEIGHT[zone] * SEM_WEIGHT, semantic(db, zone, qvec, limit), 'sem'))
    fused, kinds = {}, {}
    for weight, ids, kind in lists:
        for rank, cid in enumerate(ids, 1):
            fused[cid] = fused.get(cid, 0.0) + weight / (RRF_K + rank)
            kinds.setdefault(cid, set()).add(kind)
    if not fused:
        return []
    hits = []
    marks = ','.join('?' * len(fused))
    sql = ('select c.id, c.path, c.zone, c.heading, c.body, f.type, f.updated, f.confidence, f.review '
           f'from chunk_data c join files f on f.path = c.path where c.id in ({marks})')
    for cid, path, zone, heading, body, typ, upd, conf, review in db.execute(sql, list(fused)):
        score = fused[cid] * (0.85 if review or conf == 'low' else 1.0)
        if os.path.basename(path).startswith('_') or '/' not in path:     # index, logs, root README/CLAUDE
            score *= META_WEIGHT
        hits.append(dict(path=path, zone=zone, heading=heading, score=score, match='+'.join(sorted(kinds[cid])),
                         snippet=make_snippet(body, words), type=typ, updated=upd, confidence=conf,
                         review=bool(review)))
    hits.sort(key=lambda h: -h['score'])
    out, per_page = [], {}
    for h in hits:
        if per_page.get(h['path'], 0) < 2:
            per_page[h['path']] = per_page.get(h['path'], 0) + 1
            out.append(h)
        if len(out) == k:
            break
    return out


def format_hits(query, scope, hits, ms):
    lines = [f'vault_search "{query}" scope={scope}: {len(hits)} results ({ms} ms)']
    for n, h in enumerate(hits, 1):
        tag = ' · '.join(x for x in (h['type'], h['updated'] and 'updated ' + h['updated'],
                                     h['confidence'] and 'conf ' + h['confidence'],
                                     'REVIEW' if h['review'] else '', h.get('match', '')) if x)
        lines.append(f"{n}. {h['path']}" + (f" § {h['heading']}" if h['heading'] else '') + (f'  [{tag}]' if tag else ''))
        lines.append('   ' + h['snippet'])
    if not hits:
        lines.append('No match. Try other words (English and Spanish), a wider scope, or read wiki/_index.md.')
    return '\n'.join(lines)


# ---------------------------------------------------------------- read / neighbors / status

def resolve(path, allow_private=False):
    rel = path.replace('\\', '/').lstrip('/')
    if rel.lower().startswith('secondbrain/'):
        rel = rel[len('secondbrain/'):]
    full = os.path.abspath(os.path.join(VAULT, rel))
    if os.path.commonpath([full, VAULT]) != VAULT:
        raise ValueError('path is outside the vault')
    rel = os.path.relpath(full, VAULT).replace('\\', '/')
    parts = rel.lower().split('/')            # NTFS is case-insensitive: compare in lower case
    zone = zone_of(rel.lower())
    if not rel.lower().endswith('.md') or zone is None or any(p in SKIP_DIRS or p.startswith('.') for p in parts[:-1]):
        raise ValueError('only .md notes of the indexed zones can be read: ' + rel)
    if zone == 'private' and not allow_private:
        raise ValueError('private/ is only read with private=true')
    if not os.path.isfile(full):
        raise ValueError('no such file in the vault: ' + rel)
    return full, rel


def read(path, heading=None, private=False):
    full, rel = resolve(path, private)
    with io.open(full, encoding='utf-8', errors='replace') as f:
        text = f.read()
    meta, body = frontmatter(text)
    secs = list(sections(body))
    if heading:
        want = heading.lower().strip()
        picked = [(h, t) for h, t in secs if want in h.lower()]
        if not picked:
            return f'{rel}: no section matches "{heading}". Sections:\n' + '\n'.join('- ' + h for h, _ in secs if h)
        out = '\n\n'.join(f'## {h}\n{t}' for h, t in picked)
    else:
        out = text
    if zone_of(rel) != 'docs':
        out = redact(out)
    head = f'# {rel}\n'
    if len(out) > MAX_READ:
        outline = '\n'.join('- ' + h for h, _ in secs if h)
        return head + out[:MAX_READ] + f'\n\n[truncated at {MAX_READ} characters; read one section with heading=...]\nSections:\n' + outline
    return head + out


def neighbors(path, private=False):
    _, rel = resolve(path, private)
    db = conn()
    visible = (lambda p: True) if private else (lambda p: zone_of(p.lower()) != 'private')

    def paths_for(name):
        return [p for (p,) in db.execute('select path from names where name=?', (name,)) if visible(p)]
    out_links = []
    for (dst,) in db.execute('select dst from links where src=? order by dst', (rel,)):
        found = paths_for(dst)
        out_links.append(found[0] if found else dst + ' (no page)')
    my_names = [n for (n,) in db.execute('select name from names where path=?', (rel,))]
    in_links = sorted({s for n in my_names for (s,) in db.execute('select src from links where dst=?', (n,))
                       if visible(s)} - {rel})
    return (f'# {rel}\nLinks to ({len(out_links)}):\n' + '\n'.join('- ' + p for p in out_links) +
            f'\nLinked from ({len(in_links)}):\n' + '\n'.join('- ' + p for p in in_links))


def status():
    db = conn()
    lines = [f'index: {DB} ({os.path.getsize(DB) / 1e6:.1f} MB)', f'vault: {VAULT}']
    for zone, files, chunks in db.execute('select f.zone, count(distinct f.path), count(c.id) from files f '
                                          'left join chunk_data c on c.path = f.path group by f.zone order by f.zone'):
        when = db.execute('select v from meta where k=?', ('indexed:' + zone,)).fetchone()
        vec = db.execute('select count(*) from vecs where zone=?', (zone,)).fetchone()[0]
        lines.append(f'- {zone}: {files} files, {chunks} sections' + (f', {vec} vectors' if vec else '') +
                     f', engine {engine_of(zone)}, last change indexed {when[0] if when else "never"}')
    if DOCS_ENGINE == 'tantivy' and os.path.isdir(tantivy_dir()):
        size = sum(os.path.getsize(os.path.join(tantivy_dir(), f)) for f in os.listdir(tantivy_dir()))
        n_sql, n_tv = docs_consistency(db)
        lines.append(f'tantivy docs index: {tantivy_dir()} ({size / 1e6:.1f} MB), {n_tv} documents for {n_sql} '
                     f'docs sections' + ('' if n_sql == n_tv else '  <-- MISMATCH: run index --zone docs'))
    lines.append('semantic: ' + ('on, ' + SEM_ID if SEMANTIC else 'off'))
    return '\n'.join(lines)


# ---------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('index')
    p.add_argument('--zone', action='append', choices=list(ZONE_WEIGHT), help='default: all zones except private')
    p.add_argument('--rebuild', action='store_true')
    p.add_argument('--quiet', action='store_true')
    p = sub.add_parser('search')
    p.add_argument('query')
    p.add_argument('--scope', default='wiki')
    p.add_argument('-k', type=int, default=8)
    p = sub.add_parser('read')
    p.add_argument('path')
    p.add_argument('--heading')
    p.add_argument('--private', action='store_true')
    p = sub.add_parser('neighbors')
    p.add_argument('path')
    p.add_argument('--private', action='store_true')
    sub.add_parser('status')
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if a.cmd == 'index':
        global ALLOW_DOWNLOAD
        ALLOW_DOWNLOAD = True
        if a.rebuild and os.path.exists(DB):
            try:
                for suffix in ('', '-wal', '-shm'):
                    if os.path.exists(DB + suffix):
                        os.remove(DB + suffix)
                if os.path.isdir(tantivy_dir()):
                    import shutil
                    shutil.rmtree(tantivy_dir())
            except PermissionError:
                sys.exit('index is in use (the MCP server holds it open): close Claude Code sessions and retry --rebuild')
        t = time.time()
        changed, removed = refresh(connect(), a.zone or ['wiki', 'outputs', 'raw', 'sessions', 'docs'], not a.quiet)
        if not a.quiet:
            print(f'indexed {changed} files, removed {removed}, {time.time() - t:.1f} s')
    elif a.cmd == 'search':
        t = time.time()
        hits = search(a.query, a.scope, a.k)
        print(format_hits(a.query, a.scope, hits, int((time.time() - t) * 1000)))
    elif a.cmd == 'read':
        print(read(a.path, a.heading, a.private))
    elif a.cmd == 'neighbors':
        print(neighbors(a.path, a.private))
    else:
        print(status())


if __name__ == '__main__':
    main()
