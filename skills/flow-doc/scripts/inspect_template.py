"""Inspect a Word template (.docx) and describe everything a flow document built from it must fill.

Usage:
  python inspect_template.py <template.docx> --out <work folder>

Writes <work>/template-map.json and <work>/template-outline.txt and prints the outline.

The map gives every fillable part a stable ID, in document order:
  S<n>    heading (style "heading N" or "Title", or a paragraph with an outline level)
  P<n>    non-empty body paragraph that is not a heading (instructions, sample text, placeholders)
  T<n>    body table (rows, columns, cell texts; "form" = label/value cells, "rows" = header row + data rows)
  H<s>.T<n> / H<s>.P<n>   table / paragraph in the default header of section <s>; H<s>f. = first-page header,
                          H<s>e. = even-page header; F<s>. / F<s>f. / F<s>e. for footers
  C<n>    content control (w:sdt) with its tag/alias and placeholder text
Placeholders = text that looks like something to replace (DD/MM/YYYY, X.Y, <...>, [...], {{...}}, "Click or tap
here...", "Choose an item.", sample words such as "Lorem", "TBD", "XXX"), plus the text of every content control
(block, inline or in a table cell) that still shows its placeholder. Listed per item and in "placeholders".

profile = "flow-template" when the file is the user's Flow Template.docx itself (its 19 tables, its headings and its
own header placeholders X.Y and DD/MM/YYYY still there; fill_flowdoc.py fills it); otherwise "custom" (fill_template.py
fills it from content keyed by these IDs).
Standard library only. The template is only read.
"""
import argparse
import io
import json
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PH_PATTERNS = [r"\bDD/MM/YYYY\b", r"\bMM/DD/YYYY\b", r"\bYYYY-MM-DD\b", r"\bX\.Y\b", r"<[^<>\n]{1,60}>",
               r"\[[^\[\]\n]{1,60}\]", r"\{\{[^{}\n]{1,60}\}\}", r"«[^«»\n]{1,60}»",
               r"Click or tap here to enter text", r"Click or tap to enter a date", r"Click here to enter",
               r"Choose an item", r"\bLorem ipsum\b", r"\bTBD\b", r"\bXXX+\b"]
# the user's Flow Template.docx (fill_flowdoc.py): its Heading 1 sections in order
FLOW_TEMPLATE_HEADINGS = ["Purpose", "Brief Description", "Brief Process Steps", "Platform & Tools Involved",
                          "Process Map", "Detailed Description", "Detailed Process Steps", "Responsibilities",
                          "Elements Involved/Affected", "Relevant Actions", "Licenses Needed", "Definitions",
                          "Flows & Scripts Related", "Revision History", "Annex A: Codding",
                          "Annex B: Additional Technical Details", "Annex C: Additional Functional Details",
                          "Annex D: Flowchart"]
MAX_TEXT = 120


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def text_of(el):
    out = []
    for n in el.iter():
        if n.tag == W + "t" and n.text:
            out.append(n.text)
        elif n.tag in (W + "tab", W + "br"):
            out.append(" ")
    return norm("".join(out))


def placeholders(text):
    found = []
    for pat in PH_PATTERNS:
        found += [m.group(0) for m in re.finditer(pat, text)]
    return sorted(set(found))


def control_placeholders(el):
    """Text of the content controls inside el (inline or in cells) that still show their placeholder."""
    out = []
    for sdt in el.iter(W + "sdt"):
        pr = sdt.find(W + "sdtPr")
        content = sdt.find(W + "sdtContent")
        if pr is not None and pr.find(W + "showingPlcHdr") is not None and content is not None:
            t = text_of(content)
            if len(t) >= 8:   # a very short custom prompt (e.g. "Date") would also match its own label
                out.append(t)
    return out


def short(t):
    return t if len(t) <= MAX_TEXT else t[:MAX_TEXT - 3] + "..."


class Styles:
    def __init__(self, z=None, root=None):
        """Style names and outline levels, from z (zipfile of the .docx) or root (parsed styles.xml, lxml or ET)."""
        self.names = {}
        self.outline = {}
        if root is None and z is not None and "word/styles.xml" in z.namelist():
            root = ET.fromstring(z.read("word/styles.xml"))
        if root is not None:
            for s in root.iter(W + "style"):
                sid = s.get(W + "styleId")
                n = s.find(W + "name")
                self.names[sid] = (n.get(W + "val") if n is not None else sid) or sid
                ol = s.find(W + "pPr/" + W + "outlineLvl")
                if ol is not None:
                    self.outline[sid] = int(ol.get(W + "val"))

    def heading_level(self, p):
        ppr = p.find(W + "pPr")
        if ppr is None:
            return None
        ol = ppr.find(W + "outlineLvl")
        if ol is not None and int(ol.get(W + "val")) < 9:
            return int(ol.get(W + "val")) + 1
        st = ppr.find(W + "pStyle")
        if st is None:
            return None
        sid = st.get(W + "val")
        name = self.names.get(sid, sid).lower()
        m = re.match(r"heading\s*(\d)$", name)
        if m:
            return int(m.group(1))
        if name == "title":
            return 0
        if sid in self.outline and self.outline[sid] < 9:
            return self.outline[sid] + 1
        return None

    def style_name(self, p):
        st = p.find(W + "pPr/" + W + "pStyle")
        return self.names.get(st.get(W + "val"), st.get(W + "val")) if st is not None else "Normal"


def describe_table(tbl, tid):
    full = []
    for tr in tbl.findall(W + "tr"):
        full.append([" / ".join(t for t in (text_of(p) for p in tc.iter(W + "p")) if t) for tc in tr.findall(W + "tc")])
    rows = [[short(c) for c in r] for r in full]
    ncols = max((len(r) for r in rows), default=0)
    # "form": every row holds label/value pairs (a label ends with ":" or the row has an even number of cells
    # whose odd cells are short labels); "rows": header row + data rows
    labels = [c for r in rows for c in r[::2] if c.endswith(":")]
    kind = "form" if labels and len(labels) >= max(1, len(rows) // 2) else "rows"
    ph = sorted(set([p for r in full for c in r for p in placeholders(c)] + control_placeholders(tbl)))
    d = {"id": tid, "kind": kind, "rows": len(rows), "cols": ncols, "cells": rows}
    if ph:
        d["placeholders"] = ph
    return d


def walk(container, styles, prefix, items, counters, elements=None):
    """Body or header/footer children in document order; block content controls with tables or headings are
    entered. elements (optional dict) receives ID -> element, for fill_template.py."""
    def add(item, el):
        items.append(item)
        if elements is not None:
            elements[item["id"]] = el
    for el in container:
        if el.tag == W + "sdt":
            pr = el.find(W + "sdtPr")
            tag = pr.find(W + "tag") if pr is not None else None
            alias = pr.find(W + "alias") if pr is not None else None
            content = el.find(W + "sdtContent")
            # a block control that wraps tables or headings is walked like the body; any other is one item
            if content is not None and (content.find(W + "tbl") is not None or any(
                    styles.heading_level(p) is not None for p in content.findall(W + "p"))):
                walk(content, styles, prefix, items, counters, elements)
                continue
            counters["C"] += 1
            t = text_of(content) if content is not None else ""
            # Word marks a control that still shows its placeholder text with w:showingPlcHdr
            shows_ph = pr is not None and pr.find(W + "showingPlcHdr") is not None
            add({"id": "%sC%d" % (prefix, counters["C"]), "kind": "control",
                 "tag": tag.get(W + "val") if tag is not None else "",
                 "alias": alias.get(W + "val") if alias is not None else "", "text": short(t),
                 "placeholders": sorted(set(placeholders(t) + ([t] if shows_ph and t else [])))}, el)
        elif el.tag == W + "p":
            t = text_of(el)
            lvl = styles.heading_level(el)
            if lvl is not None and t:
                counters["S"] += 1
                add({"id": "%sS%d" % (prefix, counters["S"]), "kind": "heading", "level": lvl, "text": t,
                     "style": styles.style_name(el)}, el)
            elif t:
                counters["P"] += 1
                d = {"id": "%sP%d" % (prefix, counters["P"]), "kind": "paragraph", "text": short(t),
                     "style": styles.style_name(el)}
                ph = sorted(set(placeholders(t) + control_placeholders(el)))
                if ph:
                    d["placeholders"] = ph
                if el.find(".//" + W + "drawing") is not None:
                    d["picture"] = True
                add(d, el)
            elif el.find(".//" + W + "drawing") is not None:
                counters["P"] += 1
                add({"id": "%sP%d" % (prefix, counters["P"]), "kind": "paragraph", "text": "",
                     "picture": True, "style": styles.style_name(el)}, el)
        elif el.tag == W + "tbl":
            counters["T"] += 1
            add(describe_table(el, "%sT%d" % (prefix, counters["T"])), el)


def flow_template_profile(headings, tables, header_placeholders):
    """The user's Flow Template.docx itself: exactly its 19 tables (Step / Revision cells, as fill_flowdoc.py tests),
    its section headings, and its own header placeholders still unfilled. A finished flow document (extra annex
    tables, filled header) is not a template."""
    h1 = [h["text"] for h in headings if h["level"] == 1]
    if [h for h in FLOW_TEMPLATE_HEADINGS if h in h1] != FLOW_TEMPLATE_HEADINGS or len(tables) != 19:
        return False
    if not {"X.Y", "DD/MM/YYYY"} <= set(header_placeholders):
        return False
    try:
        return "Step" in tables[4]["cells"][0][1] and "Revision" in tables[15]["cells"][0][0]
    except IndexError:
        return False


def scan(body, styles, header_part):
    """Body + headers/footers of every section, in the order of main(). header_part(rId) -> (key, root element).
    Returns (items, sections, elements). Header/footer prefixes: H<s>. default, H<s>f. first page, H<s>e. even."""
    items, elements, counters = [], {}, {"S": 0, "P": 0, "T": 0, "C": 0}
    walk(body, styles, "", items, counters, elements)
    sections, done = [], {}
    for s, sp in enumerate(body.iter(W + "sectPr"), 1):
        sec = {"section": s, "header": [], "footer": []}
        for kind, tag, letter in (("header", "headerReference", "H"), ("footer", "footerReference", "F")):
            for ref in sp.findall(W + tag):
                key, root = header_part(ref.get(R + "id"))
                if key in done:   # same part as an earlier section: point to it
                    sec[kind].append({"type": ref.get(W + "type"), "same_as": done[key]})
                    continue
                prefix = "%s%d%s." % (letter, s, {"first": "f", "even": "e"}.get(ref.get(W + "type"), ""))
                done[key] = prefix.rstrip(".")
                hitems = []
                walk(root, styles, prefix, hitems, {"S": 0, "P": 0, "T": 0, "C": 0}, elements)
                sec[kind].append({"type": ref.get(W + "type"), "part": key, "items": hitems})
        sections.append(sec)
    return items, sections, elements


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # Windows consoles default to cp1252
    ap = argparse.ArgumentParser(description="Describe a Word template for flow-doc")
    ap.add_argument("template")
    ap.add_argument("--out", required=True, help="work folder for template-map.json and template-outline.txt")
    a = ap.parse_args()

    z = zipfile.ZipFile(a.template)
    styles = Styles(z)
    doc = ET.fromstring(z.read("word/document.xml"))
    body = doc.find(W + "body")
    rels = ET.fromstring(z.read("word/_rels/document.xml.rels"))
    target = {r.get("Id"): r.get("Target") for r in rels}
    part = lambda rid: ("word/" + target[rid], ET.fromstring(z.read("word/" + target[rid])))
    items, sections, _ = scan(body, styles, part)

    headings = [i for i in items if i["kind"] == "heading"]
    tables = [i for i in items if i["id"].startswith("T")]
    hdr_items = [x for sec in sections for k in ("header", "footer") for h in sec[k] for x in h.get("items", [])]
    hdr_ph = [p for i in hdr_items if i["id"].startswith("H") for p in i.get("placeholders", [])]
    profile = "flow-template" if flow_template_profile(headings, tables, hdr_ph) else "custom"
    ph = sorted(set(p for i in items + hdr_items for p in i.get("placeholders", [])))

    out = {"template": os.path.abspath(a.template), "profile": profile, "body": items, "sections": sections,
           "placeholders": ph}
    os.makedirs(a.out, exist_ok=True)
    with io.open(os.path.join(a.out, "template-map.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)

    lines = ["TEMPLATE %s" % os.path.basename(a.template), "PROFILE %s" % profile, ""]

    def show(item, indent=""):
        k = item["kind"]
        if k == "heading":
            lines.append("%s%-8s %s%s" % (indent, item["id"], "  " * max(item["level"] - 1, 0), item["text"]))
        elif k == "paragraph":
            lines.append("%s%-8s   para: %s%s" % (indent, item["id"], item["text"] or "(picture)",
                                                  "  [placeholders: %s]" % ", ".join(item["placeholders"]) if item.get("placeholders") else ""))
        elif k == "control":
            lines.append("%s%-8s   control tag='%s' alias='%s': %s" % (indent, item["id"], item["tag"], item["alias"], item["text"]))
        else:
            lines.append("%s%-8s   table %s %dx%d" % (indent, item["id"], item["kind"], item["rows"], item["cols"]))
            for r, row in enumerate(item["cells"][:4], 1):
                lines.append("%s           r%d: %s" % (indent, r, " | ".join(row)))
            if item["rows"] > 4:
                lines.append("%s           ... %d more rows" % (indent, item["rows"] - 4))
    for sec in sections:
        for kind in ("header", "footer"):
            for h in sec[kind]:
                if "same_as" in h:
                    lines.append("section %d %s (%s): same as %s" % (sec["section"], kind, h["type"], h["same_as"]))
                    continue
                lines.append("section %d %s (%s):" % (sec["section"], kind, h["type"]))
                for i in h["items"]:
                    show(i, "  ")
    lines.append("body:")
    for i in items:
        show(i, "  ")
    lines += ["", "placeholders: %s" % (", ".join(ph) or "none")]
    outline = "\n".join(lines) + "\n"
    with io.open(os.path.join(a.out, "template-outline.txt"), "w", encoding="utf-8") as f:
        f.write(outline)
    sys.stdout.write(outline)


if __name__ == "__main__":
    main()
