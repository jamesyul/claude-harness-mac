---
name: brain-save
description: Saves what was solved or learned in the current session, or text/link/screenshot the user pastes, into the second brain (raw/ of the Obsidian vault at ~/SecondBrain). Use when the user says "save this", "save it to the brain/vault/wiki", "note this down", "guarda esto", "guárdalo en el cerebro", "apunta esto", or invokes /brain-save.
---

# Save: session → raw/

Vault: `~/SecondBrain`

Write the file in English, even if the session or pasted material is in another language. Keep error messages and code verbatim.

## Workflow

1. Identify what to save: whatever the user points to, or if unspecified, the reusable parts of the current session (problem, cause, fix, scripts, decisions, lessons). If the scope is unclear, ask in one line.
2. Write `raw/YYYY-MM-DD - <short title>.md` with:
   ```
   ---
   origin: claude-session | pasted | ticket | web
   date: YYYY-MM-DD
   ---
   ```
   followed by the content: context, problem, literal error, steps, complete scripts, outcome, and anything left pending. Faithful to what happened, nothing invented. Include relevant failed attempts (they prevent repeating them).
2b. **If what is saved is an error** (with or without its fix), name the file `raw/YYYY-MM-DD - Error - <short title>.md` and use these fields so ingest can build the solution page:
   ```
   - Title:
   - Error: <literal message>
   - Date seen: YYYY-MM-DD
   - Environment: <Test / Production / {{tenant:site-1}}, versions>
   - Tools: <PowerShell 5.1, PnP.PowerShell 1.12, Power Automate, ...>
   - Project affected: <flow / script / ticket>
   - Context: <when it happens>
   - Cause: <verified, or "unverified: ...">
   - Failed attempts: <what was tried and why it failed, or "none">
   - Solution: <fix + how it was verified, or "not solved">
   ```
   An `ERROR RECORD` block returned by a custom agent is saved the same way (one file per error), with `origin: agent-<name>`.
3. Images or screenshots: copy them to `raw/assets/` (local only, never pushed) and reference them with `![[name]]`.
3b. Privacy (vault `CLAUDE.md`, "Privacy: what reaches GitHub"): write people as roles; personal life (housing, own
   pay or banks, own HR self-service, health, family) is never saved, so tell the user in one line and leave it out.
4. Redact secrets as `[REDACTED]`.
5. Run `/brain-ingest` right away on the files just saved (do not ask; user rule 2026-10-05). Other pending files in `raw/` are left alone unless the user asks for them.
