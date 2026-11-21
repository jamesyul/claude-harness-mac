---
name: flow-doc
description: Write the "<Flow> Details" document of a Power Automate cloud flow from the Word template the user names first - the user's Flow Template.docx (header, owner block, 14 sections, Annex A-D (+ optional E), exactly like their own flow documents) or any other .docx template (inspected and filled by the IDs of its headings, tables, paragraphs and content controls) - with a BPMN-style diagram, built with Python (no Word automation) and saved to the user's Documentation folder. Use when the user asks to document a flow or to issue a new version of a flow document ("documenta este flujo", "haz el documento del flujo", "nueva versión del documento del flujo", "flow details document"). Used by the docs-writer agent. Reads flow exports only; never changes flows.
---

# flow-doc

Produces `<DEPT>[_<SUBDEPT>]-<FlowNamePascalCase>_V<nn>_Details_<YYYYMMDD>.docx` from a flow export, in the form of the user's canonical example `assets/examples/DM_DOCCON-ApprovalSignature&ReleaseDoc_V01_Details_20260715.pdf`. The .docx is a modern Word document (no Compatibility Mode). The PDF is exported by the user from Word (File > Save as PDF) when wanted.

Requirements: Python 3 with `python-docx` (`python -m pip install --user python-docx`; brings `lxml`), Microsoft Edge (diagram PNG), Poppler `pdftoppm` (only to render a PDF the user exported). **Never start or control Word** (no COM, no `winword.exe`): Word COM saving hangs on this machine (see `scripts/_archive/README.md`).

## Files

| Path | Use |
|---|---|
| `assets/Flow Template.docx` | the user's template (never edit; the fill script only reads it) |
| `assets/examples/*.pdf` | the 7 finished documents (form reference and side-by-side comparison) |
| `references/style-guide.md` | **read first**: tone, rules per section, BPMN catalogue, canonical decisions |
| `references/examples.md` | short snippets per section |
| `references/section-map.md` | where each part comes from (export, wiki, Microsoft Learn, user) |
| `references/content-schema.md` | format of `content.json` and `diagram.json` |
| `references/department-defaults.md` | owner block defaults (confirm with the user every time) |
| `scripts/inspect_template.py` | any .docx template → `template-map.json` + `template-outline.txt` (IDs, placeholders, profile `flow-template` / `custom`) |
| `scripts/fill_template.py` | `content.json` keyed by template IDs + a `custom` template → `.docx` (python-docx, reuses the `fill_flowdoc.py` helpers) |
| `scripts/extract_flow.py` | export → `flow-facts.json` + `flow-outline.txt` |
| `scripts/render_bpmn.py` | `diagram.json` → `bpmn.svg/html/png` (Edge headless) |
| `scripts/fill_flowdoc.py` | `content.json` + template → `.docx` (python-docx, a few seconds) |
| `scripts/check_doc.py` | structural checks on the `.docx` (`--template-map`: checks of the template's profile); renders PDF pages only when `--pdf` is given |
| `scripts/deliver_doc.py` | copies the finished `.docx` to the Documentation folder, never overwrites |
| `scripts/_archive/Fill-FlowDoc.ps1` | old Word COM filler, reference only (do not run) |

`<skill>` below = the folder of this file.

## Method

0. **Template (always first).** The user names the template: their `assets/Flow Template.docx` (when it exists on this machine) or another .docx template (a finished document is not a template: ask for the one it was made from). If it is not in the brief, ask (NEEDS INPUT) before anything else. Copy it to `<work>\template.docx` and run
   ```powershell
   python "<skill>\scripts\inspect_template.py" "<work>\template.docx" --out "<work>"
   ```
   `profile: flow-template` → steps 1-9 below unchanged, with `--template "<work>\template.docx"` in step 7. `profile: custom` → steps 1-3 and 6 as below; in step 4 ask what `template-outline.txt` needs and the flow cannot answer; in step 5 write `content.json` in the custom format (`references/content-schema.md`, "Custom templates") so that every placeholder, heading and table of the map is filled, replaced or removed on purpose; in step 7 build with
   ```powershell
   python "<skill>\scripts\fill_template.py" "<work>\content.json" --template "<work>\template.docx" --out-dir "<work>"
   ```
   and in step 8 always pass `--template-map "<work>\template-map.json"` to `check_doc.py`.
1. **Input.** Get the flow export: package `.zip` (best: includes connection accounts), unpacked package folder, or `definition.json` (e.g. `SecondBrain\raw\assets\<flow>\definition.json`). Work folder: `~/Sandbox\docs-writer\<file_base>\`.
2. **Facts.**
   ```powershell
   python "<skill>\scripts\extract_flow.py" "<export>" --out "<work>"
   # package parts given separately: --manifest <manifest.json> --connections-map <connectionsMap.json>
   ```
   Read `flow-outline.txt` (whole tree) and `flow-facts.json` (parameters, expressions, limits, literals, connections, flowId, tenantId).
3. **Context.** Second brain, read-only: `wiki/_index.md`, the flow page in `wiki/projects/`, `DOCCON` / `HR`, `Power Automate Connections` (accounts), related flows. Verify platform claims on Microsoft Learn (connector tier, permissions, enum values) and note the URL.
4. **Ask (NEEDS INPUT)** before writing: owner block (defaults from `department-defaults.md` to confirm), version (V<nn>) and release date, business purpose if the wiki has none, connection accounts missing from the export, library names for unknown GUIDs, change text for V02+, the SharePoint link of the diagram (optional).
5. **Write `content.json`** section by section with `style-guide.md` + `examples.md`. Every action and the trigger must be named at least once (section 7, 10, Annex A or text). No `[TO CONFIRM]` left at the end.
6. **Diagram.** Write `diagram.json` (nodes = the Annex D node table, same IDs) and run
   ```powershell
   python "<skill>\scripts\render_bpmn.py" "<work>\diagram.json" --out "<work>\diagram"
   ```
   Look at `bpmn.png`; fix overlaps with `col`/`row`, `side`, `via`. Fallback if the diagram cannot be made readable: Annex D with legend + nodes tables only, and tell the user.
7. **Build.**
   ```powershell
   python "<skill>\scripts\fill_flowdoc.py" "<work>\content.json" --out-dir "<work>"
   ```
   Prints one line per stage and `DOCX: <path>`; takes a few seconds. It never touches Word and never modifies the template.
8. **Check.**
   ```powershell
   python "<skill>\scripts\check_doc.py" "<work>\<file_base>.docx" --facts "<work>\flow-facts.json" --template-map "<work>\template-map.json" --out "<work>\check.txt"
   ```
   All lines PASS (XML parts, compatibility mode 15, no updateFields, unique w14:paraId, placeholders, 100% of actions named; `flow-template`: Title/Revision properties, both headers, heading order, revision row, file name, Annex D picture; `custom`: template headings kept in order, Title, diagram picture). Every WARN explained in the handoff. Fix `content.json` and rebuild until clean. No page render is possible without a PDF: if the user exports one from Word and gives it back, add `--pdf "<pdf>"`, open `<work>\pages\page-*.png` and compare with the canonical example pages.
9. **Deliver.** When the checks pass, save the finished document to the user's Documentation folder:
   ```powershell
   python "<skill>\scripts\deliver_doc.py" "<work>\<file_base>.docx"
   # default --dest: ~/OneDrive - {{tenant:company-101}}\Desktop\Documentation
   ```
   It never overwrites: an existing file of the same name gets a ` (2)`, ` (3)` … copy instead; report that. Only the `.docx` goes there (work files stay in the sandbox). Tell the user to open it in Word and export the PDF (File > Save as PDF) when wanted.

## Rules

- The template the user named decides the form: `flow-template` → the canonical example and the rules below; `custom` → the template's own sections, tables and fields (the header / section 13 / Annex A / file name rules below are `flow-template` rules unless the user asks for them).
- Form from the canonical example (`flow-template`); facts only from the export, the wiki, Microsoft Learn or the user.
- Both headers identical (Name, Rev, Release Date, Type, Trigger). Release Date = revision row date = file name date.
- Keep section 13 "Flows & Scripts Related" as in the template: one row per related flow or script (user decision 2026-09-29). Annex A has two columns. "Codding" kept.
- Include connection account emails, flow ID and tenant ID (user decision). No passwords, secrets, tokens, client secrets or keys: redact them if they appear in the export.
- No "OD-nn" observations.
- Keep URLs, tenant/environment IDs out of command lines (sandbox guard hooks); they live in `content.json` / `diagram.json`.

## Build decisions (fill_flowdoc.py)

- **Modern format:** `compatibilityMode` set to 15 in `settings.xml`, so Word opens the file as a normal document (no Compatibility Mode banner). The template asset itself stays in mode 14.
- **Fields:** the template has no TOC; its only fields are PAGE / NUMPAGES in the footers, which Word recalculates when it lays out the pages. `updateFields` is therefore **not** set (it would make Word ask "update the fields?" on every open).
- **Properties:** Title = header Name, custom Revision = header Rev; author and last modified by = `docs-writer`, created = modified = build time, save count 1, keywords empty (the template's author, editor, count and "template" keyword are not carried over). Word sets the user as last modified by on the next save.
- **Row tables:** values missing in a row (or an empty list) clear the template text; more values than columns stop the build with an error naming the table and row. Markup markers pair within one line; an unclosed marker is dropped.
- **Formatting of replaced text** follows Word's rule: the first text run of the cell, else the paragraph mark. New rows clone the last template row (numbered first column, fonts, shading).
- **Annex blocks** (paragraphs, bullets, annex tables) use Franklin Gothic Book like the template tables and the canonical annexes; bullets are a Symbol bullet list (indent 0.5", hanging 0.25"), the `ApplyBulletDefault` equivalent.
- **Visual check:** no renderer is available without Word, so the page check needs a PDF exported by the user.
