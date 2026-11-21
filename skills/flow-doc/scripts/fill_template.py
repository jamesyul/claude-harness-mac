"""Fill a copy of ANY Word template with content keyed by the IDs of inspect_template.py, save a modern .docx.

For templates with profile "custom" in template-map.json; the user's Flow Template.docx (profile "flow-template")
is filled by fill_flowdoc.py. No Word automation; the template is only read. Reuses the helpers of fill_flowdoc.py
(markup, cells, row tables, annex blocks, compatibility mode), so text cells take the same inline markup:
**bold**, ~~italic~~, "\\n" = new paragraph, a line starting with "- " = bullet.

Usage:
  python fill_template.py <content.json> --template <template.docx> --out-dir <work folder>

content.json (every key optional except file_base; IDs from template-map.json / template-outline.txt):
  {
    "file_base": "<file name without .docx>",
    "font": "<font of inserted blocks; default: the template's Normal font>",
    "properties": {"title": "...", "revision": "..."},          # core Title, custom Revision (when the template has it)
    "cells": {"T1": [[row, col, "text"], ...], "H1.T1": [...]},  # 1-based, real cells of the row (merged = one)
    "rows": {"T5": {"rows": [["a", "b"], ...], "col_offset": 0, "raw_cols": [1]}},
                                                                 # header = row 1; rows grow/shrink from the last row
    "paragraphs": {"P3": "new text", "H1.P1": "...", "C2": "..."},  # whole paragraph / content control text
    "replace": [["DD/MM/YYYY", "15/07/2026"], ...],              # literal text in every paragraph (body, headers, footers)
    "sections": {"S4": {"mode": "replace" | "append", "blocks": [<block>, ...]}},
                                                                 # blocks of content-schema.md, after heading S4
    "remove": ["P7", "T12"]                                       # template items to delete (instruction text)
  }
sections: "replace" removes the paragraphs and tables between the heading and the next heading of the same or a
higher level (section breaks are kept), then inserts the blocks; "append" inserts them before that next heading.
Order: cells, rows, paragraphs, replace, sections, remove.
"""
import argparse
import contextlib
import copy
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fill_flowdoc as F  # noqa: E402  (helpers; its main() is not run)
import inspect_template as I  # noqa: E402

from docx import Document  # noqa: E402
from docx.opc.constants import CONTENT_TYPE as CT, RELATIONSHIP_TYPE as RT  # noqa: E402
from docx.opc.packuri import PackURI  # noqa: E402
from docx.oxml import parse_xml  # noqa: E402
from docx.oxml.ns import nsdecls, qn  # noqa: E402
from docx.parts.numbering import NumberingPart  # noqa: E402

XML_SPACE = "{http://www.w3.org/XML/1998/namespace}space"


def heading_level(el, styles):
    return styles.heading_level(el) if el is not None and el.tag == qn("w:p") else None


def set_paragraph(p_el, text):
    """Replace the text of one paragraph (formatting of its first run), extra paragraphs after it for "\\n"."""
    rpr = F.first_text_rpr(p_el)
    rpr = copy.deepcopy(rpr) if rpr is not None else None
    ppr = p_el.find(qn("w:pPr"))
    F.clear_paragraph(p_el)
    prev = p_el
    for i, spec in enumerate(F.parse_markup(text, True)):
        if i == 0:
            target = p_el
        else:
            target = F.OxmlElement("w:p")
            if ppr is not None:
                target.append(copy.deepcopy(ppr))
            prev.addnext(target)
        F.add_runs(target, spec["runs"], rpr)
        if spec["bullet"]:
            F.apply_bullet(target)
        prev = target


def clear_placeholder_flag(sdt):
    pr = sdt.find(qn("w:sdtPr"))
    if pr is not None:
        sh = pr.find(qn("w:showingPlcHdr"))
        if sh is not None:
            pr.remove(sh)   # otherwise Word keeps showing the text as placeholder


def ensure_numbering(doc):
    """Bullets need word/numbering.xml; templates that never used a list have none (python-docx cannot create it)."""
    try:
        doc.part.numbering_part
    except NotImplementedError:
        part = NumberingPart(PackURI("/word/numbering.xml"), CT.WML_NUMBERING,
                             parse_xml("<w:numbering %s/>" % nsdecls("w")), doc.part.package)
        doc.part.relate_to(part, RT.NUMBERING)


def replace_in_paragraph(p_el, old, new):
    """Literal replacement inside the w:t of this paragraph only (runs, hyperlinks, inline controls): fields,
    pictures, tabs and the formatting of untouched text stay; no markup. Returns the number of replacements."""
    def own(t):
        x = t.getparent()
        while x is not None and x.tag != qn("w:p"):
            x = x.getparent()
        return x is p_el
    ts = [t for t in p_el.iter(qn("w:t")) if own(t)]
    n, start = 0, 0
    while ts:
        texts = [t.text or "" for t in ts]
        full = "".join(texts)
        i = full.find(old, start)
        if i < 0:
            break
        j = i + len(old)
        pos, a = 0, None
        for k, tx in enumerate(texts):   # t that holds the first and the last character of the match
            if a is None and i < pos + len(tx):
                a, off_a = k, i - pos
            if j <= pos + len(tx):
                b, off_b = k, j - pos
                break
            pos += len(tx)
        ts[a].text = texts[a][:off_a] + new + (texts[a][off_b:] if a == b else "")
        ts[a].set(XML_SPACE, "preserve")
        for k in range(a + 1, b + 1):
            ts[k].text = texts[k][off_b:] if k == b else ""
            ts[k].set(XML_SPACE, "preserve")
        x = ts[a].getparent()
        while x is not None and x is not p_el:
            if x.tag == qn("w:sdt"):
                clear_placeholder_flag(x)
            x = x.getparent()
        n += 1
        start = i + len(new)
    return n


def set_control(sdt, text):
    clear_placeholder_flag(sdt)
    content = sdt.find(qn("w:sdtContent"))
    ps = content.findall(qn("w:p")) if content is not None else []
    if ps:
        for extra in ps[1:]:
            content.remove(extra)
        set_paragraph(ps[0], text)
        return
    runs = content.findall(qn("w:r")) if content is not None else []
    if not runs:
        raise SystemExit("content control has no paragraph or run to write into")
    for extra in runs[1:]:
        content.remove(extra)
    for t in runs[0].findall(qn("w:t")):
        runs[0].remove(t)
    t = F.OxmlElement("w:t")
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    t.text = text
    runs[0].append(t)


def all_paragraphs(doc):
    yield from doc.element.body.iter(qn("w:p"))
    seen = set()
    for s in doc.sections:
        for hf in (s.header, s.first_page_header, s.even_page_header, s.footer, s.first_page_footer, s.even_page_footer):
            try:
                if hf.is_linked_to_previous:
                    continue
                el = hf._element
            except (AttributeError, ValueError):
                continue
            if id(el) in seen:
                continue
            seen.add(id(el))
            yield from el.iter(qn("w:p"))


def is_break(x):
    return x.tag == qn("w:p") and x.find(qn("w:pPr") + "/" + qn("w:sectPr")) is not None


def cell_target(tbl, id_, r, c):
    """The element whose paragraphs hold the cell text: the cell, or the block content control inside it."""
    if tbl.tag != qn("w:tbl"):
        raise SystemExit("content.json: '%s' is not a table" % id_)
    try:
        tc = F.cell(tbl, r, c)
    except IndexError:
        raise SystemExit("content.json: table '%s' has no cell at row %d, column %d" % (id_, r, c))
    if tc.find(qn("w:p")) is None:
        sdt = tc.find(qn("w:sdt"))
        content = sdt.find(qn("w:sdtContent")) if sdt is not None else None
        if content is None or content.find(qn("w:p")) is None:
            raise SystemExit("content.json: table '%s' cell %d,%d has no paragraph to write into" % (id_, r, c))
        clear_placeholder_flag(sdt)
        return content
    return tc


def section_bounds(heading, styles):
    """Elements after a heading up to the next heading of the same or a higher level (not included)."""
    lvl = heading_level(heading, styles)
    out, el = [], heading.getnext()
    while el is not None:
        if el.tag == qn("w:sectPr"):
            break
        hl = heading_level(el, styles)
        if hl is not None and hl <= lvl:
            break
        out.append(el)
        el = el.getnext()
    return out, el


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # Windows consoles default to cp1252
    ap = argparse.ArgumentParser(description="content.json (template-map IDs) + any .docx template -> .docx (no Word)")
    ap.add_argument("content")
    ap.add_argument("--template", required=True)
    ap.add_argument("--out-dir", required=True)
    a = ap.parse_args()

    with io.open(a.content, encoding="utf-8-sig") as f:
        content = json.load(f)
    F.Ctx.content_dir = os.path.dirname(os.path.abspath(a.content))
    os.makedirs(a.out_dir, exist_ok=True)
    out = os.path.join(os.path.abspath(a.out_dir), content["file_base"] + ".docx")

    F.Ctx.doc = doc = Document(os.path.abspath(a.template))
    styles = I.Styles(root=doc.styles.element)
    part = lambda rid: (str(doc.part.related_parts[rid].partname), doc.part.related_parts[rid]._element)
    _, _, E = I.scan(doc.element.body, styles, part)
    ensure_numbering(doc)

    def el(id_):
        if id_ not in E:
            raise SystemExit("content.json: '%s' is not an ID of this template (see template-outline.txt)" % id_)
        return E[id_]

    # inserted blocks: the template's body font and text width
    F.ANNEX_FONT = content.get("font") or doc.styles["Normal"].font.name
    s0 = doc.sections[0]
    if s0.page_width and s0.left_margin is not None and s0.right_margin is not None:
        F.ANNEX_TABLE_WIDTH_TW = int((s0.page_width - s0.left_margin - s0.right_margin) / 635)

    print("1. cells")
    for tid, triples in (content.get("cells") or {}).items():
        for r, c, text in triples:
            F.write_cell(cell_target(el(tid), tid, int(r), int(c)), F.parse_markup("" if text is None else str(text), True))

    print("2. row tables")
    for tid, spec in (content.get("rows") or {}).items():
        if el(tid).tag != qn("w:tbl"):
            raise SystemExit("content.json: '%s' is not a table" % tid)
        try:
            F.fill_rows(tid, el(tid), spec.get("rows"), int(spec.get("col_offset", 0)), tuple(spec.get("raw_cols", ())))
        except IndexError:
            raise SystemExit("content.json: table '%s' cannot take these rows (cells without a paragraph, e.g. "
                             "content controls: use cells)" % tid)

    print("3. paragraphs and content controls")
    for pid, text in (content.get("paragraphs") or {}).items():
        target = el(pid)
        if target.tag == qn("w:sdt"):
            set_control(target, "" if text is None else str(text))
        elif target.tag == qn("w:p"):
            set_paragraph(target, "" if text is None else str(text))
        else:
            raise SystemExit("content.json: '%s' is a table; use cells or rows" % pid)

    print("4. literal replacements")
    for old, new in content.get("replace") or []:
        n = 0
        for p_el in list(all_paragraphs(doc)):
            if old and old in F.text_of(p_el):
                n += replace_in_paragraph(p_el, old, new)
        print("   '%s': %d replacement(s)" % (old, n))
        if n == 0:
            print("   WARNING: '%s' not found" % old)

    print("5. sections")
    for sid, spec in (content.get("sections") or {}).items():
        h = el(sid)
        lvl = heading_level(h, styles)
        if lvl is None:
            raise SystemExit("content.json: '%s' is not a heading" % sid)
        if lvl == 0:
            raise SystemExit("content.json: '%s' is the document title, not a section heading" % sid)
        inside, boundary = section_bounds(h, styles)
        if spec.get("mode", "append") == "replace":
            for x in inside:
                if not is_break(x):   # section breaks stay
                    x.getparent().remove(x)
            inside, boundary = section_bounds(h, styles)
        # insert before the section breaks that end the section (text after a break lands in the next section)
        last = max([k for k, x in enumerate(inside) if not is_break(x)], default=-1)
        before = inside[last + 1] if last + 1 < len(inside) else boundary
        if before is None:   # the section ends its container (e.g. a content control): insert a placeholder there
            before = F.new_para()
            (inside[last] if last >= 0 else h).addnext(before)
            tail = before
        else:
            tail = None
        last_new = None
        for b in F.arr(spec.get("blocks")):
            for new in F.build_block(b):
                prev = before.getprevious()
                if new.tag == qn("w:tbl") and prev is not None and prev.tag == qn("w:tbl"):
                    before.addprevious(F.new_para())   # two tables in a row would merge into one
                before.addprevious(new)
                last_new = new
        if tail is not None and not (last_new is not None and last_new.tag == qn("w:tbl")):
            tail.getparent().remove(tail)   # the empty paragraph stays only after a table
        elif tail is None and last_new is not None and last_new.tag == qn("w:tbl") \
                and before.tag in (qn("w:tbl"), qn("w:sectPr")):
            before.addprevious(F.new_para())   # a table may not touch the next table or end the body

    print("6. remove")
    for rid in content.get("remove") or []:
        x = el(rid)
        if x.getparent() is not None:
            x.getparent().remove(x)

    print("7. properties, compatibility mode 15, save")
    props = content.get("properties") or {}
    if props.get("revision"):
        F.set_properties(props.get("title", ""), props["revision"])
    elif props:
        with contextlib.redirect_stdout(io.StringIO()):   # no revision asked: no "Revision not set" warning
            F.set_properties(props.get("title", ""), "")
    F.set_modern_compat()
    doc.save(out)
    print("DOCX: %s" % out)
    print("PDF: export it from Word when needed (File > Save as PDF)")


if __name__ == "__main__":
    main()
