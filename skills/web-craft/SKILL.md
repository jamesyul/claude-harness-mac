---
name: web-craft
description: UI quality floor for web interfaces - surface modes, layout, type, color, UX copy, motion, responsive behavior, edge cases, polish and technical audit. Use when building, redesigning, refining, hardening or auditing a website, landing page, dashboard or app screen, together with frontend-design and the stack skills. Text only, runs nothing. Not for native apps, backend work or choosing a framework.
license: Apache-2.0 (see LICENSE and NOTICE.md)
---

# Web craft

Quality rules for web UI. This skill does not choose the visual direction (`frontend-design` does) and does not replace the stack skills. The user's brief, `~/.claude/CLAUDE.md` and the agent's own rules win over anything here.

## 1. Name the surface mode

Choose it from the screen being built, not from the product. A tool's landing page is Persuade; a tool's settings page is Operate.

- **Operate:** the visitor completes a task. App UI, dashboards, admin, settings, tools. Scanability and familiar controls outrank expression. Read `reference/operate.md`.
- **Read:** the visitor understands something. Docs, articles, guides, changelogs. Keep a calm reading column with clear wayfinding; expression stays in the frame around it (header, navigation, section openers). Read the typography and consistency parts of `reference/operate.md`.
- **Persuade:** the visitor decides and acts. Landing pages, marketing, pricing. The opening makes the offer clear and exposes the real action, not a decorative link to it. Commit to the visual direction.
- **Experience:** the visitor is inside the work. Portfolios, galleries, showcases. The work leads from the first viewport and the interface recedes.

## 2. Keep these rules

- **The brief wins.** Honor requested styles, fonts and palettes even when they conflict with a default in these files. Only the accessibility minimums stay fixed.
- **Refinement preserves; redesign replaces.** A refinement keeps the existing identity, behavior, copy and everything outside scope. If the concept itself is wrong, say so and ask. Do not smuggle in a redesign.
- **Ask before changing facts.** Do not rewrite factual copy or add claims without asking.

## 3. Load only what the task needs

| Task | Read |
|---|---|
| Any UI edit, including small ones | `reference/craft-floor.md`, just before editing |
| App UI, dashboards, tools | `reference/operate.md` |
| Structure, spacing, hierarchy | `reference/layout.md` |
| Fonts and type hierarchy | `reference/type.md` |
| Palette, tokens, themes, contrast | `reference/color.md` |
| Labels, errors, empty states | `reference/copy.md` |
| Animation | `reference/motion.md` |
| Other screen sizes or input methods | `reference/responsive.md` |
| Real data, errors, languages, slow networks | `reference/harden.md` |
| Final pass before handoff | `reference/polish.md` |
| Read-only technical report | `reference/audit.md` |

## 4. Report evidence, not intentions

- Verify by looking at the rendered result at the sizes it ships at. Fix what one look shows before looking again.
- jsdom and unit tests cannot see layout, overflow or computed contrast. They do not count as visual checks.
- If no browser is available, do the source checks and list the rest under "needs browser check" in the handoff. Never report a check you did not run.
- For touch gestures, say what produced the evidence (emulated viewport, synthesized touch, which engine, physical device) and what stayed untested.
