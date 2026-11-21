"""Extract the facts of a Power Automate cloud flow into flow-facts.json + flow-outline.txt.

Input (one of):
  - legacy export package .zip (manifest.json, connectionsMap.json, Microsoft.Flow/flows/<guid>/definition.json)
  - an unpacked package folder with the same files
  - a flow definition.json (Flow Management API format {"properties": {"definition": ...}}
    or a bare workflow definition {"triggers": ..., "actions": ...})
Optional: --manifest / --connections-map when the package parts are separate files.

Usage:
  python extract_flow.py <input> --out <folder>
Only the Python standard library is used. Nothing is sent anywhere.
"""
import argparse
import io
import json
import os
import re
import sys
import zipfile

CONNECTORS = {
    "sharepointonline": "SharePoint Online",
    "office365": "Office 365 Outlook",
    "office365users": "Office 365 Users",
    "teams": "Microsoft Teams",
    "approvals": "Approvals",
    "docusign": "DocuSign",
    "onedriveforbusiness": "OneDrive for Business",
    "excelonlinebusiness": "Excel Online (Business)",
    "commondataserviceforapps": "Microsoft Dataverse",
    "logicflows": "Power Automate",
    "flowpush": "Notifications",
    "http": "HTTP",
}

GUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
URL = re.compile(r"https?://[^\s'\"<>@{}]+")
EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")


def display(key):
    """Action keys are the designer names with spaces replaced by underscores."""
    return re.sub(" {2,}", " ", key.replace("_", " "))


def connector_label(api_name, api_id=""):
    name = (api_name or api_id.rsplit("/", 1)[-1]).replace("shared_", "")
    if name in CONNECTORS:
        return CONNECTORS[name]
    return name + " (custom)" if "-5f" in name or name.count("-") > 2 else name


def load_input(path, manifest_path=None, cmap_path=None):
    files = {}
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            for n in z.namelist():
                low = n.replace("\\", "/").lower()
                if low.endswith("definition.json") or low.endswith("manifest.json") or low.endswith("connectionsmap.json"):
                    files[low] = z.read(n).decode("utf-8-sig")
    elif os.path.isdir(path):
        for root, _, names in os.walk(path):
            for n in names:
                low = os.path.join(root, n).replace("\\", "/").lower()
                if low.endswith(("definition.json", "manifest.json", "connectionsmap.json")):
                    with io.open(os.path.join(root, n), encoding="utf-8-sig") as f:
                        files[low] = f.read()
    else:
        with io.open(path, encoding="utf-8-sig") as f:
            files["definition.json"] = f.read()
    for extra, key in ((manifest_path, "manifest.json"), (cmap_path, "connectionsmap.json")):
        if extra:
            with io.open(extra, encoding="utf-8-sig") as f:
                files["extra/" + key] = f.read()

    def pick(suffix, prefer=None):
        cands = [k for k in files if k.endswith(suffix)]
        if prefer:
            cands.sort(key=lambda k: (prefer not in k, len(k)))
        else:
            cands.sort(key=len)
        return json.loads(files[cands[0]]) if cands else None

    definition = pick("definition.json", "microsoft.flow/flows/")
    # top-level manifest (shortest path) holds the connection accounts
    manifests = sorted([k for k in files if k.endswith("manifest.json")], key=len)
    manifest = json.loads(files[manifests[0]]) if manifests else None
    cmap = pick("connectionsmap.json")
    if definition is None:
        sys.exit("No definition.json found in " + path)
    return definition, manifest, cmap


def ordered(actions):
    """Order the actions of one container by runAfter (Kahn), ties by JSON order."""
    keys = list(actions.keys())
    pos = {k: i for i, k in enumerate(keys)}
    deps = {k: [d for d in (actions[k].get("runAfter") or {}) if d in actions] for k in keys}
    done, out = set(), []
    while len(out) < len(keys):
        ready = [k for k in keys if k not in done and all(d in done for d in deps[k])]
        if not ready:  # cycle or dangling reference: keep JSON order
            ready = [k for k in keys if k not in done]
        k = min(ready, key=lambda x: pos[x])
        done.add(k)
        out.append(k)
    return out


def summarise(key, a, parent, branch, depth, flat, conn_refs):
    inputs = a.get("inputs") if isinstance(a.get("inputs"), dict) else {}
    host = inputs.get("host") or {}
    conn_key = host.get("connectionName") or (host.get("connection") or {}).get("referenceName")
    api = ""
    if conn_key and conn_key in conn_refs:
        api = conn_refs[conn_key].get("apiName") or conn_refs[conn_key].get("id", "")
    elif host.get("apiId"):
        api = host["apiId"].rsplit("/", 1)[-1]
    item = {
        "key": key,
        "name": display(key),
        "type": a.get("type"),
        "kind": a.get("kind"),
        "parent": display(parent) if parent else None,
        "branch": branch,
        "depth": depth,
        "runAfter": {display(k): v for k, v in (a.get("runAfter") or {}).items()},
        "connector": connector_label(api) if api else None,
        "connectionReference": conn_key,
        "operationId": host.get("operationId"),
        "inputs": a.get("inputs"),
    }
    for extra in ("expression", "limit", "runtimeConfiguration", "description", "foreach", "operationOptions", "metadata"):
        if extra in a:
            item[extra] = a[extra]
    if a.get("type") == "Switch":
        item["cases"] = {c: (v.get("case")) for c, v in (a.get("cases") or {}).items()}
    flat.append(item)
    # children
    if "actions" in a and isinstance(a["actions"], dict):
        label = "true" if a.get("type") == "If" else "actions"
        for k in ordered(a["actions"]):
            summarise(k, a["actions"][k], key, label, depth + 1, flat, conn_refs)
    if a.get("type") == "If":
        for k in ordered(((a.get("else") or {}).get("actions")) or {}):
            summarise(k, a["else"]["actions"][k], key, "false", depth + 1, flat, conn_refs)
    if a.get("type") == "Switch":
        for cname, case in (a.get("cases") or {}).items():
            for k in ordered(case.get("actions") or {}):
                summarise(k, case["actions"][k], key, "case: " + display(cname), depth + 1, flat, conn_refs)
        for k in ordered(((a.get("default") or {}).get("actions")) or {}):
            summarise(k, a["default"]["actions"][k], key, "default", depth + 1, flat, conn_refs)


def trigger_facts(triggers, conn_refs):
    out = []
    for key, t in triggers.items():
        host = (t.get("inputs") or {}).get("host") or {}
        conn_key = host.get("connectionName")
        api = (conn_refs.get(conn_key) or {}).get("apiName") if conn_key else None
        if not api and host.get("apiId"):
            api = host["apiId"].rsplit("/", 1)[-1]
        ttype, kind = t.get("type"), t.get("kind")
        if ttype == "Recurrence":
            flow_type = "Scheduled"
            rec = t.get("recurrence") or {}
            freq = {"Month": "Monthly", "Week": "Weekly", "Day": "Daily", "Hour": "Hourly", "Minute": "Minute"}.get(rec.get("frequency"), rec.get("frequency"))
            interval = str(rec.get("interval", "1"))
            label_prefix = "Recurrence (%s)" % (freq if interval == "1" else "every %s %s" % (interval, rec.get("frequency")))
            label_italic = ""
        elif ttype == "Request" and (kind in ("Button", "PowerApp", "PowerAppV2", "VirtualAgent") or key.lower() == "manual"):
            flow_type = "Instant"
            label_prefix = "Manual - Flow button" if kind == "Button" else "Manual - %s" % kind
            label_italic = ""
        else:
            flow_type = "Automated"
            label_prefix = (connector_label(api) + " - ") if api else ""
            label_italic = display(key)
        out.append({
            "key": key,
            "name": display(key),
            "type": ttype,
            "kind": kind,
            "flowType": flow_type,
            "headerTriggerPrefix": label_prefix,
            "headerTriggerItalic": label_italic,
            "connector": connector_label(api) if api else None,
            "operationId": host.get("operationId"),
            "parameters": (t.get("inputs") or {}).get("parameters"),
            "schema": (t.get("inputs") or {}).get("schema"),
            "recurrence": t.get("recurrence"),
            "splitOn": t.get("splitOn"),
            "conditions": t.get("conditions"),
            "runtimeConfiguration": t.get("runtimeConfiguration"),
            "operationOptions": t.get("operationOptions"),
            "description": t.get("description"),
        })
    return out


def literals(obj, where, acc):
    if isinstance(obj, dict):
        for v in obj.values():
            literals(v, where, acc)
    elif isinstance(obj, list):
        for v in obj:
            literals(v, where, acc)
    elif isinstance(obj, str):
        for kind, rx in (("url", URL), ("guid", GUID), ("email", EMAIL)):
            for m in rx.findall(obj):
                acc.setdefault(kind, {}).setdefault(m, set()).add(where)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest")
    ap.add_argument("--connections-map")
    args = ap.parse_args()

    raw, manifest, cmap = load_input(args.input, args.manifest, args.connections_map)
    props = raw.get("properties") if isinstance(raw.get("properties"), dict) else {}
    definition = props.get("definition") or raw.get("definition") or raw
    conn_refs = props.get("connectionReferences") or raw.get("connectionReferences") or {}
    meta = definition.get("metadata") or {}

    accounts = {}
    if manifest and cmap:
        res = manifest.get("resources") or {}
        for ref, rid in cmap.items():
            r = res.get(rid) or {}
            accounts[ref] = (r.get("details") or {}).get("displayName")

    connections = []
    for ref, c in conn_refs.items():
        api = c.get("apiName") or (c.get("id") or "").rsplit("/", 1)[-1]
        connections.append({
            "reference": ref,
            "connector": connector_label(api),
            "apiName": api,
            "connectionName": c.get("connectionName"),
            "source": c.get("source"),
            "account": accounts.get(ref),
        })

    flat = []
    for k in ordered(definition.get("actions") or {}):
        summarise(k, definition["actions"][k], None, None, 0, flat, conn_refs)

    variables = []
    for a in flat:
        if a["type"] == "InitializeVariable":
            for v in (((a.get("inputs") if isinstance(a.get("inputs"), dict) else {}) or {}).get("variables") or []):
                variables.append({"name": v.get("name"), "type": v.get("type"), "value": v.get("value"), "action": a["name"]})

    failure_paths = [a["name"] for a in flat if any(set(s) & {"Failed", "TimedOut", "Skipped"} for s in a["runAfter"].values())]
    lit = {}
    for a in flat:
        literals(a.get("inputs"), a["name"], lit)
        literals(a.get("expression"), a["name"], lit)
    trig = trigger_facts(definition.get("triggers") or {}, conn_refs)
    for t in trig:
        literals(t.get("parameters"), t["name"], lit)
    lit = {k: [{"value": v, "usedIn": sorted(w)} for v, w in sorted(d.items())] for k, d in lit.items()}

    creator = meta.get("creator") or {}
    facts = {
        "displayName": props.get("displayName") or raw.get("displayName"),
        "flowId": raw.get("name"),
        "tenantId": creator.get("tenantId"),
        "isManaged": props.get("isManaged"),
        "failureAlertSubscribed": props.get("flowFailureAlertSubscribed", meta.get("failureAlertSubscription")),
        "lastModified": meta.get("clientLastModifiedTime"),
        "flowType": trig[0]["flowType"] if trig else None,
        "triggers": trig,
        "connections": connections,
        "variables": variables,
        "actions": flat,
        "actionCount": len(flat),
        "failurePaths": failure_paths,
        "scopes": [a["name"] for a in flat if a["type"] == "Scope"],
        "literals": lit,
    }
    os.makedirs(args.out, exist_ok=True)
    with io.open(os.path.join(args.out, "flow-facts.json"), "w", encoding="utf-8") as f:
        json.dump(facts, f, indent=1, ensure_ascii=False)

    lines = ["FLOW: %s" % facts["displayName"], "Type: %s | Actions: %d | Managed: %s | Failure alert: %s" % (
        facts["flowType"], len(flat), facts["isManaged"], facts["failureAlertSubscribed"])]
    for t in trig:
        lines.append("TRIGGER %s [%s/%s] %s %s splitOn=%s recurrence=%s conditions=%s concurrency=%s" % (
            t["name"], t["type"], t["operationId"] or t["kind"], t["connector"] or "",
            json.dumps(t["parameters"], ensure_ascii=False) if t["parameters"] else "", t["splitOn"],
            json.dumps(t["recurrence"]) if t["recurrence"] else None, bool(t["conditions"]),
            json.dumps((t["runtimeConfiguration"] or {}).get("concurrency")) if t["runtimeConfiguration"] else None))
    for c in connections:
        lines.append("CONNECTION %s -> %s (%s) %s account=%s" % (c["reference"], c["connector"], c["source"], c["connectionName"], c["account"] or "unknown"))
    for a in flat:
        ra = "; ".join("%s:%s" % (k, "/".join(v)) for k, v in a["runAfter"].items()) or "-"
        where = (" in %s [%s]" % (a["parent"], a["branch"])) if a["parent"] else ""
        lines.append("%s- %s <%s%s> runAfter=%s%s" % ("  " * a["depth"], a["name"], a["type"],
                                                      ("/" + a["operationId"]) if a["operationId"] else "", ra, where))
    lines.append("Failure paths: %s" % (", ".join(failure_paths) or "none"))
    with io.open(os.path.join(args.out, "flow-outline.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("flow-facts.json and flow-outline.txt written to " + args.out)


if __name__ == "__main__":
    main()
