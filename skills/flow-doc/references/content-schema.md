# content.json (input of `scripts/fill_flowdoc.py`)

UTF-8 JSON. Text rules for every non-code cell: `**bold**`, `~~italic~~`, `\n` = new paragraph in the same cell, a line starting with `- ` = bullet. Code cells (Annex A column 2, table columns listed in `raw_cols`) are written raw.

```json
{
  "file_base": "DM_DOCCON-TimedAutoCheckIn_V01_Details_20260629",
  "header": {"name": "<flow display name>", "rev": "1.0", "release_date": "DD/MM/YYYY", "type": "Automated|Instant|Scheduled",
             "trigger_prefix": "SharePoint Online - ", "trigger_italic": "When a file is created or modified (properties only)"},
  "owners": {"primary_owner": "", "service_account": "", "additional_owners": ["", ""], "requestor": "",
             "functional_approver": "", "department": "", "region": ""},
  "purpose": ["paragraph", "..."],
  "brief_description": ["paragraph"],
  "brief_steps": [["Step label", "Description"]],
  "platforms": [["Platform/Tool", "Function"]],
  "process_map": ["sentence"],
  "detailed_description": ["paragraph"],
  "detailed_steps": [["Step label", "Description"]],
  "responsibilities": [["Role", "User Profile", "Responsibilities / Actions"]],
  "elements": [["Element", "Function - Description", "Technical ID/Ref"]],
  "relevant_actions": [["Action Name", "Details"]],
  "licenses": [["Platform", "License Type", "User Role"]],
  "definitions": [["Term", "Description"]],
  "related": [["Flow/Script Name", "Relation"]],
  "revisions": [["1.0", "DD/MM/YYYY", "Change History"]],
  "annex_a": [["Platform - Action", "Code (raw)"]],
  "annex_b": [<block>, ...],
  "annex_c": [<block>, ...],
  "annex_d": [<block>, ...],
  "annex_e": {"title": "Annex E: Docusign", "blocks": [<block>, ...]}      // optional
}
```

Row tables grow or shrink to the number of rows given; the numbered first column of Brief / Detailed Process Steps is automatic (do not type numbers).

## Blocks (annexes)

| type | fields | renders as |
|---|---|---|
| `subheading` | `text`, `bold` (default true) | bold line, keeps with next (Annex B "Permission levels …", Annex D "Sequence flows") |
| `paragraph` | `text`, `italic`, `small`, `center`, `indent` | justified paragraph |
| `bullets` | `items` | bullet list |
| `bullet_heading` | `text`, `paragraphs` | canonical Annex C item: bullet line + indented paragraphs |
| `table` | `columns`, `rows`, `widths` (% per column), `align` (`left`/`center`/`justify` per column), `bold_cols` (0-based), `raw_cols` (0-based), `header_left` | annex table: D9D9D9 header, grey 0.5 pt borders, header row repeats on each page |
| `figure` | `path` (relative to content.json), `caption`, `link` (optional) | centred picture + "Figure 1: <caption>" |

## diagram.json (input of `scripts/render_bpmn.py`)

See the docstring of `render_bpmn.py`. Grid layout: `col` / `row` per node (fractions allowed), edges with optional `label`, `side` (`left`/`right` for loop-backs) and `via` waypoints (grid coordinates) for long jumps. Node type from the ID prefix (catalogue in `style-guide.md`). Keep the main path in one column, branches in the next columns, one row per node.

## Custom templates (`fill_template.py`)

For a template with `profile: custom` in `template-map.json`. Keys are the IDs of `template-outline.txt`
(`S<n>` headings, `P<n>` paragraphs, `T<n>` tables, `C<n>` block content controls; `H<s>.` / `F<s>.` prefixes for the
default header / footer of section `<s>`, `H<s>f.` / `F<s>f.` first page, `H<s>e.` / `F<s>e.` even pages). Same inline markup as above; blocks as in "Blocks (annexes)". Every key is optional
except `file_base`.

```json
{
  "file_base": "<file name without .docx, as confirmed by the user>",
  "font": "<font of inserted blocks; default: the template's Normal font>",
  "properties": {"title": "<flow display name>", "revision": "1.0"},
  "cells": {"H1.T1": [[1, 2, "<flow display name>"], [1, 4, "DD/MM/YYYY"]], "T1": [[1, 2, "<owner>"]]},
  "rows": {"T2": {"rows": [["1", "Step text"]], "col_offset": 0, "raw_cols": []}},
  "paragraphs": {"P1": "<text that replaces a sample paragraph>", "C1": "<content control text>"},
  "replace": [["<placeholder text>", "<value>"]],
  "sections": {"S4": {"mode": "replace", "blocks": [{"type": "figure", "path": "diagram/bpmn.png", "caption": "..."}]}},
  "remove": ["P7"]
}
```

- `cells`: `[row, column, text]`, 1-based, counting the real cells of the row (a merged cell is one). Use it for
  form tables (label / value) and single-cell boxes; a cell holding a content control is written inside the control.
- `rows`: the first row is the header; data rows grow by cloning the last template row or shrink to the rows given.
  `col_offset` skips leading columns (e.g. an automatic number column); `raw_cols` are written without markup.
- `paragraphs`: replaces the whole text of a paragraph or content control (its first run's formatting is kept; the
  control's "placeholder" state is cleared).
- `replace`: literal text in every paragraph of the body, headers and footers, replaced inside the text runs (fields,
  pictures, tabs and formatting stay; no markup). Use it for placeholders inside other text (headers, footers, inline
  content controls). Prefer `cells` / `paragraphs` when a whole paragraph or cell is replaced.
- `sections`: `append` inserts the blocks at the end of the section (before the next heading of the same or a higher
  level, and before a section break that ends it); `replace` first removes the section's paragraphs, tables and
  sub-headings (section breaks stay), so use it on the lowest heading that holds the text. Not for the Title.
- `remove`: deletes template items that are instructions for the author, not content for the reader.
- Done when `check_doc.py --template-map` passes: no placeholder of the map left, template headings kept in order.
