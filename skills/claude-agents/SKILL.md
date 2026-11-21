---
name: claude-agents
description: Create or update the user's own Claude Code subagents (Markdown files with YAML frontmatter in ~/.claude/agents/) following the user's conventions - sandbox first, second brain, security, verification checklist, fixed handoff block, automatic delegation. Use when agent-platform-selector chose a Claude Code subagent, or when the user asks to create or improve one of their agents.
---

# Claude Code agents (the user's conventions)

Scope: only the user's own agents in `~/.claude\agents\`. **Never modify the caveman plugin or Claude Code built-in agents.** For Claude API / Agent SDK agents, load the official `claude-api` skill instead.

## File format
```markdown
---
name: kebab-case-name
description: <What it does>. Use PROACTIVELY whenever the user asks to <trigger phrases, in Spanish and English>. <What it does NOT do>.
tools: Read, Write, Edit, Glob, Grep, Bash, PowerShell, WebFetch, WebSearch, Skill[, mcp__server__tool …]
model: <omit to inherit, or sonnet/opus/haiku>
---
<system prompt>
```
- `description` drives automatic delegation: concrete trigger phrases ("crea un flujo"), no `": "` sequences (breaks YAML).
- Give only the tools the job needs; add microsoft-learn MCP tools for Microsoft work.

## Mandatory sections (same as web-dev, power-automate, sharepoint-ps)
1. Role and environment (Windows PowerShell 5.1, versions, paths).
2. **Sandbox first**: files in `~/Sandbox\<project>\`; SharePoint → {{tenant:site-1}} / library `CodSta`; Power Platform → Test environment; exceptions only when the user pastes the link.
3. **Skills to load** table for its domain.
4. **Standards / conventions** of the domain.
5. **Security**: no secrets, no disabled cert checks, minimal personal data.
6. **Default deliverable structure** (folder tree, README).
7. **Verify before finishing** (numbered, checkable steps).
8. **Knowledge base and web**: "Follow section 4 of `~/.claude/CLAUDE.md`": second brain only when the task relates to the user's work, `wiki/_index.md` first, read-only; web allowed without internal data in queries; cite sources.
9. **Final handoff** fixed block (`<THING> READY` with folder, how verified, how to promote).

## Registering it
- Add a row to the delegation table in section 4 of `~/.claude/CLAUDE.md`.
- Agents load at session start: tell the user a new session is needed.
- Draft in `Sandbox\agent-builder\agents\` first; copy to `~/.claude/agents/` only after the user approves.

## Validate
- Frontmatter has `name`, `description`, `tools`; name matches file name; no `": "` in description.
- Every section above present; paths exist.
