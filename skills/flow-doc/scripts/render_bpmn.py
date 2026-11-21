"""Render a BPMN-style process map (Annex D) from diagram.json to SVG, HTML and PNG.

The visual style follows the user's examples: nodes labelled by ID only, pastel colours,
a "BPMN 2.0 notation" legend with the prefixes used, and an optional "Responsible role" legend.
PNG is produced with Microsoft Edge headless (no extra Python packages).

diagram.json:
{
  "title": "DM_DOCCON | Timed Auto Check In",
  "subtitle": "BPMN 2.0 process diagram - nodes labelled by ID (see codification tables, Annex D)",
  "col_width": 150, "row_height": 64,
  "roles": [{"key": "system", "label": "Service Account - system execution", "fill": "#dae8fc", "stroke": "#6c8ebf"}],
  "nodes": [{"id": "E-ST1", "col": 1, "row": 0, "role": "system"}, {"id": "A-TA1", "col": 3, "row": 5, "text": "note"}],
  "edges": [{"from": "E-ST1", "to": "T-SV1", "label": "", "side": "left|right", "via": [[c, r], ...], "dashed": false}]
}
The node type comes from the ID prefix (E-ST, E-SN, E-TI, E-EN, E-TE, E-BN, G-EX, G-PL, T-SV, T-SC, T-US,
T-SD, C-TI, C-CI, C-MI, S-MI, D-ST, D-OB, A-TA).

Usage: python render_bpmn.py diagram.json --out <folder>   (writes bpmn.svg, bpmn.html, bpmn.png)
"""
import argparse
import html
import io
import json
import os
import shutil
import subprocess
import sys

TYPES = {
    "E-ST": "Message Start Event", "E-SN": "None Start Event", "E-TI": "Timer Start Event",
    "E-EN": "None End Event", "E-TE": "Terminate End Event", "E-BN": "Boundary Event",
    "G-EX": "Exclusive Gateway (XOR)", "G-PL": "Parallel Gateway (AND)",
    "T-SV": "Service Task", "T-SC": "Script Task", "T-US": "User Task", "T-SD": "Send Task",
    "C-TI": "Timer Intermediate Catch Event", "C-CI": "Conditional Intermediate Catch Event",
    "C-MI": "Message Intermediate Catch Event", "S-MI": "Multi-Instance Sub-Process",
    "D-ST": "Data Store", "D-OB": "Data Object", "A-TA": "Text Annotation",
}
TASK_FILL = {"T-SV": ("#dae8fc", "#6c8ebf"), "T-SC": ("#f5f5f5", "#8c8c8c"), "T-US": ("#d5e8d4", "#82b366"),
             "T-SD": ("#d0eeee", "#4a9a9a"), "S-MI": ("#e1d5e7", "#9673a6")}
EDGE = "#555555"
FONT = "Segoe UI, Arial, sans-serif"


def prefix(node_id):
    return node_id.split(".")[0].rstrip("0123456789")


def half(p):
    if p.startswith("T-") or p == "S-MI":
        return 55, 18
    if p.startswith("E-") or p.startswith("C-"):
        return 15, 15
    if p.startswith("G-"):
        return 21, 21
    if p == "D-ST":
        return 24, 20
    if p == "D-OB":
        return 16, 20
    return 70, 22  # annotation


def icon(p, x, y):
    """Small glyph drawn inside (events) or at the top-left corner (tasks)."""
    s = []
    if p in ("E-ST", "C-MI", "T-SD"):
        fill = "#4a9a9a" if p == "T-SD" else "none"
        s.append('<rect x="%.1f" y="%.1f" width="12" height="8" fill="%s" stroke="#444" stroke-width="1"/>' % (x - 6, y - 4, fill))
        s.append('<path d="M%.1f %.1f L%.1f %.1f L%.1f %.1f" fill="none" stroke="%s" stroke-width="1"/>' % (
            x - 6, y - 4, x, y + 1, x + 6, y - 4, "#fff" if p == "T-SD" else "#444"))
    elif p in ("E-TI", "C-TI"):
        s.append('<circle cx="%.1f" cy="%.1f" r="7" fill="#fff" stroke="#444"/>' % (x, y))
        s.append('<path d="M%.1f %.1f L%.1f %.1f L%.1f %.1f" fill="none" stroke="#444"/>' % (x, y - 5, x, y, x + 4, y))
    elif p == "C-CI":
        s.append('<rect x="%.1f" y="%.1f" width="10" height="11" fill="#fff" stroke="#444"/>' % (x - 5, y - 5.5))
        for k in (-2.5, 0, 2.5):
            s.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#444"/>' % (x - 3, y + k, x + 3, y + k))
    elif p == "T-SV":
        s.append('<circle cx="%.1f" cy="%.1f" r="4" fill="none" stroke="#444"/><circle cx="%.1f" cy="%.1f" r="1.5" fill="#444"/>' % (x, y, x, y))
    elif p == "T-SC":
        s.append('<rect x="%.1f" y="%.1f" width="9" height="11" fill="#fff" stroke="#444"/>' % (x - 4.5, y - 5.5))
        for k in (-2.5, 0, 2.5):
            s.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#444"/>' % (x - 2.5, y + k, x + 2.5, y + k))
    elif p == "T-US":
        s.append('<circle cx="%.1f" cy="%.1f" r="2.5" fill="none" stroke="#444"/>' % (x, y - 2.5))
        s.append('<path d="M%.1f %.1f Q%.1f %.1f %.1f %.1f" fill="none" stroke="#444"/>' % (x - 5, y + 5, x, y - 2, x + 5, y + 5))
    return "".join(s)


def shape(n, cx, cy, roles):
    p = prefix(n["id"])
    nid = html.escape(n["id"])
    out = []
    if p.startswith("T-") or p == "S-MI":
        fill, stroke = TASK_FILL.get(p, ("#dae8fc", "#6c8ebf"))
        if n.get("role") in roles and p != "S-MI":
            fill, stroke = roles[n["role"]]["fill"], roles[n["role"]]["stroke"]
        out.append('<rect x="%.1f" y="%.1f" width="110" height="36" rx="6" fill="%s" stroke="%s" stroke-width="1.3"/>' % (cx - 55, cy - 18, fill, stroke))
        out.append(icon(p, cx - 44, cy - 8))
        if p == "S-MI":
            for k in (-3, 0, 3):
                out.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="#444" stroke-width="1.3"/>' % (cx + k, cy + 9, cx + k, cy + 15))
            out.append('<rect x="%.1f" y="%.1f" width="9" height="9" fill="#fff" stroke="#444"/><path d="M%.1f %.1f h5 M%.1f %.1f v5" stroke="#444"/>' % (
                cx - 49, cy - 13, cx - 47, cy - 8.5, cx - 44.5, cy - 11))
        out.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-size="11" font-weight="700" fill="#1f2d3d">%s</text>' % (cx, cy + 4, nid))
    elif p.startswith("E-") or p.startswith("C-"):
        if p in ("E-ST", "E-SN", "E-TI"):
            fill, stroke, sw = "#d5e8d4", "#4f9a4f", 1.5
        elif p in ("E-EN", "E-TE"):
            fill, stroke, sw = "#f8cecc", "#c0392b", 3
        else:
            fill, stroke, sw = "#e1d5e7", "#9673a6", 1.5
        out.append('<circle cx="%.1f" cy="%.1f" r="15" fill="%s" stroke="%s" stroke-width="%s"/>' % (cx, cy, fill, stroke, sw))
        if p.startswith("C-") or p == "E-BN":
            out.append('<circle cx="%.1f" cy="%.1f" r="11.5" fill="none" stroke="%s" stroke-width="1.2"%s/>' % (
                cx, cy, stroke, ' stroke-dasharray="3 2"' if p == "E-BN" else ""))
        if p == "E-TE":
            out.append('<circle cx="%.1f" cy="%.1f" r="8" fill="#222"/>' % (cx, cy))
        out.append(icon(p, cx, cy))
        color = stroke
        out.append('<text x="%.1f" y="%.1f" font-size="10" font-weight="700" fill="%s">%s</text>' % (cx + 19, cy + 17, color, nid))
    elif p.startswith("G-"):
        out.append('<path d="M%.1f %.1f L%.1f %.1f L%.1f %.1f L%.1f %.1f Z" fill="#fff2cc" stroke="#d6b656" stroke-width="1.5"/>' % (
            cx, cy - 21, cx + 21, cy, cx, cy + 21, cx - 21, cy))
        if p == "G-EX":
            out.append('<path d="M%.1f %.1f L%.1f %.1f M%.1f %.1f L%.1f %.1f" stroke="#7a5c00" stroke-width="2.2"/>' % (
                cx - 6, cy - 6, cx + 6, cy + 6, cx + 6, cy - 6, cx - 6, cy + 6))
        else:
            out.append('<path d="M%.1f %.1f L%.1f %.1f M%.1f %.1f L%.1f %.1f" stroke="#7a5c00" stroke-width="2.2"/>' % (
                cx, cy - 8, cx, cy + 8, cx - 8, cy, cx + 8, cy))
        out.append('<text x="%.1f" y="%.1f" font-size="10" font-weight="700" fill="#9a7b00">%s</text>' % (cx + 24, cy - 12, nid))
    elif p == "D-ST":
        out.append('<path d="M%.1f %.1f v28 a24 7 0 0 0 48 0 v-28" fill="#fff2cc" stroke="#d6b656" stroke-width="1.3"/>' % (cx - 24, cy - 14))
        out.append('<ellipse cx="%.1f" cy="%.1f" rx="24" ry="7" fill="#fff2cc" stroke="#d6b656" stroke-width="1.3"/>' % (cx, cy - 14))
        out.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-size="10" font-weight="700" fill="#7a5c00">%s</text>' % (cx, cy + 6, nid))
    elif p == "D-OB":
        out.append('<path d="M%.1f %.1f h22 l10 10 v30 h-32 Z" fill="#fff2cc" stroke="#d6b656" stroke-width="1.3"/>' % (cx - 16, cy - 20))
        out.append('<text x="%.1f" y="%.1f" text-anchor="middle" font-size="9" font-weight="700" fill="#7a5c00">%s</text>' % (cx, cy + 34, nid))
    else:  # annotation
        lines = wrap(n.get("text", ""), 34)
        h = 14 * (len(lines) + 1) + 6
        out.append('<path d="M%.1f %.1f h-8 v%.1f h8" fill="none" stroke="#888" stroke-width="1.2"/>' % (cx - 62, cy - h / 2, h))
        out.append('<text x="%.1f" y="%.1f" font-size="10" font-weight="700" fill="#555">%s</text>' % (cx - 64, cy - h / 2 + 12, nid))
        for i, ln in enumerate(lines):
            out.append('<text x="%.1f" y="%.1f" font-size="9.5" fill="#555">%s</text>' % (cx - 64, cy - h / 2 + 26 + 13 * i, html.escape(ln)))
    return "".join(out)


def wrap(text, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 > width and cur:
            lines.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    if cur:
        lines.append(cur)
    return lines


def clip(pt, toward, p):
    """Move a centre point to the boundary of its shape along an axis-aligned segment."""
    hx, hy = half(p)
    x, y = pt
    tx, ty = toward
    if abs(tx - x) >= abs(ty - y):
        return (x + (hx if tx > x else -hx), y)
    return (x, y + (hy if ty > y else -hy))


def route(e, pos, cfg):
    s, t = pos[e["from"]], pos[e["to"]]
    cw, rh = cfg["col_width"], cfg["row_height"]
    ps, pt = prefix(e["from"]), prefix(e["to"])
    if e.get("via"):
        pts = [s] + [grid(v, cfg) for v in e["via"]] + [t]
        path = [pts[0]]
        for a, b in zip(pts, pts[1:]):
            if a[0] != b[0] and a[1] != b[1]:
                path.append((a[0], b[1]))
            path.append(b)
    elif s[0] == t[0] or s[1] == t[1]:
        if s[0] == t[0] and t[1] < s[1]:  # loop back in the same column
            dx = (-1 if e.get("side", "left") == "left" else 1) * cw * 0.45
            path = [s, (s[0] + dx, s[1]), (s[0] + dx, t[1]), t]
        else:
            path = [s, t]
    elif t[1] > s[1]:
        mid = s[1] + rh / 2 if ps.startswith("G-") else t[1] - rh / 2
        path = [s, (s[0], mid), (t[0], mid), t]
    else:
        path = [s, (t[0], s[1]), t] if e.get("side") != "vertical-first" else [s, (s[0], t[1]), t]
    path[0] = clip(path[0], path[1], ps)
    path[-1] = clip(path[-1], path[-2], pt)
    return path


def grid(v, cfg):
    return (cfg["left"] + v[0] * cfg["col_width"] + cfg["col_width"] / 2, cfg["top"] + v[1] * cfg["row_height"] + cfg["row_height"] / 2)


def legend(used, roles, x, y):
    items = [p for p in TYPES if p in used and p != "A-TA"] + (["A-TA"] if "A-TA" in used else [])
    h = 30 + 22 * len(items)
    out = ['<rect x="%.1f" y="%.1f" width="250" height="%d" rx="6" fill="#fff" stroke="#ccc"/>' % (x, y, h),
           '<text x="%.1f" y="%.1f" font-size="11" font-weight="700" fill="#333">BPMN 2.0 notation</text>' % (x + 12, y + 19)]
    for i, p in enumerate(items):
        yy = y + 38 + 22 * i
        sample = {"id": p + "0", "text": ""}
        g = shape(sample, 0, 0, {}) if p != "A-TA" else '<path d="M-6 -12 h-8 v24 h8" fill="none" stroke="#888" stroke-width="2"/>'

        scale = 0.42 if (p.startswith("T-") or p == "S-MI") else 0.6
        out.append('<g transform="translate(%.1f,%.1f) scale(%.2f)">%s</g>' % (x + 32, yy - 4, scale, strip_text(g)))
        out.append('<text x="%.1f" y="%.1f" font-size="10" fill="#333">%s %s</text>' % (x + 62, yy, p, html.escape(TYPES[p])))
    y2 = y + h + 12
    if roles:
        rh = 30 + 22 * len(roles)
        out.append('<rect x="%.1f" y="%.1f" width="250" height="%d" rx="6" fill="#fff" stroke="#ccc"/>' % (x, y2, rh))
        out.append('<text x="%.1f" y="%.1f" font-size="11" font-weight="700" fill="#333">Colour = responsible role</text>' % (x + 12, y2 + 19))
        for i, r in enumerate(roles.values()):
            yy = y2 + 38 + 22 * i
            out.append('<rect x="%.1f" y="%.1f" width="30" height="12" rx="3" fill="%s" stroke="%s"/>' % (x + 16, yy - 10, r["fill"], r["stroke"]))
            out.append('<text x="%.1f" y="%.1f" font-size="10" fill="#333">%s</text>' % (x + 56, yy, html.escape(r["label"])))
        y2 += rh
    return "".join(out), y2


def strip_text(svg):
    import re
    return re.sub(r"<text[^>]*>.*?</text>", "", svg)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("diagram")
    ap.add_argument("--out", required=True)
    # headless Chromium browser: Edge on Windows; Edge or Chrome on macOS; first one found on PATH elsewhere
    browsers = {"win32": [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"],
                "darwin": ["/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                           "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]}.get(sys.platform, [])
    browsers += [shutil.which(n) or "" for n in ("microsoft-edge", "google-chrome", "chromium")]
    ap.add_argument("--edge", default=next((b for b in browsers if b and os.path.exists(b)), browsers[0] if browsers else "msedge"))
    ap.add_argument("--no-png", action="store_true")
    a = ap.parse_args()
    with io.open(a.diagram, encoding="utf-8-sig") as f:
        d = json.load(f)
    cfg = {"col_width": d.get("col_width", 150), "row_height": d.get("row_height", 64), "left": 30, "top": 80}
    roles = {r["key"]: r for r in d.get("roles", [])}
    cols = max(n["col"] for n in d["nodes"]) + 1
    rows = max(n["row"] for n in d["nodes"]) + 1
    pos = {n["id"]: grid((n["col"], n["row"]), cfg) for n in d["nodes"]}
    width = int(cfg["left"] + cols * cfg["col_width"] + 30 + 270)
    body_h = cfg["top"] + rows * cfg["row_height"] + 40
    used = {prefix(n["id"]) for n in d["nodes"]}
    leg, leg_bottom = legend(used, roles, width - 270, cfg["top"])
    height = int(max(body_h, leg_bottom + 20))

    parts = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="%s">' % (width, height, width, height, FONT),
             '<defs><marker id="arr" markerWidth="9" markerHeight="9" refX="8" refY="4.5" orient="auto"><path d="M0 0 L9 4.5 L0 9 Z" fill="%s"/></marker></defs>' % EDGE,
             '<rect width="100%" height="100%" fill="#ffffff"/>',
             '<text x="%d" y="34" text-anchor="middle" font-size="17" font-weight="700" fill="#c0392b">%s</text>' % (width / 2, html.escape(d.get("title", ""))),
             '<text x="%d" y="54" text-anchor="middle" font-size="10.5" fill="#777">%s</text>' % (width / 2, html.escape(d.get("subtitle", "")))]
    for e in d.get("edges", []):
        path = route(e, pos, cfg)
        pts = " ".join("%.1f,%.1f" % p for p in path)
        dashed = e.get("dashed") or prefix(e["from"]) in ("A-TA", "D-ST", "D-OB") or prefix(e["to"]) in ("A-TA", "D-ST", "D-OB")
        parts.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="1.3"%s%s/>' % (
            pts, EDGE, ' stroke-dasharray="5 4"' if dashed else "", "" if prefix(e["to"]) == "A-TA" else ' marker-end="url(#arr)"'))
        if e.get("label"):
            (x1, y1), (x2, y2) = path[0], path[1]
            if len(path) > 2 and abs(x2 - x1) + abs(y2 - y1) < 30:
                (x1, y1), (x2, y2) = path[1], path[2]
            lx, ly = (x1 + x2) / 2, (y1 + y2) / 2
            anchor = "middle" if y1 == y2 else "start"
            parts.append('<text x="%.1f" y="%.1f" text-anchor="%s" font-size="9.5" fill="#444" stroke="#fff" stroke-width="3" paint-order="stroke">%s</text>' % (
                lx + (0 if y1 == y2 else 5), ly + (13 if y1 == y2 else 0), anchor, html.escape(e["label"])))
    for n in d["nodes"]:
        parts.append(shape(n, pos[n["id"]][0], pos[n["id"]][1], roles))
    parts.append(leg)
    parts.append("</svg>")
    svg = "".join(parts)
    os.makedirs(a.out, exist_ok=True)
    svg_path = os.path.join(a.out, "bpmn.svg")
    html_path = os.path.join(a.out, "bpmn.html")
    png_path = os.path.join(a.out, "bpmn.png")
    with io.open(svg_path, "w", encoding="utf-8") as f:
        f.write(svg)
    with io.open(html_path, "w", encoding="utf-8") as f:
        f.write('<!DOCTYPE html><html><head><meta charset="utf-8"><title>%s</title><style>html,body{margin:0;padding:0;background:#fff}</style></head><body>%s</body></html>' % (
            html.escape(d.get("title", "BPMN")), svg))
    print("SVG/HTML written: %dx%d" % (width, height))
    if not a.no_png:
        url = "file:///" + os.path.abspath(html_path).replace("\\", "/")
        cmd = [a.edge, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
               "--window-size=%d,%d" % (width, height), "--screenshot=" + os.path.abspath(png_path), url]
        subprocess.run(cmd, check=True, timeout=120, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print("PNG written: " + png_path)


if __name__ == "__main__":
    main()
