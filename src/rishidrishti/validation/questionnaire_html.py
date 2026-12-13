"""Self-contained, offline HTML form for a Questionnaire. No network, no server, no tracking.

The page embeds only the public questionnaire (statements and date windows). It never contains the
sealed key, chart data or birth details. Answers autosave to this browser's localStorage and are
exported as responses.json by a download button that unlocks only when every item is answered.
All text is inserted with DOM text nodes (never innerHTML).
"""
from __future__ import annotations

import json

from .questionnaire import Questionnaire

_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Life incident questionnaire</title>
<style>
  :root { --bg:#fbfaf7; --fg:#1d1b16; --muted:#6b675c; --line:#d9d4c7; --accent:#7a3b12; --card:#fff; }
  @media (prefers-color-scheme: dark) { :root { --bg:#16140f; --fg:#ece8dc; --muted:#a39e8e; --line:#3a362b; --accent:#e0a36c; --card:#1e1b14; } }
  body { margin:0; background:var(--bg); color:var(--fg); font:16px/1.5 system-ui, sans-serif; }
  main { max-width:760px; margin:0 auto; padding:16px; }
  h1 { font-size:1.35rem; margin:.2rem 0; }
  .note { border:1px solid var(--line); background:var(--card); padding:.7rem .9rem; border-radius:8px; font-size:.92rem; }
  .note li { margin:.25rem 0; }
  fieldset.item { border:1px solid var(--line); background:var(--card); border-radius:8px; margin:.8rem 0; padding:.7rem .9rem; }
  legend { font-size:.8rem; color:var(--muted); padding:0 .3rem; }
  .stmt { margin:.1rem 0 .3rem; } .win { margin:0 0 .5rem; font-weight:600; color:var(--accent); }
  .opts { display:flex; flex-wrap:wrap; gap:.4rem 1.1rem; } .opts label { display:flex; gap:.3rem; align-items:center; }
  .bar { position:sticky; top:0; background:var(--bg); padding:.5rem 0; display:flex; gap:1rem; align-items:center; border-bottom:1px solid var(--line); }
  button { font:inherit; padding:.5rem .9rem; border:0; border-radius:6px; background:var(--accent); color:var(--bg); cursor:pointer; }
  button:disabled { opacity:.45; cursor:not-allowed; }
  details { margin:.6rem 0; font-size:.85rem; color:var(--muted); } code { word-break:break-all; }
</style>
</head>
<body>
<main>
  <h1>Life incident questionnaire</h1>
  <div class="note"><b>Before you start</b><ul id="ins"></ul></div>
  <details><summary>Pre-registered analysis plan and commitment</summary><p id="prereg"></p><p>Commitment: <code id="commit"></code></p></details>
  <div class="bar"><span id="prog" aria-live="polite"></span><button id="dl" disabled>Download my answers</button></div>
  <div id="items"></div>
</main>
<script id="qdata" type="application/json">__DATA__</script>
<script>
const Q = JSON.parse(document.getElementById("qdata").textContent);
const $ = (id) => document.getElementById(id);
const el = (tag, text, cls) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; };
const STORE = "qa-" + Q.questionnaire_id;
let answers = {};
try { answers = JSON.parse(localStorage.getItem(STORE) || "{}"); } catch (e) { answers = {}; }
const OPTS = [["correct", "Correct"], ["not_correct", "Not correct"], ["unsure", "Unsure / cannot verify"]];
const save = () => { try { localStorage.setItem(STORE, JSON.stringify(answers)); } catch (e) { /* storage unavailable */ } };
const progress = () => {
  const n = Q.items.filter((it) => answers[it.id]).length;
  $("prog").textContent = n + " of " + Q.items.length + " answered";
  $("dl").disabled = n < Q.items.length;
};
Q.instructions.forEach((t) => $("ins").append(el("li", t)));
$("prereg").textContent = Q.preregistration;
$("commit").textContent = Q.commitment;
Q.items.forEach((it, idx) => {
  const fs = el("fieldset", undefined, "item");
  fs.append(el("legend", "Question " + (idx + 1) + " of " + Q.items.length));
  fs.append(el("p", it.statement, "stmt"));
  fs.append(el("p", "Period: " + it.window_start + " to " + it.window_end, "win"));
  const row = el("div", undefined, "opts");
  OPTS.forEach(([val, label]) => {
    const lab = el("label");
    const inp = el("input");
    inp.type = "radio"; inp.name = it.id; inp.value = val; inp.checked = answers[it.id] === val;
    inp.addEventListener("change", () => { answers[it.id] = val; save(); progress(); });
    lab.append(inp, el("span", label));
    row.append(lab);
  });
  fs.append(row);
  $("items").append(fs);
});
$("dl").addEventListener("click", () => {
  const out = { questionnaire_id: Q.questionnaire_id, answers: answers, completed_at: new Date().toISOString() };
  const blob = new Blob([JSON.stringify(out, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = "responses.json";
  document.body.append(a); a.click(); a.remove();
});
progress();
</script>
</body>
</html>
"""


def render_html(q: Questionnaire) -> str:
    data = json.dumps(q.model_dump(mode="json"), ensure_ascii=False)
    # Make the JSON safe inside a <script> element (no early </script>, no line-separator breakage).
    data = data.replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    return _TEMPLATE.replace("__DATA__", data)
