// Runs the questionnaire page's script against a DOM stub: renders items, answers them all, checks the
// download button unlocks only when complete, and that the exported JSON is well formed.
// Usage: node scripts/check_questionnaire_ui.mjs <page.html>   (prints one JSON line on success)
import fs from "node:fs";
import vm from "node:vm";

const page = fs.readFileSync(process.argv[2], "utf8");
const qdata = page.match(/<script id="qdata" type="application\/json">([\s\S]*?)<\/script>/)[1];
const script = page.match(/<script>([\s\S]*?)<\/script>/)[1];
const Q = JSON.parse(qdata);

class N {
  constructor(tag) { this.tag = tag; this.children = []; this.listeners = {}; this.textContent = ""; this.className = ""; this.disabled = false; }
  append(...k) { this.children.push(...k); }
  addEventListener(ev, fn) { (this.listeners[ev] ||= []).push(fn); }
  remove() {}
  click() { (this.listeners.click || []).forEach((f) => f()); }
  get innerHTML() { throw new Error("innerHTML not allowed"); }
  set innerHTML(_) { throw new Error("innerHTML not allowed"); }
}
const byId = {};
const radios = [];
const document = {
  getElementById: (id) => (byId[id] ||= Object.assign(new N("el"), id === "qdata" ? { textContent: qdata } : {})),
  createElement: (t) => { const n = new N(t); if (t === "input") radios.push(n); return n; },
  body: new N("body"),
};
let exported = null;
class Blob_ { constructor(parts) { this.text = parts.join(""); } }
const store = {};
const ctx = vm.createContext({
  document, JSON, Date, console,
  localStorage: { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } },
  Blob: Blob_, URL: { createObjectURL: (b) => { exported = JSON.parse(b.text); return "blob:x"; } },
});
vm.runInContext(script, ctx);

const before = byId["dl"].disabled;
if (radios.length !== Q.items.length * 3) throw new Error("expected 3 options per item, got " + radios.length);
for (let i = 0; i < radios.length; i++) {
  if (radios[i].value === "unsure") radios[i].listeners.change[0]();
  if (i === radios.length - 4) { if (!byId["dl"].disabled) throw new Error("button enabled before completion"); }
}
const after = byId["dl"].disabled;
byId["dl"].click();
if (!exported) throw new Error("download did not export");
console.log(JSON.stringify({
  button_disabled_before_complete: before === true,
  button_enabled_when_complete: after === false,
  exported_questionnaire_id: exported.questionnaire_id,
  exported_n: Object.keys(exported.answers).length,
  stored_progress_saved: Object.keys(JSON.parse(store["qa-" + Q.questionnaire_id])).length === Q.items.length,
}));
