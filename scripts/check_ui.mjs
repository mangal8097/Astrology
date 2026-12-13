// Executes the UI's script against a minimal DOM stub and a real API response, to catch runtime errors.
// Usage: node scripts/check_ui.mjs <path-to-index.html> <path-to-chart-response.json>
import fs from "node:fs";
import vm from "node:vm";

const [html, jsonPath] = process.argv.slice(2);
const page = fs.readFileSync(html, "utf8");
const script = page.match(/<script>([\s\S]*?)<\/script>/)[1];
const response = JSON.parse(fs.readFileSync(jsonPath, "utf8"));

class Node_ {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this.textContent = ""; this.className = ""; }
  append(...kids) { this.children.push(...kids); }
  replaceChildren(...kids) { this.children = kids; }
  setAttribute(k, v) { this.attrs[k] = v; }
  addEventListener(ev, fn) { this.handler = fn; }
  get innerHTML() { throw new Error("innerHTML must not be read"); }
  set innerHTML(_) { throw new Error("innerHTML must not be used (XSS risk)"); }
}
const byId = {};
const values = { key: "k", dt: "1990-06-15T12:00", lat: "28.6139", lon: "77.2090", tz: "Asia/Kolkata", node: "mean" };
const document = {
  getElementById: (id) => (byId[id] ||= Object.assign(new Node_("el"), { value: values[id] ?? "" })),
  createElement: (t) => new Node_(t),
  createElementNS: (_, t) => new Node_(t),
};
const fetch = async () => ({ ok: true, status: 200, json: async () => response });
vm.runInContext(script, vm.createContext({ document, fetch, JSON, Object, String, Number, console }));
await byId["f"].handler({ preventDefault() {} });
await new Promise((r) => setTimeout(r, 50));

const count = (n) => 1 + n.children.reduce((a, c) => a + count(c), 0);
const err = byId["err"].textContent;
const nodes = count(byId["out"]);
if (err) { console.error("UI error:", err); process.exit(1); }
if (nodes < 50) { console.error("UI rendered too little:", nodes); process.exit(1); }
console.log("UI OK, rendered nodes:", nodes);
