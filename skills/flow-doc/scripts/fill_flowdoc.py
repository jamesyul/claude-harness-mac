"""Fill a copy of the user's "Flow Template.docx" with content.json and save it as a modern .docx.

No Word automation: the document is built with python-docx / lxml (OOXML). The template asset is never modified.
Replaces scripts/_archive/Fill-FlowDoc.ps1 (Word COM, archived 2026-10-03: SaveAs2 hangs on this machine).

Usage:
  python fill_flowdoc.py <content.json> --out-dir <work folder> [--template "<skill>/assets/Flow Template.docx"]

Output: <out-dir>/<file_base>.docx. The PDF is exported by the user from Word (File > Save as PDF).

Rules (same as the archived Word COM script; canonical example DM_DOCCON-ApprovalSignature&ReleaseDoc_V01):
  - both headers (main + annexes) filled with the same Name / Rev / Release Date / Type / Trigger
  - owner tables, single-cell boxes (justified, no first-line indent)
  - row tables grown by cloning the last template row (numbered first column and styles kept) or shrunk to the
    rows given (never below header + 1 row)
  - Annex A: two columns (Platform - Action | Code), numbering column removed, code written raw
  - section 13 "Flows & Scripts Related": one row per related flow/script
  - Annex B, C, D (+ optional E) built from blocks: subheading, paragraph, bullets, bullet_heading, table, figure;
    annex tables with D9D9D9 header, grey 0.5 pt borders, repeated header row
  - inline markup in text cells: **bold**, ~~italic~~, "\\n" = new paragraph, a line starting with "- " = bullet;
    markers pair within one line, an unclosed marker is dropped
  - Title (core) and Revision (custom) document properties; author / last modified by = "docs-writer", created =
    modified = build time, save count 1 (the template's own author, editor and count are not carried over)
  - row tables: missing values clear the template text; more values than columns stop the build with an error
  - compatibility mode 15 (no "Compatibility Mode" banner in Word); no updateFields (no prompt on open):
    the only fields are PAGE / NUMPAGES in the footers, which Word recalculates when it lays out the pages.
Requires: python-docx (pip install --user python-docx).
"""
import argparse
import copy
import datetime
import io
import json
import os
import sys

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.image.image import Image
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Emu, Pt
from docx.table import _Cell
from docx.text.paragraph import Paragraph
from docx.text.run import Run
from lxml import etree

W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
TABLE_NAMES = ["owners1", "owners2", "purpose", "brief", "briefSteps", "platforms", "processMap", "detailed",
               "detailedSteps", "responsibilities", "elements", "actions", "licenses", "definitions", "related",
               "revisions", "annexA", "annexB", "annexC"]
ANNEX_FONT = "Franklin Gothic Book"   # font of the template body tables and of the canonical annexes
ANNEX_TABLE_WIDTH_TW = 11000          # 550 pt, as in the archived script
FILL_ANNEX = "D9D9D9"
BORDER_COLOR = "808080"               # wdColorGray50
BULLET_GLYPH = chr(0xF0B7)            # Symbol-font bullet used by Word's default bullet list
AUTHOR = "docs-writer"                # creator / last modified by of the generated document
ALIGN = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
         "justify": WD_ALIGN_PARAGRAPH.JUSTIFY}


class Ctx:
    doc = None
    content_dir = None
    bullet_num_id = None


def arr(x):
    if x is None:
        return []
    return list(x) if isinstance(x, list) else [x]


def text_of(el):
    return "".join(t.text or "" for t in el.iter(qn("w:t")))


def strip_ids(el):
    """Remove w14:paraId / w14:textId from a cloned element (duplicates are not allowed)."""
    for n in el.iter():
        for a in (W14 + "paraId", W14 + "textId"):
            if a in n.attrib:
                del n.attrib[a]
    return el


# ---------- inline markup ----------

def parse_markup(text, markup):
    """Return paragraphs: [{"bullet": bool, "runs": [(text, bold, italic)]}]. bold/italic None = inherit.

    Markers are matched per line (bold/italic never continue into the next paragraph); an unclosed marker
    is removed and formats nothing, as in the archived PowerShell filler.
    """
    text = "" if text is None else str(text)
    lines = text.replace("\r\n", "\n").split("\n")
    out = []
    for line in lines:
        bullet = False
        if markup and line.startswith("- "):
            line, bullet = line[2:], True
        if not markup:
            out.append({"bullet": bullet, "runs": [(line, None, None)]})
            continue
        tokens, buf, i = [], [], 0          # tokens: ("text", s) or ("**"/"~~", None)
        while i < len(line):
            two = line[i:i + 2]
            if two in ("**", "~~"):
                if buf:
                    tokens.append(("text", "".join(buf)))
                    buf = []
                tokens.append((two, None))
                i += 2
                continue
            buf.append(line[i])
            i += 1
        if buf:
            tokens.append(("text", "".join(buf)))
        for mk in ("**", "~~"):             # odd count: the last marker is unclosed -> ignore it
            idx = [k for k, tk in enumerate(tokens) if tk[0] == mk]
            if len(idx) % 2:
                tokens[idx[-1]] = ("skip", None)
        runs, bold, ital = [], False, False
        for kind, s in tokens:
            if kind == "**":
                bold = not bold
            elif kind == "~~":
                ital = not ital
            elif kind == "text":
                runs.append((s, True if bold else None, True if ital else None))
        out.append({"bullet": bullet, "runs": runs})
    return out


# ---------- paragraphs and runs ----------

def para(p_el):
    return Paragraph(p_el, Ctx.doc._body)


def add_runs(p_el, runs, rpr_template, force=None):
    """Append runs to a paragraph. force: dict of run properties applied to every run (bold, italic, size, font)."""
    p = para(p_el)
    for text, bold, ital in runs:
        if text == "":
            continue
        r = p.add_run()
        if rpr_template is not None:
            rpr = copy.deepcopy(rpr_template)
            rpr.tag = qn("w:rPr")
            r._r.insert(0, rpr)
        r.text = text
        apply_run(r, bold, ital, force)


def apply_run(r, bold=None, ital=None, force=None):
    force = force or {}
    if "font" in force:
        r.font.name = force["font"]
    if bold is not None:
        r.bold = bold
    if ital is not None:
        r.italic = ital
    if "bold" in force:
        r.bold = force["bold"]
    if "italic" in force:
        r.italic = force["italic"]
    if "size" in force:
        r.font.size = force["size"]


def apply_bullet(p_el):
    """Equivalent of ListFormat.ApplyBulletDefault: bullet list level 0, indents from the list."""
    pPr = p_el.get_or_add_pPr()
    ind = pPr.find(qn("w:ind"))
    if ind is not None:
        pPr.remove(ind)
    numPr = pPr.get_or_add_numPr()
    numPr.get_or_add_ilvl().val = 0
    numPr.get_or_add_numId().val = bullet_num()


def bullet_num():
    if Ctx.bullet_num_id is None:
        numbering = Ctx.doc.part.numbering_part.element
        ids = [int(a.get(qn("w:abstractNumId"))) for a in numbering.findall(qn("w:abstractNum"))]
        aid = max(ids + [0]) + 1
        absnum = parse_xml(
            '<w:abstractNum %s w:abstractNumId="%d"><w:multiLevelType w:val="hybridMultilevel"/>'
            '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="%s"/>'
            '<w:lvlJc w:val="left"/><w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr>'
            '<w:rPr><w:rFonts w:ascii="Symbol" w:hAnsi="Symbol" w:hint="default"/></w:rPr></w:lvl>'
            '</w:abstractNum>' % (nsdecls("w"), aid, BULLET_GLYPH))
        first_num = numbering.find(qn("w:num"))
        if first_num is not None:
            first_num.addprevious(absnum)
        else:
            numbering.append(absnum)
        Ctx.bullet_num_id = numbering.add_num(aid).numId
    return Ctx.bullet_num_id


def first_text_rpr(p_el):
    """Formatting that Word gives to replacement text: first text run, else the paragraph mark."""
    for r in p_el.findall(qn("w:r")):
        if r.find(qn("w:t")) is not None:
            return r.find(qn("w:rPr"))
    pPr = p_el.find(qn("w:pPr"))
    return pPr.find(qn("w:rPr")) if pPr is not None else None


def clear_paragraph(p_el):
    for child in list(p_el):
        if child.tag != qn("w:pPr"):
            p_el.remove(child)


def write_cell(tc, paras, force=None):
    """Replace the whole content of a table cell with the given paragraphs (Range.Text semantics)."""
    ps = tc.findall(qn("w:p"))
    first = ps[0]
    rpr = first_text_rpr(first)
    rpr = copy.deepcopy(rpr) if rpr is not None else None
    ppr = first.find(qn("w:pPr"))
    ppr = copy.deepcopy(ppr) if ppr is not None else None
    for extra in ps[1:]:
        tc.remove(extra)
    clear_paragraph(first)
    prev = first
    for i, spec in enumerate(paras):
        if i == 0:
            p_el = first
        else:
            p_el = OxmlElement("w:p")
            if ppr is not None:
                p_el.append(copy.deepcopy(ppr))
            prev.addnext(p_el)
        add_runs(p_el, spec["runs"], rpr, force)
        if spec["bullet"]:
            apply_bullet(p_el)
        prev = p_el
    return tc.findall(qn("w:p"))


def set_cell(table, r, c, text, markup=True):
    return write_cell(cell(table, r, c), parse_markup(text, markup))


def cell(table, r, c):
    """1-based cell like Word COM Table.Cell(r, c): counts the real w:tc elements of the row."""
    return table.findall(qn("w:tr"))[r - 1].findall(qn("w:tc"))[c - 1]


def set_cell_align(tc, align=None, valign_center=False):
    c = _Cell(tc, None)
    if valign_center:
        c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    if align is not None:
        for p in tc.findall(qn("w:p")):
            para(p).alignment = align


# ---------- row tables ----------

def fill_rows(name, table, rows, col_offset, raw_cols=()):
    rows = arr(rows)
    ncols = len(table.findall(qn("w:tr"))[0].findall(qn("w:tc")))
    for i, row in enumerate(rows):
        if len(arr(row)) > ncols - col_offset:
            raise SystemExit("content.json: table '%s' row %d has %d values but the table takes %d"
                             % (name, i + 1, len(arr(row)), ncols - col_offset))
    need = len(rows) + 1
    trs = table.findall(qn("w:tr"))
    while len(trs) < need:
        new = strip_ids(copy.deepcopy(trs[-1]))
        for tc in new.findall(qn("w:tc")):
            ps = tc.findall(qn("w:p"))
            for extra in ps[1:]:
                tc.remove(extra)
            clear_paragraph(ps[0])
        trs[-1].addnext(new)
        trs = table.findall(qn("w:tr"))
    while len(trs) > need and len(trs) > 2:
        table.remove(trs[-1])
        trs = table.findall(qn("w:tr"))
    # every data cell after the offset is written; missing values (or no rows at all) clear the template text
    for i in range(max(len(rows), 1)):
        vals = arr(rows[i]) if i < len(rows) else []
        for j in range(ncols - col_offset):
            val = vals[j] if j < len(vals) else ""
            set_cell(table, i + 2, j + 1 + col_offset, "" if val is None else str(val), j not in raw_cols)


# ---------- annex blocks ----------

def new_para():
    p_el = OxmlElement("w:p")
    return p_el


def block_paragraph(text, force):
    """New Normal paragraph(s) from marked-up text; returns the list of w:p (several if the text has \\n)."""
    out = []
    for spec in parse_markup(text, True):
        p_el = new_para()
        add_runs(p_el, spec["runs"], None, force)
        if spec["bullet"]:
            apply_bullet(p_el)
        out.append(p_el)
    return out


def annex_font(extra=None):
    f = {"font": ANNEX_FONT}
    f.update(extra or {})
    return f


def build_table(block):
    cols = arr(block.get("columns"))
    rows = arr(block.get("rows"))
    widths = arr(block.get("widths"))
    n = len(cols)
    tw = [int(round(ANNEX_TABLE_WIDTH_TW * (float(widths[c]) if c < len(widths) else 100.0 / n) / 100.0))
          for c in range(n)]
    borders = "".join('<w:%s w:val="single" w:sz="4" w:space="0" w:color="%s"/>' % (b, BORDER_COLOR)
                      for b in ("top", "left", "bottom", "right", "insideH", "insideV"))
    tbl = parse_xml(
        '<w:tbl %s><w:tblPr><w:tblW w:w="%d" w:type="dxa"/><w:tblBorders>%s</w:tblBorders>'
        '<w:tblLayout w:type="fixed"/><w:tblCellMar><w:top w:w="40" w:type="dxa"/><w:left w:w="108" w:type="dxa"/>'
        '<w:bottom w:w="40" w:type="dxa"/><w:right w:w="108" w:type="dxa"/></w:tblCellMar>'
        '<w:tblLook w:val="0000" w:firstRow="0" w:lastRow="0" w:firstColumn="0" w:lastColumn="0" w:noHBand="0" w:noVBand="0"/>'
        '</w:tblPr><w:tblGrid>%s</w:tblGrid></w:tbl>'
        % (nsdecls("w"), sum(tw), borders, "".join('<w:gridCol w:w="%d"/>' % w for w in tw)))
    align = arr(block.get("align"))
    bold_cols = arr(block.get("bold_cols"))
    raw_cols = arr(block.get("raw_cols"))
    italic = bool(block.get("italic"))
    for r in range(len(rows) + 1):
        header = r == 0
        tr = parse_xml('<w:tr %s>%s</w:tr>' % (nsdecls("w"), "<w:trPr><w:tblHeader/></w:trPr>" if header else ""))
        vals = cols if header else arr(rows[r - 1])
        for c in range(n):
            shd = '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % FILL_ANNEX if header else ""
            tc = parse_xml('<w:tc %s><w:tcPr><w:tcW w:w="%d" w:type="dxa"/>%s<w:vAlign w:val="center"/></w:tcPr><w:p/></w:tc>'
                           % (nsdecls("w"), tw[c], shd))
            tr.append(tc)
            v = "" if c >= len(vals) or vals[c] is None else str(vals[c])
            extra = {}
            if header:
                extra["bold"] = False
            elif c in bold_cols:
                extra["bold"] = True
            if italic:
                extra["italic"] = True
            write_cell(tc, parse_markup(v, header or c not in raw_cols), annex_font(extra))
            if header:
                a = WD_ALIGN_PARAGRAPH.LEFT if block.get("header_left") else WD_ALIGN_PARAGRAPH.CENTER
            else:
                a = ALIGN.get(align[c] if c < len(align) else "left", WD_ALIGN_PARAGRAPH.LEFT)
            set_cell_align(tc, a)
        tbl.append(tr)
    return tbl


def build_figure(block):
    img = str(block["path"])
    if not os.path.isabs(img):
        img = os.path.join(Ctx.content_dir, img)
    img = os.path.abspath(img)
    info = Image.from_file(img)
    w_pt = info.px_width * 72.0 / (info.horz_dpi or 96)
    h_pt = info.px_height * 72.0 / (info.vert_dpi or 96)
    ratio = min(520.0 / w_pt, 560.0 / h_pt, 1.0)
    p_pic = new_para()
    pp = para(p_pic)
    pp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pp.add_run().add_picture(img, width=Emu(int(Pt(w_pt * ratio))), height=Emu(int(Pt(h_pt * ratio))))
    p_cap = new_para()
    pc = para(p_cap)
    pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_runs(p_cap, [("Figure 1: ", None, None)], None, annex_font())
    caption = str(block.get("caption", ""))
    if block.get("link"):
        rid = Ctx.doc.part.relate_to(str(block["link"]), RT.HYPERLINK, is_external=True)
        h = OxmlElement("w:hyperlink")
        h.set(qn("r:id"), rid)
        p_cap.append(h)
        tmp = new_para()
        add_runs(tmp, [(caption, None, None)], None, annex_font())
        for r in tmp.findall(qn("w:r")):
            Run(r, pc).style = Ctx.doc.styles["Hyperlink"]
            h.append(r)
    else:
        add_runs(p_cap, [(caption, None, None)], None, annex_font())
    return [p_pic, p_cap]


def build_block(block):
    t = block.get("type")
    if t == "subheading":
        ps = block_paragraph(block.get("text"), annex_font({"bold": True} if block.get("bold", True) is not False else None))
        for p_el in ps:
            pf = para(p_el).paragraph_format
            pf.space_before = Pt(10)
            pf.keep_with_next = True
        return ps
    if t == "paragraph":
        extra = {}
        if block.get("italic"):
            extra["italic"] = True
        if block.get("small"):
            extra["size"] = Pt(9)
        ps = block_paragraph(block.get("text"), annex_font(extra))
        for p_el in ps:
            pf = para(p_el).paragraph_format
            pf.alignment = WD_ALIGN_PARAGRAPH.CENTER if block.get("center") else WD_ALIGN_PARAGRAPH.JUSTIFY
            if block.get("indent"):
                pf.left_indent = Pt(18)
        return ps
    if t == "bullets":
        out = []
        for it in arr(block.get("items")):
            for p_el in block_paragraph(it, annex_font()):
                apply_bullet(p_el)
                para(p_el).alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                out.append(p_el)
        return out
    if t == "bullet_heading":
        out = []
        for p_el in block_paragraph(block.get("text"), annex_font()):
            apply_bullet(p_el)
            pf = para(p_el).paragraph_format
            pf.keep_with_next = True
            pf.space_before = Pt(8)
            out.append(p_el)
        for txt in arr(block.get("paragraphs")):
            for p_el in block_paragraph(txt, annex_font()):
                pf = para(p_el).paragraph_format
                pf.left_indent = Pt(36)
                pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                out.append(p_el)
        return out
    if t == "table":
        return [build_table(block)]
    if t == "figure":
        return build_figure(block)
    raise ValueError("Unknown block type: %s" % t)


def is_heading(el):
    if el is None or el.tag != qn("w:p"):
        return False
    st = el.find(qn("w:pPr") + "/" + qn("w:pStyle"))
    return st is not None and st.get(qn("w:val")) == "Heading1"


def find_heading(text):
    for p_el in Ctx.doc.element.body.iter(qn("w:p")):
        if is_heading(p_el) and text_of(p_el).strip() == text:
            return p_el
    raise ValueError("Heading not found: %s" % text)


def fill_annex(heading, blocks, table_to_delete):
    if table_to_delete is not None:
        table_to_delete.getparent().remove(table_to_delete)
    h = find_heading(heading)
    spacer = h.getnext()
    if spacer is None or spacer.tag != qn("w:p") or is_heading(spacer) \
            or spacer.find(qn("w:pPr") + "/" + qn("w:sectPr")) is not None:
        spacer = new_para()
        h.addnext(spacer)
    prev_tag = None
    for b in arr(blocks):
        for el in build_block(b):
            if el.tag == qn("w:tbl") and prev_tag == qn("w:tbl"):
                spacer.addprevious(new_para())   # two tables in a row would merge into one
            spacer.addprevious(el)
            prev_tag = el.tag


def add_annex_heading(title, model):
    """Append a copy of the Annex D heading (same style and numbering) at the end of the body."""
    h = strip_ids(copy.deepcopy(model))
    rpr = first_text_rpr(h)
    rpr = copy.deepcopy(rpr) if rpr is not None else None
    clear_paragraph(h)
    add_runs(h, [(title, None, None)], rpr)
    Ctx.doc.element.body.find(qn("w:sectPr")).addprevious(h)


# ---------- header, properties, settings ----------

def fill_header(header_tbl, h):
    set_cell(header_tbl, 1, 2, h.get("name", ""), False)
    set_cell(header_tbl, 1, 4, h.get("rev", ""), False)
    set_cell(header_tbl, 1, 6, h.get("release_date", ""), False)
    set_cell(header_tbl, 2, 2, h.get("type", ""), False)
    pre, ital = h.get("trigger_prefix", "") or "", h.get("trigger_italic", "") or ""
    write_cell(cell(header_tbl, 2, 4), [{"bullet": False, "runs": [(pre, True, None), (ital, True, True if ital else None)]}])


def set_properties(name, rev):
    # a new document, not the template: author, last modified by, dates and save count are reset
    cp = Ctx.doc.core_properties
    now = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None, microsecond=0)
    cp.title = name
    cp.author = AUTHOR
    cp.last_modified_by = AUTHOR
    cp.created = now
    cp.modified = now
    cp.revision = 1
    cp.keywords = ""   # the template is tagged "template"
    for part in Ctx.doc.part.package.iter_parts():
        if str(part.partname) == "/docProps/custom.xml":
            root = etree.fromstring(part.blob)
            ns = "{http://schemas.openxmlformats.org/officeDocument/2006/custom-properties}"
            vt = "{http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes}"
            for prop in root.findall(ns + "property"):
                if prop.get("name") == "Revision":
                    v = prop.find(vt + "lpwstr")
                    if v is not None:
                        v.text = rev
            part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
            return True
    print("WARNING: custom property Revision not set (no docProps/custom.xml)")
    return False


def set_modern_compat():
    settings = Ctx.doc.settings.element
    compat = settings.find(qn("w:compat"))
    if compat is None:
        compat = OxmlElement("w:compat")
        settings.append(compat)   # not reached with the user's template (it has w:compat)
    for cs in compat.findall(qn("w:compatSetting")):
        if cs.get(qn("w:name")) == "compatibilityMode":
            cs.set(qn("w:val"), "15")
            break
    else:
        cs = OxmlElement("w:compatSetting")
        cs.set(qn("w:name"), "compatibilityMode")
        cs.set(qn("w:uri"), "http://schemas.microsoft.com/office/word")
        cs.set(qn("w:val"), "15")
        compat.insert(0, cs)
    uf = settings.find(qn("w:updateFields"))
    if uf is not None:
        settings.remove(uf)


# ---------- main ----------

def main():
    here = os.path.dirname(os.path.abspath(__file__))
    ap = argparse.ArgumentParser(description="content.json + Flow Template.docx -> .docx (no Word)")
    ap.add_argument("content")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--template", default=os.path.join(here, "..", "assets", "Flow Template.docx"))
    a = ap.parse_args()

    with io.open(a.content, encoding="utf-8-sig") as f:
        content = json.load(f)
    Ctx.content_dir = os.path.dirname(os.path.abspath(a.content))
    os.makedirs(a.out_dir, exist_ok=True)
    out = os.path.join(os.path.abspath(a.out_dir), content["file_base"] + ".docx")

    # the template is only read; python-docx saves to a new file
    Ctx.doc = doc = Document(os.path.abspath(a.template))
    body = doc.element.body
    tables = body.findall(qn("w:tbl"))
    if len(tables) < len(TABLE_NAMES):
        raise SystemExit("Template has %d tables, expected %d" % (len(tables), len(TABLE_NAMES)))
    T = dict(zip(TABLE_NAMES, tables))
    if "Step" not in text_of(cell(T["briefSteps"], 1, 2)) or "Revision" not in text_of(cell(T["revisions"], 1, 1)):
        raise SystemExit("Template layout not recognised (table order changed).")

    print("1. headers of both sections")
    h = content["header"]
    for s in doc.sections[:2]:
        fill_header(s.header._element.find(qn("w:tbl")), h)

    print("2. owner block")
    o = content["owners"]
    set_cell(T["owners1"], 1, 2, o.get("primary_owner", ""), False)
    set_cell(T["owners1"], 1, 4, o.get("service_account", ""), False)
    add = arr(o.get("additional_owners"))
    for i, c in enumerate((2, 4, 6)):
        set_cell(T["owners1"], 2, c, add[i] if i < len(add) else "", False)
    set_cell(T["owners2"], 1, 2, o.get("requestor", ""), False)
    set_cell(T["owners2"], 1, 4, o.get("functional_approver", ""), False)
    set_cell(T["owners2"], 2, 2, o.get("department", ""), False)
    set_cell(T["owners2"], 2, 4, o.get("region", ""), False)

    print("3. single-cell boxes")
    for key, field in (("purpose", "purpose"), ("brief", "brief_description"), ("processMap", "process_map"),
                       ("detailed", "detailed_description")):
        set_cell(T[key], 1, 1, "\n".join(arr(content.get(field))))
        for p_el in T[key].iter(qn("w:p")):
            pf = para(p_el).paragraph_format
            pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pf.first_line_indent = Pt(0)

    print("4. row tables (numbered first column left untouched)")
    fill_rows("briefSteps", T["briefSteps"], content.get("brief_steps"), 1)
    fill_rows("platforms", T["platforms"], content.get("platforms"), 0)
    fill_rows("detailedSteps", T["detailedSteps"], content.get("detailed_steps"), 1)
    fill_rows("responsibilities", T["responsibilities"], content.get("responsibilities"), 0)
    fill_rows("elements", T["elements"], content.get("elements"), 0)
    fill_rows("actions", T["actions"], content.get("relevant_actions"), 0)
    fill_rows("licenses", T["licenses"], content.get("licenses"), 0)
    fill_rows("definitions", T["definitions"], content.get("definitions"), 0)
    fill_rows("revisions", T["revisions"], content.get("revisions"), 0)

    print("5. Annex A: two columns (Platform - Action | Code)")
    ta = T["annexA"]
    for tr in ta.findall(qn("w:tr")):
        tr.remove(tr.find(qn("w:tc")))
    grid = ta.find(qn("w:tblGrid"))
    grid.remove(grid.find(qn("w:gridCol")))
    for g, w in zip(grid.findall(qn("w:gridCol")), (2200, 8800)):   # 110 pt | 440 pt
        g.set(qn("w:w"), str(w))
    fill_rows("annexA", ta, content.get("annex_a"), 0, (1,))
    for i, tr in enumerate(ta.findall(qn("w:tr"))):
        tcs = tr.findall(qn("w:tc"))
        for tc, w in zip(tcs, (2200, 8800)):
            _Cell(tc, None).width = Emu(w * 635)   # twips -> EMU
        if i > 0:
            set_cell_align(tcs[0], WD_ALIGN_PARAGRAPH.CENTER, True)
            set_cell_align(tcs[1], WD_ALIGN_PARAGRAPH.LEFT)

    print("6. Flows & Scripts Related")
    fill_rows("related", T["related"], content.get("related"), 0)

    print("7. Annex B, C, D (+ optional E)")
    fill_annex("Annex B: Additional Technical Details", content.get("annex_b"), T["annexB"])
    fill_annex("Annex C: Additional Functional Details", content.get("annex_c"), T["annexC"])
    fill_annex("Annex D: Flowchart", content.get("annex_d"), None)
    if content.get("annex_e"):
        add_annex_heading(content["annex_e"]["title"], find_heading("Annex D: Flowchart"))
        fill_annex(content["annex_e"]["title"], content["annex_e"].get("blocks"), None)

    print("8. properties, compatibility mode 15, save")
    set_properties(h.get("name", ""), h.get("rev", ""))
    set_modern_compat()
    doc.save(out)
    print("DOCX: %s" % out)
    print("PDF: export it from Word when needed (File > Save as PDF)")


if __name__ == "__main__":
    main()
