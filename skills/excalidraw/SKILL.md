---
name: excalidraw
description: Create editable hand-drawn style diagrams with the official Excalidraw CLI (local, no account) - write Mermaid, convert it to an editable .excalidraw scene the user can open and retouch in Excalidraw, and render PNG or SVG. Use when the user chose Excalidraw for a diagram ("en excalidraw", "hazlo con excalidraw"), wants a diagram they can edit by hand, or gives a .excalidraw file to render. Before any diagram request where the user has not named the tool, ask them first whether to use archify or Excalidraw (see "Choosing the tool").
---

# Excalidraw diagrams

CLI: `@excalidraw/cli` **1.1.2**, pinned in this skill folder (installed 2026-11-20 with `--ignore-scripts`; tested in `~/Sandbox/excalidraw-cli`). Needs Node 22+.

Run it with:

```
node ~/.claude/skills/excalidraw/node_modules/@excalidraw/cli/dist/main.js <command> [options]
```

## Choosing the tool (main session)

When the user asks for a diagram and has not named the tool, ask with `AskUserQuestion` before drawing:
- **archify**: polished interactive HTML page (dark/light, trace motion), exports PNG/SVG/WebM. Best for architecture, presentations, a page to share.
- **Excalidraw**: hand-drawn style, `.excalidraw` file the user edits in Excalidraw, plus PNG/SVG. Best for design sketches, proposals, diagrams the user wants to retouch.

Skip the question only when the user already named one. Subagents cannot ask: the main session asks first and puts the choice in the brief.

## Steps

1. Write the diagram as Mermaid in `<name>.mmd` (flowchart, sequence, class, ER, state, Gantt, quadrant, timeline). Labels in the user's language unless the diagram is for a document in English. Line breaks in a node: `<br/>`.
2. Convert to an editable scene: `... mermaid <name>.mmd --elbow --out <name>.excalidraw`
3. Render: `... render <name>.excalidraw --out <name>.png --scale 2` (or `--out <name>.svg`; `--theme dark`, `--transparent` if asked). `mermaid ... --out x.png` also renders in one step.
4. Look at the PNG with Read before handing it over; fix overlaps or unreadable labels in the `.mmd` and re-run.
5. Give the user the full paths of the `.mmd`, `.excalidraw` and `.png`. They open the `.excalidraw` at excalidraw.com (File > Open) or in the desktop app to edit it; after edits, re-run `render` on the saved file.

Output folder: where the user says; otherwise the project or sandbox folder of the task (never inside this skill folder).

## Rules

- **Local commands only**: `mermaid` and `render`. Do NOT use `login`, `scenes`, `collections`, `workspace`, `logs` or `mcp`: they talk to Excalidraw+ (cloud, paid) and would upload company data. Use them only on the user's explicit order.
- Do not run `excalidraw update`. To upgrade: change the pinned version in `package.json` here, reinstall with `npm install --ignore-scripts` in a sandbox first, test, and log it in `SecondBrain/wiki/_harness-log.md`.
- `--elbow` gives cleaner right-angle arrows for flowcharts; omit it for organic curves.
- Large diagrams (dozens of nodes, e.g. a full 380-action flow) come out unreadable with the Mermaid layout: use Excalidraw for high-level views and keep detailed flow maps on the existing renderers (`render-flow.js`, docs-writer BPMN).
- Hand-drawn style may look informal in formal flow documents for the manager; say so if the diagram is for one.
