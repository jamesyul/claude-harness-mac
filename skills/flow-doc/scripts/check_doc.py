"""Check a generated flow document; render its PDF pages only when a PDF is supplied.

Usage:
  python check_doc.py <file.docx> [--facts flow-facts.json] [--template-map template-map.json] [--pdf file.pdf]
                      [--pages-out folder] [--out check.txt]

The structural checks run on the .docx alone. The PDF is exported by the user from Word (File > Save as PDF);
pass it with --pdf to render the pages for the visual check.

Checks (FAIL = must fix; WARN = review):
  - package: every XML part parses; modern format (compatibilityMode 15, no Compatibility Mode banner in Word);
    no updateFields in settings (it makes Word prompt on open); w14:paraId values unique
  - document properties: core Title = header Name, custom Revision = header Rev
  - no template placeholders or [TO CONFIRM] markers left
  - both headers (main + annexes) filled with the same Name / Rev / Release Date
  - Heading 1 order = template order (14 sections incl. "Flows & Scripts Related") + Annex A-D (+E)
  - Revision History contains the current Rev and date
  - file name = <DEPT>[_<SUBDEPT>]-<FlowName>_V<nn>_Details_<YYYYMMDD>, consistent with Rev and date
  - Annex D contains the diagram picture
  - every action and trigger of flow-facts.json is named somewhere in the document
  - only with --pdf: PDF pages rendered to PNG with pdftoppm (PATH or the WinGet Poppler folder)
With --template-map of a "custom" template (inspect_template.py), the checks that belong to the user's Flow
Template (header fields, its 18 headings, revision row, file name pattern, Annex D) are replaced by:
  - no placeholder of the template map left (body, headers and footers)
  - every heading of the template still there, in the template order (missing = WARN, reordered = FAIL)
  - core Title set (WARN if empty); a picture somewhere in the body (WARN if none: the diagram)
Package checks, action coverage and --pdf work the same in both modes.
Standard library only.
"""
import argparse
import glob
import io
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
import xml.etree.ElementTree as ET

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
W14 = "{http://schemas.microsoft.com/office/word/2010/wordml}"
DC = "{http://purl.org/dc/elements/1.1/}"
CUSTOM = "{http://schemas.openxmlformats.org/officeDocument/2006/custom-properties}"
VT = "{http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
PLACEHOLDERS = ["X.Y", "DD/MM/YYYY", "Automated / Instant / Scheduled", "How will help", "How works",
                "Action name in the flow", "Library/Site/", "Platform/Tool/", "[TO CONFIRM]", "Due to the simplicity"]
CANONICAL = ["Purpose", "Brief Description", "Brief Process Steps", "Platform & Tools Involved", "Process Map",
             "Detailed Description", "Detailed Process Steps", "Responsibilities", "Elements Involved/Affected",
             "Relevant Actions", "Licenses Needed", "Definitions", "Flows & Scripts Related", "Revision History",
             "Annex A: Codding", "Annex B: Additional Technical Details", "Annex C: Additional Functional Details",
             "Annex D: Flowchart"]
POPPLER_FALLBACK = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\oschwartz10612.Poppler_Microsoft.Winget.Source_8wekyb3d8bbwe")


def text_of(el):
    out = []
    for n in el.iter():
        if n.tag == W + "t" and n.text:
            out.append(n.text)
        elif n.tag == W + "tab":
            out.append(" ")
    return "".join(out)


def norm(s):
    return re.sub(r"\s+", " ", s).strip()


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # Windows consoles default to cp1252
    ap = argparse.ArgumentParser()
    ap.add_argument("docx")
    ap.add_argument("--facts")
    ap.add_argument("--template-map")
    ap.add_argument("--pdf")
    ap.add_argument("--pages-out")
    ap.add_argument("--out")
    a = ap.parse_args()
    res = []

    def rep(level, msg):
        res.append("%s  %s" % (level, msg))

    z = zipfile.ZipFile(a.docx)
    tmap = None
    if a.template_map:
        with io.open(a.template_map, encoding="utf-8") as f:
            tmap = json.load(f)
    custom = bool(tmap) and tmap.get("profile") == "custom"

    # 0. package and format
    bad = []
    for n in z.namelist():
        if n.endswith((".xml", ".rels")):
            try:
                ET.fromstring(z.read(n))
            except ET.ParseError as e:
                bad.append("%s (%s)" % (n, e))
    rep("FAIL" if bad else "PASS", "XML parts parse: %s" % ("; ".join(bad) or "all"))
    settings = ET.fromstring(z.read("word/settings.xml"))
    mode = [c.get(W + "val") for c in settings.iter(W + "compatSetting") if c.get(W + "name") == "compatibilityMode"]
    rep("PASS" if mode == ["15"] else "FAIL", "compatibility mode: %s (15 = modern format, no Compatibility Mode)"
        % (", ".join(mode) or "not set"))
    rep("WARN" if settings.find(W + "updateFields") is not None else "PASS",
        "updateFields %s" % ("set: Word will prompt to update fields on open" if settings.find(W + "updateFields") is not None else "not set"))

    seen, dup = set(), set()
    for n in z.namelist():
        if n.startswith("word/") and n.endswith(".xml") and not bad:
            for el in ET.fromstring(z.read(n)).iter():
                pid = el.get(W14 + "paraId")
                if pid:
                    (dup if pid in seen else seen).add(pid)
    rep("FAIL" if dup else "PASS", "w14:paraId unique: %s" % (", ".join(sorted(dup)[:5]) if dup else "yes (%d)" % len(seen)))

    doc = ET.fromstring(z.read("word/document.xml"))
    body = doc.find(W + "body")
    paras = list(body.iter(W + "p"))
    body_text = norm(" ".join(text_of(p) for p in paras))

    # headers referenced by the sections
    rels = ET.fromstring(z.read("word/_rels/document.xml.rels"))
    target = {r.get("Id"): r.get("Target") for r in rels}
    header_texts, footer_texts = [], []
    for sp in body.iter(W + "sectPr"):
        for hr in sp.findall(W + "headerReference"):
            part = "word/" + target[hr.get(R + "id")]
            header_texts.append(norm(text_of(ET.fromstring(z.read(part)))))
        for fr in sp.findall(W + "footerReference"):
            part = "word/" + target[fr.get(R + "id")]
            footer_texts.append(norm(text_of(ET.fromstring(z.read(part)))))

    # 1. placeholders (custom template: the ones its map lists)
    all_text = body_text + " " + " ".join(header_texts + (footer_texts if custom else []))
    wanted = (tmap.get("placeholders", []) + ["[TO CONFIRM]"]) if custom else PLACEHOLDERS
    left = [p for p in wanted if norm(p) and norm(p) in all_text]
    rep("FAIL" if left else "PASS", "placeholders left: %s" % (", ".join(left) or "none"))

    if custom:
        heads = []
        for p in paras:
            if p.find(W + "pPr/" + W + "pStyle") is not None or p.find(W + "pPr/" + W + "outlineLvl") is not None:
                heads.append(norm(text_of(p)))
        want = [norm(i["text"]) for i in tmap.get("body", []) if i.get("kind") == "heading"]
        missing = [h for h in want if h not in heads]
        present = [h for h in want if h in heads]
        order = [h for h in heads if h in want]
        rep("WARN" if missing else "PASS", "template headings kept: %d/%d%s" % (
            len(present), len(want), ("; missing: " + " | ".join(missing)) if missing else ""))
        uniq = lambda xs: [x for k, x in enumerate(xs) if x not in xs[:k]]   # first occurrences, in order
        rep("PASS" if uniq(order) == uniq(present) else "FAIL", "template heading order: %s" % " | ".join(uniq(order)))
        title = ET.fromstring(z.read("docProps/core.xml")).findtext(DC + "title") or ""
        rep("PASS" if title.strip() else "WARN", "document property Title: '%s'" % title)
        has_pic = any(p.find(".//" + W + "drawing") is not None for p in paras)
        rep("PASS" if has_pic else "WARN", "diagram picture %s" % ("present" if has_pic else "missing"))
        name = None

    if not custom:
        # 2. headers
        m = re.search(r"Name:\s*(.+?)\s*Rev:\s*(\S+)\s*Release Date:\s*(\d{2}/\d{2}/\d{4})", header_texts[0]) if header_texts else None
        if not m:
            rep("FAIL", "main header not parsed")
            name = rev = date = None
        else:
            name, rev, date = m.group(1), m.group(2), m.group(3)
            same = all(name in h and ("Rev: " + rev) in h.replace("Rev:", "Rev: ").replace("  ", " ") and date in h for h in header_texts)
            rep("PASS" if len(header_texts) >= 2 and same else "FAIL",
                "headers (%d) share Name='%s' Rev=%s Date=%s" % (len(header_texts), name, rev, date))
            title = ET.fromstring(z.read("docProps/core.xml")).findtext(DC + "title") or ""
            crev = ""
            if "docProps/custom.xml" in z.namelist():
                for prop in ET.fromstring(z.read("docProps/custom.xml")).findall(CUSTOM + "property"):
                    if prop.get("name") == "Revision":
                        crev = prop.findtext(VT + "lpwstr") or ""
            rep("PASS" if norm(title) == norm(name) and crev == rev else "FAIL",
                "document properties: Title='%s' Revision='%s'" % (title, crev))
            if "Type:" in header_texts[0] and "Trigger:" in header_texts[0]:
                t = re.search(r"Type:\s*(\S+)\s*Trigger:\s*(.+)$", header_texts[0])
                rep("PASS" if t and t.group(1) in ("Automated", "Instant", "Scheduled") and t.group(2).strip() else "FAIL",
                    "header Type/Trigger: %s" % (t.group(0) if t else "missing"))

        # 3. heading order
        heads = []
        for p in paras:
            st = p.find(W + "pPr/" + W + "pStyle")
            if st is not None and st.get(W + "val") == "Heading1":
                heads.append(norm(text_of(p)))
        expected = CANONICAL + [h for h in heads if h.startswith("Annex E")]
        rep("PASS" if heads == expected else "FAIL", "Heading 1 order: %s" % (" | ".join(heads)))

        # 4. revision history + file name
        if rev and date:
            rep("PASS" if re.search(re.escape(rev) + r"\s+" + re.escape(date), body_text) else "FAIL",
                "Revision History has a row '%s %s'" % (rev, date))
            base = os.path.splitext(os.path.basename(a.docx))[0]
            fm = re.match(r"^[A-Z]+(?:_[A-Z]+)?-[A-Za-z0-9&]+_V(\d{2})_Details_(\d{8})$", base)
            if not fm:
                rep("FAIL", "file name '%s' does not follow <DEPT>[_<SUBDEPT>]-<FlowName>_V<nn>_Details_<YYYYMMDD>" % base)
            else:
                d = date.split("/")
                ok = fm.group(2) == d[2] + d[1] + d[0] and int(fm.group(1)) == int(rev.split(".")[0])
                rep("PASS" if ok else "FAIL", "file name '%s' matches Rev %s and date %s" % (base, rev, date))

        # 5. Annex D picture
        after_d, has_pic = False, False
        for p in paras:
            if "Annex D: Flowchart" in text_of(p):
                after_d = True
            if after_d and p.find(".//" + W + "drawing") is not None:
                has_pic = True
        rep("PASS" if has_pic else "WARN", "Annex D diagram picture %s" % ("present" if has_pic else "missing (tables-only fallback?)"))

    # 6. coverage of actions
    if a.facts:
        with io.open(a.facts, encoding="utf-8") as f:
            facts = json.load(f)
        names = [t["name"] for t in facts.get("triggers", [])] + [x["name"] for x in facts.get("actions", [])]
        missing = [n for n in names if norm(n) not in body_text]
        rep("PASS" if not missing else "FAIL", "actions named in the document: %d/%d%s" % (
            len(names) - len(missing), len(names), ("; missing: " + "; ".join(missing)) if missing else ""))
        fn = norm(facts.get("displayName") or "")
        if name and fn and fn != norm(name):
            rep("WARN", "header Name '%s' differs from the flow display name '%s'" % (name, fn))

    # 7. PDF pages
    if a.pdf:
        exe = shutil.which("pdftoppm")
        if not exe:
            hits = glob.glob(os.path.join(POPPLER_FALLBACK, "poppler-*", "Library", "bin", "pdftoppm.exe"))
            exe = hits[0] if hits else None
        if not exe:
            rep("WARN", "pdftoppm not found: pages not rendered")
        else:
            out = a.pages_out or os.path.join(os.path.dirname(os.path.abspath(a.pdf)), "pages")
            os.makedirs(out, exist_ok=True)
            for old in glob.glob(os.path.join(out, "page-*.png")):
                os.remove(old)
            subprocess.run([exe, "-png", "-r", "70", a.pdf, os.path.join(out, "page")], check=True)
            n = len(glob.glob(os.path.join(out, "page-*.png")))
            rep("PASS" if n > 0 else "FAIL", "PDF rendered: %d pages -> %s (open them and look)" % (n, out))

    report = "\n".join(res)
    status = "RESULT: FAIL" if any(r.startswith("FAIL") for r in res) else "RESULT: PASS"
    report += "\n" + status + "\n"
    if a.out:
        with io.open(a.out, "w", encoding="utf-8") as f:
            f.write(report)
    print(report)
    sys.exit(1 if status.endswith("FAIL") else 0)


if __name__ == "__main__":
    main()
