// Read-only analysis of a Power Automate flow definition for redesign work.
// Usage: node analyze-flow.js <definition.json> [section]
//   sections: vars | sets | dupes | waits | all (default)
// Never changes the flow; only reads the JSON export.
const fs = require("fs");
const [, , inPath, section = "all"] = process.argv;
if (!inPath) { console.error("Usage: node analyze-flow.js <definition.json> [vars|sets|dupes|waits|all]"); process.exit(1); }
const raw = JSON.parse(fs.readFileSync(inPath, "utf8"));
const def = raw.properties?.definition || raw.definition || raw;

// Flatten every action with its container path.
const all = [];
(function walk(acts, path) {
  for (const [k, a] of Object.entries(acts || {})) {
    all.push({ k, a, path });
    walk(a.actions, [...path, k]);
    walk(a.else?.actions, [...path, k + " [else]"]);
    Object.entries(a.cases || {}).forEach(([c, v]) => walk(v.actions, [...path, k + " [" + c + "]"]));
    walk(a.default?.actions, [...path, k + " [default]"]);
  }
})(def.actions, []);
const own = (a) => JSON.stringify({ ...a, actions: 0, else: 0, cases: 0, default: 0 });
const SET_TYPES = ["SetVariable", "AppendToStringVariable", "AppendToArrayVariable", "IncrementVariable"];
const inits = all.filter((x) => x.a.type === "InitializeVariable").map((x) => ({ ...x.a.inputs.variables[0], action: x.k }));
const show = (s) => section === "all" || section === s;

if (show("vars")) {
  console.log(`\n=== VARIABLES (${inits.length}): reads outside its own Initialize, sets`);
  for (const v of inits) {
    const key = `variables('${v.name}')`;
    let reads = 0; const readers = [];
    for (const { k, a } of all) {
      if (k === v.action) continue;
      const s = own(a); let i = s.indexOf(key), n = 0;
      while (i >= 0) { n++; i = s.indexOf(key, i + 1); }
      if (n) { reads += n; readers.push(k); }
    }
    const sets = all.filter(({ a }) => SET_TYPES.includes(a.type) && a.inputs?.name === v.name).length;
    const flag = reads === 0 ? "  <-- NEVER READ" : "";
    console.log(`${v.name.padEnd(38)} ${String(v.type).padEnd(8)} reads:${String(reads).padStart(3)} sets:${String(sets).padStart(2)}${flag}`);
  }
}

if (show("sets")) {
  console.log("\n=== SET VARIABLE LOCATIONS (candidates for if() when set once inside a Condition/Switch)");
  const byVar = {};
  for (const { k, a, path } of all) if (SET_TYPES.includes(a.type)) (byVar[a.inputs.name] = byVar[a.inputs.name] || []).push({ k, type: a.type, value: a.inputs.value, path });
  for (const [n, list] of Object.entries(byVar)) {
    const init = inits.find((v) => v.name === n);
    console.log(`\n## ${n} | init: ${JSON.stringify(init?.value ?? "").slice(0, 90)}`);
    for (const s of list) console.log(`   ${s.type.padEnd(22)} ${JSON.stringify(s.value).slice(0, 90)}\n        in: ${s.path.join(" > ") || "root"}`);
  }
}

if (show("dupes")) {
  console.log("\n=== IDENTICAL BLOCKS (Scopes/containers whose inner actions match after removing name suffixes) -> child flow candidates");
  const norm = (a) => JSON.stringify(a.actions || {}).replace(/_\d+(?=["'_)])/g, "").replace(/ \d+(?=["'])/g, "");
  const groups = {};
  for (const { k, a } of all) if (a.actions && Object.keys(a.actions).length >= 2) (groups[norm(a)] = groups[norm(a)] || []).push(k);
  for (const g of Object.values(groups)) if (g.length > 1) console.log(`  ${g.length} x  ${g.join(" ; ")}`);
}

if (show("waits")) {
  console.log("\n=== LONG WAITS (cannot live inside a child flow that must respond within 120 s)");
  for (const { k, a, path } of all) {
    if (a.type === "OpenApiConnectionWebhook" || a.type === "Until" || a.type === "Wait")
      console.log(`  ${a.type.padEnd(25)} ${k} | limit: ${JSON.stringify(a.limit || null)}\n        in: ${path.join(" > ") || "root"}`);
  }
}
