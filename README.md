# claude-harness-mac

The Claude Code harness of the macOS machine: `~/.claude` is a git working copy of this private repository.
It is the macOS counterpart of `jamesyul/claude-harness` (the Windows laptop's `~/.claude`), installed from it with
company values replaced by `{{tenant:...}}` placeholders. Never make it public.

| Path | What |
|---|---|
| `CLAUDE.md` | global rules (Windows rules + a macOS platform note at the end) |
| `agents/`, `skills/` | custom agents and skills |
| `hooks/` | SharePoint and Power Platform guards, `capture-prompt.js`, `harness-report.js`, `notify-ntfy.ps1` (needs `hooks/ntfy.json`, never tracked) |
| `chatmem/` | chat memory (`chatmem.py`, `chatmem.json` for this machine) |
| `vault-search/` | MCP search server of the vault (the `.venv` is not tracked) |
| `settings.json`, `settings.local.json`, `custom_bar.sh` | Claude Code settings and the status line of this machine |

Related repositories:

- Vault: `~/SecBrain` -> `jamesyul/SecBrain-Mac` (private; `~/SecondBrain` is a symlink to it). Not linked to the
  Windows vault `jamesyul/SecBrain`.
- Installers and backups: `jamesyul/claude-harness-extras` (`install.js`: guards, vault-search, memory;
  `install-harness.js`: brings changes from a `jamesyul/claude-harness` clone, with `--scrub` for placeholders).

## Restore on a new Mac

```
git clone git@github.com:jamesyul/claude-harness-mac.git ~/.claude-new   # then move its files into ~/.claude
git clone git@github.com:jamesyul/SecBrain-Mac.git ~/SecBrain && ln -s ~/SecBrain ~/SecondBrain
python3.13 -m venv ~/.claude/vault-search/.venv   # Intel Mac: Python 3.13 (onnxruntime 1.22.0)
~/.claude/vault-search/.venv/bin/pip install -r ~/.claude/vault-search/requirements.lock
claude mcp add vault-search -s user -e VAULT_SEARCH_VAULT=$HOME/SecBrain -- ~/.claude/vault-search/.venv/bin/python ~/.claude/vault-search/server.py
```

Hook commands in `settings.json` use absolute paths of this machine (fnm default node alias, python3).

## Update

Commit and push after each deliberate harness change (also logged in the vault's `wiki/_harness-log.md`).
