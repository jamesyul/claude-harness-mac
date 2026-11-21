# vault-search

Local, read-only MCP server that searches the SecondBrain vault by section with a hybrid engine:
keywords (BM25) plus meaning (multilingual embeddings), fused with reciprocal rank fusion.
Search cost depends on how many sections match, not on the vault size (`bench/scale.md`).

## Parts

| Part | What |
|---|---|
| `vault_search.py` | core and CLI: scan, section split, index, search, read, neighbors, status |
| `server.py` | MCP stdio server (`mcp==2.3.0`); background thread with the file watcher; idle model unload |
| SQLite (`index.db`) | the store: files, sections and their text, links, names, vectors; FTS5 BM25 for wiki, raw, sessions, outputs, private |
| Tantivy (`tantivy-docs/`) | BM25 for `_docs` only (`tantivy==0.27.0`); created and written only by the indexer (`index --zone docs`); a search on a missing index returns no docs hits |
| Embeddings | `paraphrase-multilingual-MiniLM-L12-v2` (Apache-2.0): int8 ONNX export `Xenova/paraphrase-multilingual-MiniLM-L12-v2` (`onnx/model_quantized.onnx`, 118 MB) run with `onnxruntime==1.31.0`, tokenized with the model's own `sentencepiece.bpe.model` (`sentencepiece==0.2.2`); vectors for wiki, raw, sessions, outputs, private (not `_docs`). A model change re-embeds all vectors automatically |
| Models | `models/` next to the index (`VAULT_SEARCH_MODELS` overrides); downloaded once from Hugging Face, then offline |

Index location: `%LOCALAPPDATA%\vault-search\` on Windows, `~/Library/Application Support/vault-search/` on macOS,
`~/.local/share/vault-search/` on Linux (sandbox: `vault-search-sandbox`), outside the vault. Default vault: `~/SecondBrain`, else `~/SecBrain`. The vault is never written.
Dependencies are pinned in `requirements.lock` (installed in `.venv`).

## Tools

| Tool | Use |
|---|---|
| `vault_search(query, scope="wiki", k=8)` | ranked sections: path, heading, snippet, type / updated / confidence / REVIEW / match (`lex`, `sem`, `lex+sem`) |
| `vault_read(path, heading="", private=false)` | one section (preferred) or the page, capped at ~4,000 tokens |
| `vault_neighbors(path, private=false)` | `[[links]]` out and in |
| `vault_status()` | index size, files / sections / vectors and engine per zone, Tantivy size, semantic model |

Scopes: `wiki` (wiki + root notes), `raw`, `sessions`, `outputs`, `docs` (`_docs`, English only: use English terms),
`all` (everything except `private`), `private` (explicit only). A plain Spanish question works on the small zones.

## Ranking

1. Per zone, a lexical list: SQLite FTS5 tiers (all terms AND, then all but one, then OR only to fill up; for `docs`
   only when the AND tiers found nothing; terms absent from the zone are dropped before the OR) with the tier as a
   multiplier on BM25 (1.0 / 0.6 / 0.3); or, for `docs`, Tantivy (AND, then OR to fill up). BM25 field weights:
   title 4, heading 3, tags/aliases 2, body 1. Queries keep their first 8 distinct terms.
2. Per small zone, a semantic list: cosine similarity >= 0.30 against the zone's vectors (numpy, cached per process).
3. Weighted reciprocal rank fusion, k = 10: zone weight (wiki 1.0, raw and outputs 0.8, sessions 0.6, docs 0.5),
   semantic lists x0.5. Then page penalties: `_*` pages and root notes x0.5, `review: true` or `confidence: low` x0.85.
   At most 2 sections per page. The output gives the order, not the numbers.

## Freshness

- MCP server: a file watcher (`watchdog==6.0.0`, ReadDirectoryChangesW on Windows) queues changed notes of wiki,
  raw, sessions and outputs (and `private` once the CLI has indexed it); about 0.3 s after a save the note is indexed
  and embedded (`refresh_paths`): **saved -> searchable ~0.4 s**, and an unchanged vault costs nothing (no scan).
  A full file-time check still runs every 10 min (missed events: sleep, git pull of the vault) and after an error.
  A new, deleted or moved folder in those zones triggers a full check. If the watcher cannot start, or its thread
  dies (watchdog does not restart it), the server restarts it once and otherwise polls every 3 s. Keywords of an
  edited note are committed before its vectors, so it is searchable at once even while the model reloads. Measured (`tests/watch_bench.py`): polling check 11.6 ms on the real vault (548 notes), 99 ms on a
  synthetic 5,000-note vault; a watcher round with no changes 1.5 microseconds whatever the size.
- CLI: `search` checks inline (at most every 2 s).
- `_docs`: `index --zone docs` (only changed files; after promotion an async `SessionStart` hook runs it).
- If the index is locked by another writer, the check backs off and searches use the current index.

## Indexing memory and resume

- `_docs` is indexed with one Tantivy writer (1 thread, heap ceiling 300 MB) and commits every 10,000 sections in
  both stores. Measured peak working set of the whole indexer (`tests/index_memory.py`): 126 MB for the real
  `_docs` (405k sections), 350 MB for x5 identical copies (2.0 M sections).
- Resumable: a run stopped at any point keeps everything up to its last commit; the next run continues (x5 test:
  stopped after 120 s with 73,000 files done, the second run indexed the other 113,875). `vault_status` and
  `docs_consistency()` show whether SQLite and Tantivy hold the same number of docs sections.
- `tests/run_scale_x10.ps1`: the x10 test for the user to run outside Claude Code (it writes `bench/scale-x10-final.md`).

## Memory

Measured on the real MCP server process: ~75 MB without the model, ~290 MB with it (was ~620 MB with the fp16
export and the HF `tokenizers` vocabulary, which alone took ~250 MB). Each Claude Code session runs its own server. It loads on
the first semantic search (~1 s with the int8 model), or when the background thread embeds a changed note, and is freed after `VAULT_SEARCH_SEM_IDLE` seconds without use (default 600;
0 = keep it). Without the model the server takes under ~100 MB. Tantivy indexing uses one thread and a 300 MB heap ceiling
(`VAULT_SEARCH_TANTIVY_HEAP`); see "Indexing memory and resume".

## Failures

- Embedding model missing or broken: searches fall back to keywords only (one stderr line), sections wait without
  vectors and are embedded when the model works again (retry after 5 min).
- Tantivy writer failure: retried once with a new writer; a second failure aborts the refresh and SQLite is not
  committed, so the next run redoes the same files.

## Privacy

`private/` stays out of every scope except an explicit `private`; `vault_read` / `vault_neighbors` refuse it without
`private=true` (case-insensitive). `vault_read` only opens `.md` notes of the indexed zones, never dot folders.
Secret patterns (same list as chatmem) are redacted before indexing and on read. Network: only the one-time model
download from Hugging Face (telemetry off); nothing else.

SharePoint guard: `vault-search` is in `mcpExemptServers` of `~/.claude/hooks/sharepoint-sandbox.json` (user
decision 2026-11-08) because it is local, read-only and never calls SharePoint. Condition: any change that adds
network calls or write actions to this server removes it from that list first.

## Configuration (environment)

`VAULT_SEARCH_DB`, `VAULT_SEARCH_VAULT`, `VAULT_SEARCH_MODELS`, `VAULT_SEARCH_DOCS_ENGINE` (`tantivy` | `sqlite`),
`VAULT_SEARCH_SEMANTIC` (`1` | `0`), `VAULT_SEARCH_SEM_WEIGHT` (0.5), `VAULT_SEARCH_SEM_MIN` (0.30),
`VAULT_SEARCH_SEM_IDLE` (600), `VAULT_SEARCH_TANTIVY_HEAP` (300000000), `VAULT_SEARCH_COMMIT_EVERY` (10000). Rebuild the index after changing an engine.

## Commands

```
# Windows: .venv\Scripts\python.exe   macOS/Linux: .venv/bin/python
.venv\Scripts\python.exe vault_search.py index [--zone wiki ...] [--rebuild] [--quiet]
.venv\Scripts\python.exe vault_search.py search "query" [--scope wiki] [-k 8]
.venv\Scripts\python.exe vault_search.py read "wiki/concepts/DOCCON.md" [--heading Flows] [--private]
.venv\Scripts\python.exe vault_search.py neighbors "wiki/concepts/DOCCON.md" [--private]
.venv\Scripts\python.exe vault_search.py status
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_core.py"
.venv\Scripts\python.exe tests\test_server.py
.venv\Scripts\python.exe bench\run_bench.py [--skip-baseline]
```

Results: `bench/results.md` (v1 vs current method), `bench/phases-v2.md` (A/B/C), `bench/scale.md` (x10 tests),
`bench/integration.md` (headless Claude Code run, guards). Spikes: `tests/tantivy_spike.py`, `tests/scale_distinct.py`,
`tests/potion_spike.py`.

## Notes

- Guards: the SharePoint guard checks the tool arguments (queries without URLs or with the {{tenant:site-1}} URL pass; a query
  with a non-sandbox SharePoint URL is denied). Promotion step 4b proposes adding `vault-search` to `mcpExemptServers`.
- `index --rebuild` fails with a clear message while an MCP server holds the index open.
- Rollback: `claude mcp remove vault-search -s user`, revert the CLAUDE.md and agent lines, delete the index folder.
