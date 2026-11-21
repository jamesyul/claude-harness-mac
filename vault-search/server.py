"""vault-search MCP server (stdio). Read-only tools over the SecondBrain index built by vault_search.py."""
import sys
import threading
import time

from mcp.server import MCPServer
from mcp.types import ToolAnnotations

import vault_search as vs

READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
REFRESH_EVERY = 3       # polling fallback: seconds between file-time checks when the file watcher is unavailable
FULL_SCAN_EVERY = 600   # with the watcher: a full file-time check every 10 min catches missed events (sleep, git)
DEBOUNCE = 0.3          # editors save in several writes: wait a moment after the first event
IDLE_TICK = 30          # with no events, wake up this often for the idle model unload

server = MCPServer(
    name='vault-search',
    instructions=('Search the user\'s SecondBrain vault (Obsidian). Use vault_search first, then vault_read on the '
                  'best sections only. Hybrid search: keywords plus meaning, so a plain question in Spanish works; '
                  'add the key technical terms (names, errors, cmdlets) as written in English. For scope docs '
                  '(official documentation, English only) use English terms. Scopes: wiki (default), raw, sessions, '
                  'outputs, docs, all (everything except private), private (only on explicit need). Read-only.'),
)


def _refresher():
    """Background index maintenance; searches never wait for it. With the file watcher, changed notes are indexed
    about DEBOUNCE s after they are saved and an unchanged vault costs nothing; a full check runs every
    FULL_SCAN_EVERY s. Without the watcher (not installed, failed to start), it polls every REFRESH_EVERY s."""
    db, watcher = None, vs.Watcher()
    watching = watcher.start()
    last_full, force_full, restarts = 0.0, False, []
    while True:
        try:
            if watching and not watcher.alive():   # watcher thread died: restart it, up to 3 times in 10 min
                watcher.stop()
                restarts = [t for t in restarts if time.time() - t < FULL_SCAN_EVERY] + [time.time()]
                if len(restarts) <= 3:
                    print('vault-search: file watcher stopped; restarting it', file=sys.stderr)
                    watcher = vs.Watcher()
                    watching = watcher.start()
                else:
                    watching = False
                force_full = True              # events may have been lost meanwhile
                if not watching:
                    print(f'vault-search: polling every {REFRESH_EVERY} s instead', file=sys.stderr)
            vs.unload_idle_model()             # the model loads on the first semantic search, frees after idle
            paths, full = watcher.take()
            do_full = not watching or full or force_full or time.time() - last_full > FULL_SCAN_EVERY
            if do_full or paths:               # no SQLite work at all when nothing changed
                if db is None:
                    db = vs.connect()          # inside the loop: a missing or locked index is retried, not fatal
                db.execute('pragma busy_timeout=2000')
                zones = list(vs.SMALL)
                if db.execute("select 1 from files where zone='private' limit 1").fetchone():
                    zones.append('private')    # only when the user indexed private/ with the CLI
                if do_full:
                    vs.refresh(db, zones)      # also covers the queued paths
                    last_full, force_full = time.time(), False
                else:
                    vs.refresh_paths(db, paths, zones)
        except Exception as e:                 # a locked index or a file being written: a full check next round
            force_full = True
            try:
                if db is not None:
                    db.rollback()
            except Exception:                  # broken connection: reconnect next round
                db = None
            print(f'vault-search refresh: {e}', file=sys.stderr)
        if watching:
            if watcher.wake.wait(IDLE_TICK):
                time.sleep(DEBOUNCE)
        else:
            time.sleep(REFRESH_EVERY)


def _safe(fn):
    try:
        return fn()
    except ValueError as e:
        return 'Error: ' + str(e)


@server.tool(annotations=READ_ONLY, structured_output=False)
def vault_search(query: str, scope: str = 'wiki', k: int = 8) -> str:
    """Hybrid ranked search over the vault, by section: keywords (BM25) plus meaning (multilingual embeddings) on the
    notes, keywords only on docs. Returns path, section, short snippet and page metadata.

    query: key terms in English and Spanish, e.g. "flow flujo DOCCON approval aprobación".
    scope: wiki | raw | sessions | outputs | docs | all | private. k: results, 1-20.
    """
    def run():
        t = time.time()
        hits = vs.search(query, scope, k)
        return vs.format_hits(query, scope, hits, int((time.time() - t) * 1000))
    return _safe(run)


@server.tool(annotations=READ_ONLY, structured_output=False)
def vault_read(path: str, heading: str = '', private: bool = False) -> str:
    """Read one page of the vault, or only the sections whose heading contains `heading` (preferred).

    path: vault-relative path as returned by vault_search, e.g. "wiki/solutions/X.md".
    Long pages are cut at about 4,000 tokens and list their sections.
    """
    return _safe(lambda: vs.read(path, heading or None, private))


@server.tool(annotations=READ_ONLY, structured_output=False)
def vault_neighbors(path: str, private: bool = False) -> str:
    """Pages a vault page links to ([[links]]) and pages that link to it."""
    return _safe(lambda: vs.neighbors(path, private))


@server.tool(annotations=READ_ONLY, structured_output=False)
def vault_status() -> str:
    """Index location, size and per-zone file and section counts with the last indexing time."""
    return _safe(vs.status)


if __name__ == '__main__':
    vs.INLINE_REFRESH = False
    threading.Thread(target=_refresher, name='vault-search-refresh', daemon=True).start()
    server.run()
