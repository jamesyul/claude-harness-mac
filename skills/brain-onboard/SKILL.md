---
name: brain-onboard
description: Sets up the second brain (Obsidian vault at ~/SecondBrain) for a new company or a new laptop - creates private/ (company.md, people.json, tenant-map.json), installs the tenant filter and asks the user for the company values the wiki needs (sandbox site, test environment, roles). Use when the user says "nueva empresa", "empiezo en otra empresa", "new company", "onboard the brain", "configura el cerebro en este portátil", when private/ is missing, or invokes /brain-onboard.
---

# Onboard: new company or new laptop

Vault: `~/SecondBrain`. Rules: vault `CLAUDE.md`, section "Privacy: what reaches GitHub".

`private/` is local only and belongs to one company. The wiki (patterns) is shared across companies. Company values
reach GitHub only as placeholders `{{tenant:<kind>-<n>}}`; `wiki/_placeholders.md` says what each one means.

## Workflow

1. **State.** Check `private/company.md`, `private/tenant-map.json`, `.tools/tenant_filter.py` and
   `git config filter.tenant.process`.
   - `private/` of another org still there: ask the user whether this is a new company. Never delete `private/`
     yourself: the user deletes it (it is company data).
   - New laptop, same company, `private/` lost: the wiki shows placeholders after a clone. Ask the user for the
     values again (step 4) or restore `~\Backups\tenant-map.json` if it exists.
2. **Company.** Ask (AskUserQuestion, in Spanish) for: a short org id (e.g. `acme`), the SharePoint tenant
   name(s), the corporate email domain(s), the sandbox site and library, the Test and production environments.
   Write `private/company.md`:
   ```
   # Active company
   - org: <id>
   - since: YYYY-MM-DD
   - SharePoint tenant names: ...
   - Email domains: ...
   - Sandbox site / library: ...
   - Test environment: ...
   - Production environment: ...
   ```
   Create `private/people.json` (`{"org": "<id>", "people": []}`) and `private/_corrections.md`
   (`| Date | What | Old -> New |`).
3. **Filter.** Seed the map and install the filter (PowerShell, full Python path; plain `python` is the Store stub):
   ```powershell
   $py = '~/AppData\Local\Python\pythoncore-3.14-64\python.exe'
   $v  = '~/SecondBrain'
   & $py -I "$v\.tools\tenant_filter.py" seed --map "$v\private\tenant-map.json" --repo $v --name <tenant> --email-domain <domain>
   & "$v\.tools\install.ps1" -VaultPath $v
   ```
   If the Python path differs on this laptop, pass `-PythonPath`.
4. **Roles to fill.** Read `wiki/_placeholders.md`. The meanings of the previous org's placeholders (sandbox
   site, test environment, Doc Control administrator...) are the checklist: ask the user for the equivalent in the
   new company, one AskUserQuestion per group, and mark what does not exist as `n/a` in `company.md`. New values get
   new placeholders when first committed; then set their meaning:
   `& $py -I "$v\.tools\tenant_filter.py" describe --map "$v\private\tenant-map.json" <id> --meaning "<role>" --org <org>`
   People: add `{"names": [...], "meaning": "<role>"}` to `private/people.json` and their names to the map with
   `seed --person "<name>"`.
5. **Outside the vault.** Remind the user, and help only with their yes (the hooks ask before these edits):
   `~/.claude/CLAUDE.md` (sandbox site, Test environment), `~/.claude/hooks/sharepoint-sandbox.json` and
   `~/.claude/hooks/powerplatform-test.json` still point to the previous company.
6. **Close.** Regenerate the legend
   (`legend --map "$v\private\tenant-map.json" "$v\wiki\_placeholders.md"`), log the change in `wiki/_log.md`
   (no company values in it) and report what was filled and what is still unknown.

## Rules

- Company values only in `private/`; personal life never in the vault.
- Pages of the previous org stay as examples (`org: <old id>`); do not rewrite them.
