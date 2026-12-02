import { PATH } from "../core/paths";
import type { View } from "../core/view";

// The report page: one file, nothing fetched. The view goes in as JSON in a data block, every "<" written < so no
// recorded text can close it; the inline script draws the page from it with text nodes only, never parsed markup.

const ESC: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (s: string) => s.replace(/[&<>"']/g, c => ESC[c]!);
const data = (v: View) => JSON.stringify(v).replace(/</g, "\\u003c").replace(/\u2028/g, "\\u2028").replace(/\u2029/g, "\\u2029");

const CSS = String.raw`
:root{color-scheme:light;
  --bg:#edf0f4;--panel:#ffffff;--sunk:#f5f7fa;--ink:#152033;--muted:#566174;--faint:#8a93a3;--rule:#d6dce5;--rule-2:#e7ebf0;
  --accent:#2a49c9;--accent-ink:#fff;--accent-soft:#e6ebfb;
  --ok:#0e7442;--ok-soft:#e3f3ea;--bad:#c42f2c;--bad-soft:#fbe8e7;--warn:#9e5200;--warn-soft:#fbf0dc;
  --odd:#6a43bf;--odd-soft:#efe9fb;--none:#5b6577;--none-soft:#eceff3;--off:#646d7d;
  --shadow:0 1px 2px rgba(21,32,51,.06),0 4px 16px rgba(21,32,51,.05);
  --sans:"Avenir Next","Avenir","Segoe UI Variable Text","Segoe UI",system-ui,-apple-system,sans-serif;
  --mono:ui-monospace,"SF Mono","Cascadia Mono",Menlo,Consolas,monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){color-scheme:dark;
  --bg:#0c1320;--panel:#131c2c;--sunk:#0f1725;--ink:#e3e8f1;--muted:#9aa5b8;--faint:#6f7a8e;--rule:#253149;--rule-2:#1c2639;
  --accent:#8fa3ff;--accent-ink:#0c1320;--accent-soft:#1e2950;
  --ok:#43c07e;--ok-soft:#12301f;--bad:#f2706b;--bad-soft:#3a1a1c;--warn:#e5a744;--warn-soft:#352812;
  --odd:#ab8ff2;--odd-soft:#2a2145;--none:#8e98ab;--none-soft:#1c2536;--off:#8a95a8;--shadow:none}}
:root[data-theme=dark]{color-scheme:dark;
  --bg:#0c1320;--panel:#131c2c;--sunk:#0f1725;--ink:#e3e8f1;--muted:#9aa5b8;--faint:#6f7a8e;--rule:#253149;--rule-2:#1c2639;
  --accent:#8fa3ff;--accent-ink:#0c1320;--accent-soft:#1e2950;
  --ok:#43c07e;--ok-soft:#12301f;--bad:#f2706b;--bad-soft:#3a1a1c;--warn:#e5a744;--warn-soft:#352812;
  --odd:#ab8ff2;--odd-soft:#2a2145;--none:#8e98ab;--none-soft:#1c2536;--off:#8a95a8;--shadow:none}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 var(--sans);font-feature-settings:"kern"}
button,input{font:inherit;color:inherit}
a{color:var(--accent)}
code,.mono{font-family:var(--mono);font-size:.84em;letter-spacing:0}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:4px}
.skip{position:absolute;left:-999px;top:8px;background:var(--panel);padding:8px 12px;z-index:9}
.skip:focus{left:12px}
.wrap{max-width:1240px;margin:0 auto;padding:0 24px}
/* Hero */
.hero{background:var(--panel);border-bottom:1px solid var(--rule)}
.hero .wrap{display:grid;grid-template-columns:minmax(0,1fr) 380px;gap:40px;padding-top:28px;padding-bottom:32px}
.brand{display:flex;align-items:center;gap:10px;color:var(--muted);font-size:13px;margin-bottom:22px;flex-wrap:wrap}
.brand b{color:var(--ink);font-weight:700;letter-spacing:-.01em}
.brand .sep{width:1px;height:14px;background:var(--rule)}
.brand .theme{margin-left:auto}
.verdict{display:inline-flex;white-space:nowrap;align-items:center;gap:8px;font-weight:600;font-size:14px;padding:4px 12px 4px 8px;border-radius:999px;background:var(--none-soft);color:var(--none)}
.verdict.done{background:var(--ok-soft);color:var(--ok)}
.ask{font-size:clamp(26px,3.4vw,40px);line-height:1.12;font-weight:600;letter-spacing:-.022em;margin:14px 0 6px;max-width:30ch;white-space:pre-line;overflow-wrap:anywhere}
.askmore{color:var(--muted);white-space:pre-line;max-width:70ch;margin:0 0 8px}
.meta{color:var(--muted);font-size:13px;display:flex;gap:6px 18px;flex-wrap:wrap;margin:10px 0 22px}
.meta span{display:inline-flex;gap:6px;align-items:baseline}
.strip-head{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:8px}
.strip-head strong{font-size:22px;font-weight:600;letter-spacing:-.01em}
.strip-head span{color:var(--muted);font-size:13px}
.strip{display:flex;gap:3px;height:34px;list-style:none;margin:0;padding:0}
.strip li{flex:1 1 0;min-width:0;display:flex}
.seg{flex:1;min-width:0;border:0;border-radius:4px;padding:0 6px;display:flex;align-items:center;gap:4px;cursor:pointer;font-size:12px;font-weight:600;color:#fff;font-family:var(--mono);overflow:hidden;white-space:nowrap}
.seg.t-ok{background:var(--ok)}.seg.t-bad{background:var(--bad)}.seg.t-warn{background:var(--warn)}
.seg.t-none{background:var(--none-soft);color:var(--none);box-shadow:inset 0 0 0 1.5px var(--rule)}
.seg.t-odd{background:var(--odd)}
.seg.t-ok,.seg.t-bad,.seg.t-warn,.seg.t-odd{color:#fff}
:root[data-theme=dark] .seg.t-ok,:root[data-theme=dark] .seg.t-warn,:root[data-theme=dark] .seg.t-bad,:root[data-theme=dark] .seg.t-odd{color:#0c1320}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]) .seg.t-ok,:root:not([data-theme=light]) .seg.t-warn,:root:not([data-theme=light]) .seg.t-bad,:root:not([data-theme=light]) .seg.t-odd{color:#0c1320}}
.seg:hover{filter:brightness(1.08)}
.legend{display:flex;gap:16px;flex-wrap:wrap;margin-top:10px;color:var(--muted);font-size:12.5px}
.legend span{display:inline-flex;align-items:center;gap:6px}
/* Needs you */
.needs{align-self:start;border-radius:12px;border:1px solid var(--rule);background:var(--sunk);padding:18px 18px 8px}
.needs.has{border-color:color-mix(in srgb,var(--warn) 45%,var(--rule));background:var(--warn-soft)}
.needs h2{font-size:17px;margin:0 0 2px;display:flex;align-items:center;gap:8px;letter-spacing:-.01em}
.needs .sub{color:var(--muted);font-size:13px;margin:0 0 10px}
.needs ol{list-style:none;margin:0;padding:0}
.needs li{padding:10px 0;border-top:1px solid color-mix(in srgb,var(--warn) 22%,transparent);overflow-wrap:anywhere}
.needs li:first-child{border-top:0}
.cmd{display:flex;align-items:center;gap:6px;margin-top:6px;background:var(--panel);border:1px solid var(--rule);border-radius:6px;padding:4px 4px 4px 10px}
.cmd code{flex:1;overflow-wrap:anywhere}
.btn{border:1px solid var(--rule);background:var(--panel);border-radius:6px;padding:4px 10px;font-size:13px;cursor:pointer}
.btn:hover{border-color:var(--accent);color:var(--accent)}
.btn.ghost{border-color:transparent;background:transparent;color:var(--muted)}
.btn.ghost:hover{color:var(--accent)}
/* Numbers */
.numbers{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1px;background:var(--rule);border:1px solid var(--rule);border-radius:12px;overflow:hidden;margin:24px 0 0}
.tile{background:var(--panel);padding:16px 18px 14px;min-width:0;position:relative}
.tile h3{margin:0;font-size:13px;font-weight:600;color:var(--muted)}
.tile .val{font-size:30px;font-weight:600;letter-spacing:-.02em;line-height:1.15;margin:4px 0 2px}
.tile .val small{font-size:15px;color:var(--muted);font-weight:500;letter-spacing:0;margin-left:4px}
.tile p{margin:0;color:var(--muted);font-size:12.5px;line-height:1.4}
.spark{display:block;width:100%;height:44px;margin-top:8px;overflow:visible}
.dots{display:flex;flex-wrap:wrap;gap:3px;margin-top:10px}
.dots i{width:9px;height:9px;border-radius:2px;background:var(--ok)}
.dots i.findings{background:var(--bad)}.dots i.unchecked{background:var(--odd)}
.tip{position:absolute;pointer-events:none;background:var(--ink);color:var(--panel);font-size:12px;padding:4px 8px;border-radius:6px;white-space:nowrap;transform:translate(-50%,-100%);display:none;z-index:3}
/* Bar */
.bar{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);border-bottom:1px solid var(--rule);margin-top:24px}
.bar .wrap{display:flex;gap:16px;align-items:center;padding-top:10px;padding-bottom:10px}
.toc{display:flex;gap:2px;overflow-x:auto;flex:1;scrollbar-width:none}
.toc::-webkit-scrollbar{display:none}
.toc a{white-space:nowrap;text-decoration:none;color:var(--muted);font-size:13.5px;padding:6px 10px;border-radius:6px}
.toc a:hover{color:var(--ink);background:var(--panel)}
.toc a b{font-weight:600;color:var(--ink);margin-left:4px;font-variant-numeric:tabular-nums}
.toc a.hot b{color:var(--bad)}
.tools{display:flex;gap:8px;align-items:center}
.search{width:220px;border:1px solid var(--rule);background:var(--panel);border-radius:8px;padding:6px 10px;font-size:13.5px}
.filter{display:flex;border:1px solid var(--rule);border-radius:8px;overflow:hidden;background:var(--panel)}
.filter button{border:0;background:transparent;padding:6px 10px;font-size:13px;cursor:pointer;color:var(--muted);white-space:nowrap}
.filter button[aria-pressed=true]{background:var(--accent);color:var(--accent-ink)}
/* Sections */
main{padding-bottom:64px}
section{margin-top:40px;scroll-margin-top:72px}
.sh{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;margin-bottom:12px}
.sh h2{font-size:21px;margin:0;letter-spacing:-.015em;font-weight:600}
.sh .count{color:var(--muted);font-size:14px}
.sh .actions{margin-left:auto;display:flex;gap:6px}
.lede{color:var(--muted);margin:-6px 0 14px;max-width:80ch;font-size:14px}
.panel{background:var(--panel);border:1px solid var(--rule);border-radius:12px;box-shadow:var(--shadow)}
.empty{color:var(--muted);padding:16px 18px;font-size:14px}
.nomatch{color:var(--muted);padding:14px 18px;font-size:14px;display:none}
.panel.allhidden .nomatch{display:block}
/* Rows */
.rows>*{border-top:1px solid var(--rule-2)}
.rows>*:first-child{border-top:0}
details>summary{list-style:none;cursor:pointer}
details>summary::-webkit-details-marker{display:none}
.row{display:grid;grid-template-columns:auto auto minmax(0,1fr) auto;gap:12px;align-items:start;padding:13px 18px}
.row .id{font-family:var(--mono);font-size:12.5px;color:var(--muted);padding-top:2px}
.row .txt{overflow-wrap:anywhere}
.row .side{color:var(--muted);font-size:12.5px;text-align:right;white-space:nowrap;padding-top:2px}
.caret{width:16px;height:16px;margin-top:3px;color:var(--faint);transition:transform .15s}
details[open]>summary .caret{transform:rotate(90deg)}
summary:hover .txt{color:var(--accent)}
.body{padding:2px 18px 18px 46px}
/* Chips */
.chip{display:inline-flex;align-items:center;gap:5px;font-size:12px;font-weight:600;line-height:1;padding:4px 8px 4px 6px;border-radius:999px;white-space:nowrap;vertical-align:1px}
.chip svg{width:13px;height:13px;flex:none}
.t-ok{color:var(--ok)}.chip.t-ok{background:var(--ok-soft)}
.t-bad{color:var(--bad)}.chip.t-bad{background:var(--bad-soft)}
.t-warn{color:var(--warn)}.chip.t-warn{background:var(--warn-soft)}
.t-odd{color:var(--odd)}.chip.t-odd{background:var(--odd-soft)}
.t-none{color:var(--none)}.chip.t-none{background:var(--none-soft)}
.t-off{color:var(--off)}.chip.t-off{background:var(--none-soft)}
.tag{display:inline-flex;align-items:center;gap:4px;font-size:11.5px;padding:2px 7px;border-radius:5px;background:var(--sunk);border:1px solid var(--rule-2);color:var(--muted);overflow-wrap:anywhere;max-width:100%}
.tag.warn{color:var(--warn);border-color:color-mix(in srgb,var(--warn) 35%,transparent);background:var(--warn-soft)}
.tag.bad{color:var(--bad);border-color:color-mix(in srgb,var(--bad) 35%,transparent);background:var(--bad-soft)}
.tag.acc{color:var(--accent);border-color:color-mix(in srgb,var(--accent) 35%,transparent);background:var(--accent-soft)}
/* Judgements and evidence */
.jd{border:1px solid var(--rule);border-radius:10px;margin-top:12px;background:var(--panel)}
.jd.decides{border-color:color-mix(in srgb,var(--accent) 50%,var(--rule));box-shadow:inset 3px 0 0 var(--accent)}
.jd.hist{opacity:.72}
.jh{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;padding:10px 14px}
.jh .name{font-weight:600}
.jh .when{color:var(--muted);font-size:12.5px;margin-left:auto}
.jb{padding:0 14px 12px;font-size:14px}
.jb h4{font-size:12.5px;font-weight:600;color:var(--muted);margin:10px 0 4px}
.jb ul{margin:0;padding-left:18px}
.jb li{margin:2px 0;overflow-wrap:anywhere}
.says{display:flex;gap:6px;flex-wrap:wrap}
.ev{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 12px;padding:8px 0;border-top:1px dashed var(--rule-2)}
.ev:first-of-type{border-top:0}
.ev .addr{font-family:var(--mono);font-size:13px;overflow-wrap:anywhere;font-weight:600}
.ev .facts{grid-column:1/-1;display:flex;gap:6px;flex-wrap:wrap;align-items:center}
.ranges{grid-column:1/-1;margin:4px 0 0;font-size:12.5px}
.ranges summary{color:var(--muted)}
.ranges table{border-collapse:collapse;margin-top:4px;width:100%}
.ranges td{padding:2px 10px 2px 0;vertical-align:top;font-family:var(--mono);font-size:12px;overflow-wrap:anywhere}
.ranges td:last-child{text-align:right;color:var(--muted);white-space:nowrap}
.who{display:inline-flex;align-items:center;gap:6px;font-size:12px;color:var(--muted)}
/* Graph */
.graph{display:grid;grid-template-columns:minmax(0,1fr) 400px;gap:20px;align-items:start}
.glist{overflow:hidden}
.gaxis{display:grid;align-items:end;height:30px;border-bottom:1px solid var(--rule-2);font-size:11.5px;color:var(--muted);position:relative}
.gaxis .ticks{position:relative;height:100%}
.gaxis .ticks span{position:absolute;bottom:6px;transform:translateX(-50%);white-space:nowrap}
.gaxis .ticks span:first-child{transform:none}.gaxis .ticks span:last-child{transform:translateX(-100%)}
.grow{display:grid;align-items:center;min-height:44px;width:100%;border:0;border-top:1px solid var(--rule-2);background:transparent;text-align:left;cursor:pointer;padding:0;position:relative}
.grow:first-of-type{border-top:0}
.grow:hover{background:var(--sunk)}
.grow[aria-current=true]{background:var(--accent-soft)}
.grow .gut{height:100%;align-self:stretch}
.grow .gt{display:flex;align-items:center;gap:8px;min-width:0;padding:8px 12px 8px 0}
.grow .gt .tag,.grow .gt .chip{flex:none;white-space:nowrap}
.grow .gt .tt{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
.grow.notused .tt{color:var(--muted);text-decoration:line-through;text-decoration-color:var(--faint)}
.grow .lane{position:relative;height:100%;margin-right:16px}
.lane .span{position:absolute;top:50%;height:6px;margin-top:-3px;border-radius:3px;background:var(--none-soft);box-shadow:inset 0 0 0 1px var(--rule)}
.lane .span.closed{background:color-mix(in srgb,var(--ok) 28%,transparent);box-shadow:none}
.lane .span.nu{background:transparent;box-shadow:inset 0 0 0 1px var(--faint);border-style:dashed}
.lane .span.open{background:linear-gradient(90deg,var(--accent-soft),color-mix(in srgb,var(--accent) 40%,transparent))}
.lane .mk{position:absolute;top:50%;width:8px;height:8px;margin:-4px 0 0 -4px;border-radius:50%;box-shadow:0 0 0 2px var(--panel)}
.lane .mk.ev{width:2px;height:12px;margin:-6px 0 0 -1px;border-radius:1px;background:var(--faint);box-shadow:none;opacity:.7}
.gdetail{position:sticky;top:76px;max-height:calc(100vh - 96px);overflow:auto}
.gdetail .dh{padding:16px 18px 10px;border-bottom:1px solid var(--rule-2)}
.gdetail .dh h3{margin:6px 0 4px;font-size:18px;letter-spacing:-.01em;line-height:1.3;overflow-wrap:anywhere}
.gdetail .db{padding:4px 18px 18px}
.gdetail .db h4{font-size:13px;color:var(--muted);margin:16px 0 4px;font-weight:600}
.kv{display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px 12px;font-size:13.5px;margin:0}
.kv dt{color:var(--muted)}
.kv dd{margin:0;overflow-wrap:anywhere}
.linkish{border:0;background:none;padding:0;color:var(--accent);cursor:pointer;text-align:left;font-size:inherit}
.linkish:hover{text-decoration:underline}
.path{font-family:var(--mono);color:var(--muted)}.path a{color:inherit;text-decoration:none}.path a:hover,.path a:focus-visible{color:var(--accent);text-decoration:underline}
.glegend{display:flex;gap:14px;flex-wrap:wrap;padding:10px 18px;border-top:1px solid var(--rule-2);font-size:12px;color:var(--muted)}
.glegend span{display:inline-flex;gap:6px;align-items:center}
/* Tree */
.tree{padding:8px 10px 12px}
.tree details{margin-left:18px}
.tree>details{margin-left:0}
.tree summary,.tree .leaf{display:flex;gap:8px;align-items:center;padding:5px 8px;border-radius:6px;flex-wrap:wrap}
.tree summary:hover{background:var(--sunk)}
.tree summary::before{content:"";width:6px;height:6px;border:solid var(--faint);border-width:0 1.6px 1.6px 0;transform:rotate(-45deg);margin:0 4px 0 -2px;flex:none;transition:transform .15s}
.tree details[open]>summary::before{transform:rotate(45deg)}
.tree .leaf{margin-left:18px;color:var(--muted);font-size:13.5px}
.tree .kids{border-left:1px solid var(--rule);margin-left:15px;padding-left:2px}
.tree .lbl{overflow-wrap:anywhere;min-width:0}
/* Evidence table */
.etable{width:100%;border-collapse:collapse;font-size:14px}
.etable th{text-align:left;font-weight:600;font-size:12.5px;color:var(--muted);padding:10px 14px;border-bottom:1px solid var(--rule)}
.etable td{padding:10px 14px;border-top:1px solid var(--rule-2);vertical-align:top}
.etable td.a{font-family:var(--mono);font-size:13px;overflow-wrap:anywhere;font-weight:600}
.etable td.n{white-space:nowrap;color:var(--muted);font-size:12.5px}
/* Decisions, findings */
.dec{padding:14px 18px;display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px 14px}
.dec .av{width:30px;height:30px;border-radius:50%;display:grid;place-items:center;font-size:12px;font-weight:700;background:var(--accent-soft);color:var(--accent)}
.dec .av.person{background:var(--ok-soft);color:var(--ok)}
.dec .what{font-weight:600;overflow-wrap:anywhere}
.dec .why{color:var(--muted);font-size:14px;overflow-wrap:anywhere}
.dec .m{color:var(--muted);font-size:12.5px;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:20px}
.fl{padding:11px 18px;display:grid;grid-template-columns:auto minmax(0,1fr);gap:10px;align-items:start;font-size:14px}
.fl .t{overflow-wrap:anywhere}
.fl .t small{display:block;color:var(--muted);font-size:12.5px;margin-top:2px}
.ico{width:16px;height:16px;margin-top:2px}
footer{color:var(--muted);font-size:12.5px;padding:24px 0 40px;border-top:1px solid var(--rule);margin-top:48px}
[hidden]{display:none!important}
@media (prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
@media (max-width:1100px){.graph{grid-template-columns:1fr}.gdetail{position:static;max-height:none}}
@media (max-width:900px){.hero .wrap{grid-template-columns:1fr;gap:24px}.numbers{grid-template-columns:repeat(2,minmax(0,1fr))}.cols{grid-template-columns:1fr}
  .bar .wrap{flex-wrap:wrap}.tools{width:100%}.search{flex:1;width:auto}}
@media (max-width:640px){.wrap{padding:0 16px}.strip-head span{display:none}body{font-size:14.5px}.ask{font-size:26px}
  .row{grid-template-columns:auto minmax(0,1fr) auto;gap:8px;padding:12px 14px}.row .id{display:none}.row .side{grid-column:2/4;text-align:left;padding:0}
  .body{padding:0 14px 14px}.tile .val{font-size:24px}.strip{height:30px}.seg{font-size:11px;padding:0 3px;justify-content:center}
  .etable,.etable tbody{display:block}.etable thead{display:none}.etable tr{display:grid;grid-template-columns:1fr auto;border-top:1px solid var(--rule-2);padding:6px 0}.etable td{border:0;padding:3px 14px}.etable td.a{grid-column:1/-1}
  .grow{grid-template-columns:var(--gut) minmax(0,1fr)!important}.grow .gt{flex-wrap:wrap;gap:4px 8px;padding-bottom:4px}
  .grow .gt .tt{flex:1 1 100%;white-space:normal}.grow .gt .chip{margin-left:0!important}
  .grow .lane{grid-column:2/-1;height:16px;margin:0 12px 10px 0}.gaxis{display:none}
  .tools{flex-wrap:wrap}.search{flex:1 1 100%}.filter{width:100%}.filter button{flex:1;padding:6px 4px}}
@media print{:root{--bg:#fff;--panel:#fff;--sunk:#fff;--shadow:none}.bar,.theme,.btn,.skip,.sh .actions{display:none!important}
  .hero .wrap{grid-template-columns:1fr}.graph{grid-template-columns:1fr}.gdetail{position:static;max-height:none}
  section{break-inside:auto}.row,.jd,.tile,.dec,.fl,.ev,tr{break-inside:avoid}.sh{break-after:avoid}body{font-size:12px}a{color:inherit;text-decoration:none}}
`;

// The client: plain script, drawn from the data block with text nodes only. No backtick in it; its one interpolation is
// the path pattern, from paths.ts.
const JS = String.raw`
(function () {
"use strict";
var V = JSON.parse(document.getElementById("lk-data").textContent);
var doc = document, R = doc.documentElement;

var SVGNS = "http://www.w3.org/2000/svg";
function h(tag, attrs) {
  var el = doc.createElement(tag), kids = Array.prototype.slice.call(arguments, 2);
  if (attrs) for (var k in attrs) {
    var v = attrs[k];
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v; else if (k === "on") { for (var ev in v) el.addEventListener(ev, v[ev]); }
    else if (k === "text") el.textContent = v; else el.setAttribute(k, v === true ? "" : v);
  }
  add(el, kids);
  return el;
}
function add(el, kids) {
  (Array.isArray(kids) ? kids : [kids]).forEach(function (c) {
    if (c === undefined || c === null || c === false) return;
    if (Array.isArray(c)) add(el, c); else el.appendChild(typeof c === "string" || typeof c === "number" ? doc.createTextNode(String(c)) : c);
  });
}
function s(tag, attrs) {
  var el = doc.createElementNS(SVGNS, tag);
  for (var k in attrs || {}) el.setAttribute(k, attrs[k]);
  add(el, Array.prototype.slice.call(arguments, 2));
  return el;
}
function byId(xs) { var m = {}; xs.forEach(function (x) { m[x.id] = x; }); return m; }
var J = byId(V.judgements), E = byId(V.evidence), I = byId(V.iterations), L = byId(V.lines);
var C = byId(V.iterations.filter(function (i) { return i.closed; }).map(function (i) { return { id: i.closed.id, iteration: i.id }; }));
// A path (1.12.e20) with each segment its own link to its prefix's anchor: 1 opens the root, 1.12 its part, 1.12.e20
// the evidence. The dots are not links.
function pathEl(p) {
  var segs = String(p).split("."), kids = [];
  segs.forEach(function (seg, k) {
    var to = "#" + segs.slice(0, k + 1).join(".");
    if (k) kids.push(".");
    kids.push(h("a", { href: to, on: { click: function (ev) {
      ev.preventDefault();
      if (location.hash !== to) location.hash = to;   // the address says where; following now opens it at once, the same link twice too
      follow();
    } } }, seg));
  });
  return h("code", { "class": "path", "data-path": p, title: capital(V.words.path.word) + ": " + V.words.path.means }, kids);
}
// What a decision is about, or a link names: a path's segments as links, anything else as written.
var PATH = new RegExp(${JSON.stringify(PATH.source)});
function named(x) { return PATH.test(x) ? pathEl(x) : h("code", null, x); }
function plural(n, w, ws) { return n + " " + (n === 1 ? w : (ws || w + "s")); }
function short(x) { return String(x).slice(0, 7); }

// Status: label, tone, icon, and the filter group it belongs to.
// The words are the vocabulary's (V.words, from words.ts); a line's "findings" is contradicted, a judgement's not verified.
var WORDS = V.words, capital = function (x) { return x.charAt(0).toUpperCase() + x.slice(1); };
var ST = {
  delivered: [capital(WORDS.line.delivered.word), "ok", "check", "done"], clean: [capital(WORDS.verified.clean.word), "ok", "check", "done"],
  findings: [capital(WORDS.verified.findings.word), "bad", "alert", "attn"], stale: [capital(WORDS.line.stale.word), "warn", "clock", "attn"],
  unchecked: [capital(WORDS.verified.unchecked.word), "odd", "question", "attn"], "not-yet": [capital(WORDS.line["not-yet"].word), "none", "ring", "todo"],
  "not-used": [capital(WORDS.mark["not-used"].word), "off", "slash", "off"], conflict: ["Conflict", "bad", "alert", "attn"]
};
function st(x) { return ST[x] || [x, "none", "ring", "todo"]; }
function icon(name, cls) {
  var g = s("svg", { viewBox: "0 0 16 16", "aria-hidden": "true", "class": cls || "" });
  var ring = s("circle", { cx: 8, cy: 8, r: 6.5, fill: "none", stroke: "currentColor", "stroke-width": 1.6 });
  var disc = s("circle", { cx: 8, cy: 8, r: 7.2, fill: "currentColor" });
  var line = function (d, c) { return s("path", { d: d, fill: "none", stroke: c || "var(--panel)", "stroke-width": 1.8, "stroke-linecap": "round", "stroke-linejoin": "round" }); };
  if (name === "check") add(g, [disc, line("M4.8 8.2l2.1 2.1 4.3-4.5")]);
  else if (name === "alert") add(g, [disc, line("M8 4.6v4"), s("circle", { cx: 8, cy: 11.3, r: 1, fill: "var(--panel)" })]);
  else if (name === "clock") add(g, [disc, line("M8 4.6V8l2.4 1.6")]);
  else if (name === "question") add(g, [disc, line("M6.2 6.3a1.9 1.9 0 1 1 2.6 1.7c-.5.2-.8.6-.8 1.1v.3"), s("circle", { cx: 8, cy: 11.6, r: .95, fill: "var(--panel)" })]);
  else if (name === "slash") add(g, [ring, line("M4.2 11.8l7.6-7.6", "currentColor")]);
  else if (name === "chev") add(g, [line("M6 4l4 4-4 4", "currentColor")]);
  else if (name === "hand") add(g, [disc, line("M8 4.4v4.2M5.6 7.4v1.8a2.4 2.4 0 0 0 4.8 0V6.2")]);
  else add(g, [ring]);
  return g;
}
function chip(status, label) { var m = st(status); return h("span", { "class": "chip t-" + m[1] }, icon(m[2]), label || m[0]); }

// Time
var t0 = V.timeline.length ? Date.parse(V.timeline[0].at) : Date.now();
var t1 = V.timeline.length ? Date.parse(V.timeline[V.timeline.length - 1].at) : t0;
if (t1 - t0 < 60000) t1 = t0 + 60000;
var spanDays = (t1 - t0) / 86400000;
function when(at) {
  var d = new Date(at);
  return spanDays > 1 ? d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" })
    : d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: (t1 - t0) < 600000 ? "2-digit" : undefined });
}
function dur(hours) {
  if (hours < 1 / 60) return Math.max(0, Math.round(hours * 3600)) + " s";
  if (hours < 1) return Math.round(hours * 60) + " min";
  if (hours < 48) return (Math.round(hours * 10) / 10) + " h";
  return (Math.round(hours / 2.4) / 10) + " days";
}
function usd(n) { return "$" + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
function judgeName(j) { return j.name + (j.judge.kind === "person" ? " (" + j.by.name + ")" : ""); }   // the name from the view (words.ts)
function itTitle(id) { return I[id] ? I[id].title : id; }
function jStatus(j) { return j.status === "clean" && j.stale ? "stale" : j.status; }

// Filtering: each top-level row carries its group(s) and its text.
function mark(el, groups, text) { el.setAttribute("data-g", groups.join(" ")); el.setAttribute("data-q", text.toLowerCase()); return el; }

// ---------- Hero ----------
var o = V.outcome;
function hero() {
  var lines = o.ask.split("\n"), first = lines.shift();
  var needs = V.needsYou;
  var themeBtn = h("button", { "class": "btn ghost theme", type: "button", "aria-label": "Switch light or dark", on: { click: function () {
    var dark = R.getAttribute("data-theme") ? R.getAttribute("data-theme") === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
    R.setAttribute("data-theme", dark ? "light" : "dark");
  } } }, "Light / dark");
  var strip = h("ul", { "class": "strip", "aria-label": "Done-when lines" },
    V.lines.map(function (l) {
      var m = st(l.status);
      return h("li", null, h("button", { "class": "seg t-" + m[1], type: "button", title: l.id + " " + l.text + ": " + m[0],
        "aria-label": l.id + ", " + m[0] + ": " + l.text,
        on: { click: function () { openLine(l.id); } } }, l.id));
    }));
  var counts = {};
  V.lines.forEach(function (l) { counts[l.status] = (counts[l.status] || 0) + 1; });
  return h("header", { "class": "hero", id: "outcome" }, h("div", { "class": "wrap" },
    h("div", null,
      h("div", { "class": "brand" }, h("b", null, "loopkit"), h("span", { "class": "sep" }), h("span", null, "Work item report"), themeBtn),
      h("span", { "class": "verdict" + (o.done ? " done" : "") }, icon(o.done ? "check" : "ring"), o.done ? "Done" : "Not done"),
      h("h1", { "class": "ask" }, first),
      lines.length ? h("p", { "class": "askmore" }, lines.join("\n")) : null,
      h("div", { "class": "meta" },
        h("span", null, "Item ", h("code", null, o.item)),
        // Each version opens from its path: the one shown, or with more than one, each in the list of versions.
        h("span", { id: o.versions.length > 1 ? null : o.version }, "Outcome version ", pathEl(o.version)),
        o.versions.length > 1 ? h("details", { "class": "ranges" }, h("summary", null, plural(o.versions.length, "version")),
          h("table", null, h("tbody", null, o.versions.map(function (v) {
            return h("tr", { id: v.id }, h("td", null, pathEl(v.id)), h("td", null, when(v.at) + ", " + v.by.name), h("td", null, (v.approved ? "approved" : "not approved") + (v.why ? ": " + v.why : "")));
          })))) : null,
        h("span", { "class": o.approved ? "t-ok" : "t-warn" }, o.approved ? "Approved by the owner" : "Not approved yet")),
      h("div", { "class": "strip-head" }, h("strong", null, V.numbers.outcome.label),
        h("span", null, "One block per done-when line. Select one to open it.")),
      strip,
      h("div", { "class": "legend" }, ["delivered", "findings", "stale", "not-yet"].filter(function (k) { return counts[k]; })
        .map(function (k) { return h("span", { "class": "t-" + st(k)[1] }, icon(st(k)[2], "ico"), h("span", { style: "color:var(--muted)" }, st(k)[0] + " " + counts[k])); }))),
    h("aside", { id: "needs-you", "class": "needs" + (needs.length ? " has" : ""), "aria-labelledby": "needs-h" },
      h("h2", { id: "needs-h" }, h("span", { "class": needs.length ? "t-warn" : "t-ok" }, icon(needs.length ? "hand" : "check", "ico")),
        needs.length ? "Needs you" : "Nothing needs you"),
      h("p", { "class": "sub" }, needs.length ? plural(needs.length, "thing") + " only the owner can settle." : "No approval, decision or change is waiting on the owner."),
      needs.length ? h("ol", null, needs.map(function (n) {
        // The owner's command, to copy: an approval, or a decision by its path; the text says the rest.
        var cmd = /loopkit (?:[a-z]+ [^;]*?--version [^\s;]+|decide \S+ \S+ --why <text>)/.exec(n);
        return h("li", null, n.replace(/: the owner runs .*$/, "").replace(/ \(loopkit decide [^)]*\)/, "").replace(/; the owner answers with loopkit .*$/, ""),
          cmd ? command(cmd[0]) : null);
      })) : null)));
}
function command(text) {
  var b = h("button", { "class": "btn", type: "button", on: { click: function () {
    var done = function () { b.textContent = "Copied"; setTimeout(function () { b.textContent = "Copy"; }, 1500); };
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(done, function () {}); } } }, "Copy");
  return h("div", { "class": "cmd" }, h("code", null, text), b);
}

// ---------- Numbers ----------
function numbers() {
  var n = V.numbers;
  var tip = h("div", { "class": "tip", "aria-hidden": "true" });
  var cw = 300, chh = 44, pts = V.timeline.map(function (t) { return [Date.parse(t.at), t.costUsd]; });
  var max = Math.max(n.cost.usd, 0.01);
  var x = function (t) { return (t - t0) / (t1 - t0) * cw; }, y = function (c) { return chh - 2 - c / max * (chh - 6); };
  var d = pts.length ? "M0 " + y(0) + pts.map(function (p) { return "H" + x(p[0]).toFixed(1) + "V" + y(p[1]).toFixed(1); }).join("") + "H" + cw : "";
  var dot = s("circle", { r: 3.5, fill: "var(--accent)", stroke: "var(--panel)", "stroke-width": 2, visibility: "hidden" });
  var spark = s("svg", { "class": "spark", viewBox: "0 0 " + cw + " " + chh, preserveAspectRatio: "none", role: "img",
      "aria-label": "Recorded model cost over time, from $0 to " + usd(n.cost.usd) },
    s("line", { x1: 0, x2: cw, y1: chh - 2, y2: chh - 2, stroke: "var(--rule)", "stroke-width": 1, "vector-effect": "non-scaling-stroke" }),
    s("path", { d: d + (d ? "V" + (chh - 2) + "H0Z" : ""), fill: "var(--accent-soft)", stroke: "none" }),
    s("path", { d: d, fill: "none", stroke: "var(--accent)", "stroke-width": 2, "vector-effect": "non-scaling-stroke", "stroke-linejoin": "round" }), dot);
  // Only the cost: a removed charge is told under Decisions, a turn over the limit under Needs you.
  // Each usage record, by its path: a turn's tokens and cost; one taken back is marked so.
  var turns = V.usage.length ? h("details", { "class": "ranges", id: "usage" }, h("summary", null, "Cost by turn: " + plural(V.usage.length, "usage record")),
    h("table", null, h("tbody", null, V.usage.map(function (u) {
      return h("tr", { id: u.id, title: u.tokens + " tokens, " + u.by.name + (u.why ? "; " + u.why : "") }, h("td", null, pathEl(u.id)), h("td", null, when(u.at)),
        h("td", null, u.withdrawn ? "removed " + usd(u.costUsd) : u.corrects ? "removes " + u.corrects : usd(u.costUsd)));
    })))) : null;
  var costTile = h("div", { "class": "tile" }, h("h3", null, "Cost"),
    h("div", { "class": "val" }, usd(n.cost.usd)),
    h("p", null, n.cost.label),
    spark, tip, turns);
  function move(ev) {
    if (!pts.length) return;
    var r = spark.getBoundingClientRect(), t = t0 + (ev.clientX - r.left) / r.width * (t1 - t0), best = pts[0];
    pts.forEach(function (p) { if (p[0] <= t) best = p; });
    dot.setAttribute("cx", x(best[0])); dot.setAttribute("cy", y(best[1])); dot.setAttribute("visibility", "visible");
    tip.style.display = "block"; tip.style.left = (ev.clientX - costTile.getBoundingClientRect().left) + "px";
    tip.style.top = (r.top - costTile.getBoundingClientRect().top - 4) + "px";
    tip.textContent = usd(best[1]) + " by " + when(new Date(best[0]).toISOString());
  }
  spark.addEventListener("pointermove", move);
  spark.addEventListener("pointerleave", function () { tip.style.display = "none"; dot.setAttribute("visibility", "hidden"); });
  var js = V.judgements.filter(function (j) { return j.judge.kind !== "check" || j.status !== "clean"; });
  var segs = V.lines.map(function (l) { return h("i", { style: "flex:1;height:6px;border-radius:3px;background:var(--" + ({ ok: "ok", bad: "bad", warn: "warn", none: "rule" })[st(l.status)[1]] + ")" }); });
  return h("div", { id: "numbers", "class": "numbers", role: "group", "aria-label": "The four numbers" },
    h("div", { "class": "tile" }, h("h3", null, "Outcome"),
      h("div", { "class": "val" }, n.outcome.delivered + "/" + n.outcome.total, h("small", null, n.outcome.label.replace(/^[0-9/]+ /, ""))),
      h("p", null, plural(V.findings.length, "finding")),
      h("div", { style: "display:flex;gap:3px;margin-top:14px" }, segs)),
    h("div", { "class": "tile" }, h("h3", null, "Time"), h("div", { "class": "val" }, dur(n.time.hours)),
      h("p", null, n.time.label), n.time.from ? h("p", { style: "margin-top:10px" }, when(n.time.from) + " to " + when(n.time.to)) : null),
    costTile,
    h("div", { "class": "tile" }, h("h3", null, "Rework"), h("div", { "class": "val" }, String(n.rework.findings), h("small", null, n.rework.label.replace(/^\d+ /, ""))),
      h("p", null, plural(n.rework.notUsed, "iteration") + " " + WORDS.mark["not-used"].word),
      h("div", { "class": "dots", role: "img", "aria-label": "Each model, person and failing check judgement in order, by status" },
        js.map(function (j) { return h("i", { "class": j.status, title: judgeName(j) + ": " + st(j.status)[0].toLowerCase() + ", " + itTitle(j.iteration) }); }))));
}

// ---------- Pieces: judgements and evidence ----------
function who(e) {
  var p = e.provenance;
  if (e.author === "conflict") return h("span", { "class": "tag bad" }, icon("alert", "ico"), "Conflict: the source says a person wrote it; an agent made records here");
  if (p === "unchecked") return h("span", { "class": "tag" }, "Provenance unchecked");
  if (!p) return null;
  if (!p.ranges) return h("span", { "class": "tag" }, p.source + ": " + p.note);
  var agent = p.ranges.reduce(function (a, r) { return a + r.count; }, 0);
  var label = e.author === "human" ? "written by a person" : agent ? plural(agent, "line") + " in agent sessions" : "agent sessions";
  var sessions = p.sessions.map(function (x) { return [x.tool, x.model].filter(Boolean).join(" ") || x.id; })
    .filter(function (x, k, xs) { return xs.indexOf(x) === k; }).join(", ");
  // The source gives the agent's line ranges and how many humans it names, not a human line count: no split is drawn.
  return h("span", { "class": "who" }, e.author === "none" ? null : h("span", { "class": "tag " + (e.author === "human" ? "" : "acc") }, e.author === "human" ? "Person" : "Agent"),
    label + (p.humans ? ", " + plural(p.humans, "human") + " named" : "") + (sessions ? " (" + sessions + ")" : ""));
}
function evidenceItem(e, anchor) {
  if (!e) return null;
  var p = e.provenance;
  return h("div", { "class": "ev", id: anchor ? e.id : null },
    h("div", { "class": "addr" }, e.address),
    h("div", { "class": "n mono", style: "color:var(--muted)" }, short(e.hash)),
    h("div", { "class": "facts" }, pathEl(e.id), h("span", { "class": "tag" }, e.what), e.version ? h("span", { "class": "tag" }, "at " + short(e.version)) : null,
      e.unpinned ? h("span", { "class": "tag warn" }, "Unpinned: the address does not name the version") : null, who(e),
      e.note ? h("span", { style: "color:var(--muted);font-size:13px" }, e.note) : null),
    p && p.ranges && p.ranges.length ? h("details", { "class": "ranges" }, h("summary", null, "Line ranges in " + plural(p.ranges.length, "file")),
      h("table", null, h("tbody", null, p.ranges.map(function (r) { return h("tr", null, h("td", null, r.file), h("td", null, r.ranges), h("td", null, plural(r.count, "line"))); })))) : null);
}
function judgement(j, opts) {
  opts = opts || {};
  var line = opts.line;
  var flags = [
    opts.decides ? h("span", { "class": "tag acc" }, "Decides " + line) : null,
    j.stale ? h("span", { "class": "tag warn" }, "Stale: what it judged changed since") : null,
    j.unpinned ? h("span", { "class": "tag warn" }, "Judged unpinned work: " + j.unpinned) : null,
    !j.counted ? h("span", { "class": "tag" }, "History: a later one counts") : null,
    j.startedBy ? h("span", { "class": "tag" }, "Run started by " + j.startedBy) : null];
  var says = line ? j.lines.filter(function (x) { return x.id === line; }) : j.lines;
  return h("div", { "class": "jd" + (opts.decides ? " decides" : "") + (j.counted ? "" : " hist"), id: opts.anchor ? j.id : null },
    h("div", { "class": "jh" }, chip(jStatus(j)), h("span", { "class": "name" }, judgeName(j)), pathEl(j.id), flags,
      h("span", { "class": "when" }, [when(j.at), j.costUsd !== undefined ? usd(j.costUsd) : null, j.ms ? (j.ms / 1000).toFixed(1) + " s" : null].filter(Boolean).join(", "))),
    h("div", { "class": "jb" },
      opts.showIt ? h("div", { style: "color:var(--muted);font-size:13px" }, "On ", h("button", { "class": "linkish", type: "button", on: { click: function () { selectIt(j.iteration, true); } } }, itTitle(j.iteration))) : null,
      says.length ? [h("h4", null, line ? "Says" : "Says, per line"), h("div", { "class": "says" }, says.map(function (x) {
        return chip(x.says === "delivered" ? "delivered" : x.says === "contradicted" ? "findings" : "not-yet", x.id + " " + WORDS.line[x.says === "contradicted" ? "findings" : x.says].word); }))] : null,
      j.findings.length ? [h("h4", null, j.status === "unchecked" ? "Why it is unchecked" : "Findings"), h("ul", null, j.findings.map(function (f) { return h("li", null, f); }))] : null,
      j.extras.length ? [h("h4", null, "Unasked work it saw"), h("ul", null, j.extras.map(function (f) { return h("li", null, f); }))] : null,
      j.evidence.length ? [h("h4", null, "Evidence it judged"), j.evidence.map(function (id) { return evidenceItem(E[id]) || h("div", { "class": "ev" }, id + ": not readable"); })] : null));
}
function section(id, title, count, lede, body, actions, hot) {
  return h("section", { id: id, "aria-labelledby": id + "-h" },
    h("div", { "class": "sh" }, h("h2", { id: id + "-h" }, title), count !== null ? h("span", { "class": "count" }, count) : null,
      actions ? h("div", { "class": "actions" }, actions) : null),
    lede ? h("p", { "class": "lede" }, lede) : null, body);
}
function panel(rows, emptyText, cls) {
  var p = h("div", { "class": "panel rows " + (cls || "") }, rows.length ? rows : h("div", { "class": "empty" }, emptyText));
  if (rows.length) p.appendChild(h("div", { "class": "nomatch" }, "Nothing here matches the search or filter."));
  return p;
}

// ---------- Done when ----------
function doneWhen() {
  var rows = V.lines.map(function (l) {
    var js = l.judgements.map(function (id) { return J[id]; }).filter(Boolean);
    js.sort(function (a, b) { return (b.id === l.by) - (a.id === l.by); });
    var by = l.by && J[l.by];
    var text = [l.id, l.text, l.status].concat(js.map(function (j) { return judgeName(j) + " " + j.id + " " + j.findings.join(" ") + " " + j.evidence.map(function (e) { return E[e] ? E[e].address : e; }).join(" "); })).join(" ");
    var d = h("details", { id: l.id },   // a line opens from its path, #d1
      h("summary", { "class": "row" }, icon("chev", "caret"), h("span", { "class": "id" }, l.id), h("span", { "class": "txt" }, l.text),
        h("span", { "class": "side" }, chip(l.status), " ")),
      h("div", { "class": "body" },
        h("div", { style: "color:var(--muted);font-size:13.5px" }, by ? "Decided by " + judgeName(by) + " on " + itTitle(by.iteration) + "." : "No model or person judgement speaks to this line yet."),
        js.map(function (j) { return judgement(j, { line: l.id, decides: j.id === l.by, showIt: true }); })));
    return mark(d, [st(l.status)[3]], text);
  });
  return section("done-when", "Done when", V.numbers.outcome.label,
    "Each line is done when the latest person's judgement, or else the latest model review, says it is delivered on evidence that has not moved since. Open a line for the judgements that speak to it and what they judged.",
    panel(rows, "No done-when lines."), [expander("done-when", true), expander("done-when", false)]);
}
function expander(id, open) {
  return h("button", { "class": "btn ghost", type: "button", on: { click: function () {
    doc.querySelectorAll("#" + id + " details").forEach(function (d) { d.open = open; }); } } }, open ? "Expand all" : "Collapse all");
}
function openLine(id) {
  var d = doc.getElementById(id);
  if (!d) return;
  d.open = true; d.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
  d.querySelector("summary").focus({ preventScroll: true });
}

// ---------- Attention: open findings and what to look at again ----------
function attention() {
  var f = V.findings.map(function (x) {
    return mark(h("div", { "class": "fl" }, h("span", { "class": "t-bad" }, icon("alert", "ico")),
      h("div", { "class": "t" }, x.text, h("small", null, itTitle(x.iteration) + ", ", pathEl(x.judgement)))), ["attn"], x.text + " " + itTitle(x.iteration));
  });
  var l = V.look.map(function (x) {
    return mark(h("div", { "class": "fl" }, h("span", { "class": "t-warn" }, icon("clock", "ico")), h("div", { "class": "t" }, x)), ["attn"], x);
  });
  return section("attention", "Open findings", plural(V.findings.length, "finding") + ", " + plural(V.look.length, "thing") + " to look at again",
    "Findings of the judgements that count on used iterations, newest first; then evidence to look at again: stale judgements, work judged unpinned and provenance in conflict.",
    h("div", { "class": "cols" }, panel(f, "No open findings."), panel(l, "Nothing to look at again.")));
}

// ---------- Iterations: graph and time lanes ----------
var order = [], depth = {};
(function () {
  var seen = {};
  function walk(it, d) {
    if (seen[it.id]) return; seen[it.id] = 1; order.push(it); depth[it.id] = d;
    V.iterations.filter(function (c) { return c.parents[0] === it.id; }).forEach(function (c) { walk(c, d + 1); });
  }
  V.iterations.filter(function (i) { return !i.parents.length; }).forEach(function (i) { walk(i, 0); });
  V.iterations.forEach(function (i) { if (!seen[i.id]) walk(i, 0); });
})();
var maxDepth = order.reduce(function (m, i) { return Math.max(m, depth[i.id]); }, 0);
var COL = 18, GUT = (maxDepth + 1) * COL + 14;
function itStatus(i) { return i.closed && i.closed.as === "not-used" ? "not-used" : i.status; }
function tone(x) { return "var(--" + ({ ok: "ok", bad: "bad", warn: "warn", odd: "odd", none: "none", off: "off" })[st(x)[1]] + ")"; }
var rowsEl = {}, detailEl, detailTitle, gsvg;
// The graph's lines and nodes, measured from where the rows are laid out; drawn again on resize and on filtering.
function drawGutter() {
  if (!gsvg) return;
  gsvg.textContent = "";
  gsvg.setAttribute("height", gsvg.parentNode.offsetHeight);
  var shown = function (id) { return rowsEl[id] && !rowsEl[id].hidden; };
  var cx = function (id) { return depth[id] * COL + 10; };
  var cy = function (id) { var r = rowsEl[id]; return r.offsetTop + Math.min(r.offsetHeight / 2, 22); };
  order.forEach(function (i) {
    if (!shown(i.id)) return;
    i.parents.forEach(function (p, n) {
      if (!shown(p)) return;
      var x0 = cx(p), y0 = cy(p), x1 = cx(i.id), y1 = cy(i.id);
      var d = n === 0 ? "M" + x0 + " " + (y0 + 6) + "V" + (y1 - 8) + "Q" + x0 + " " + y1 + " " + (x0 + 8) + " " + y1 + "H" + (x1 - 6)
        : "M" + (x0 + 6) + " " + y0 + "C" + (x1 + 30) + " " + y0 + " " + (x1 + 30) + " " + y1 + " " + (x1 + 6) + " " + y1;
      gsvg.appendChild(s("path", { d: d, fill: "none", stroke: "var(--faint)", "stroke-width": 1.5, "stroke-dasharray": n === 0 ? "" : "3 3" }));
    });
    if (i.alternativeTo && shown(i.alternativeTo)) {
      var a = i.alternativeTo, xa = Math.max(cx(a), cx(i.id)) + 9;
      gsvg.appendChild(s("path", { d: "M" + (cx(a) + 6) + " " + cy(a) + "C" + (xa + 14) + " " + cy(a) + " " + (xa + 14) + " " + cy(i.id) + " " + (cx(i.id) + 6) + " " + cy(i.id),
        fill: "none", stroke: "var(--accent)", "stroke-width": 1.4, "stroke-dasharray": "1 3", "stroke-linecap": "round" }));
    }
  });
  order.forEach(function (i) {
    if (!shown(i.id)) return;
    var x = cx(i.id), y = cy(i.id), status = itStatus(i), r = i.parents.length ? 5.5 : 7;
    gsvg.appendChild(i.closed || !i.used ? s("circle", { cx: x, cy: y, r: r, fill: status === "not-used" ? "var(--panel)" : tone(status), stroke: status === "not-used" ? "var(--off)" : "var(--panel)", "stroke-width": status === "not-used" ? 1.6 : 2, "stroke-dasharray": status === "not-used" ? "2 2" : "" })
      : s("circle", { cx: x, cy: y, r: r - .8, fill: "var(--panel)", stroke: tone(status), "stroke-width": 2.4 }));
  });
}
function iterations() {
  var cols = GUT + "px minmax(200px,1.5fr) minmax(0,1fr)";
  var ticks = [];
  for (var k = 0; k <= 2; k++) ticks.push(h("span", { style: "left:" + (k * 50) + "%" }, when(new Date(t0 + (t1 - t0) * k / 2).toISOString())));
  var axis = h("div", { "class": "gaxis", style: "grid-template-columns:" + cols }, h("span"), h("span", { style: "padding-left:0;font-size:12px;color:var(--muted);align-self:center" }, "Iteration"),
    h("div", { "class": "ticks", style: "margin-right:16px" }, ticks));
  gsvg = s("svg", { width: GUT, style: "position:absolute;left:0;top:0;pointer-events:none;z-index:1", "aria-hidden": "true" });
  var list = h("div", { "class": "glist panel", style: "position:relative;--gut:" + GUT + "px" }, axis, gsvg);
  order.forEach(function (i) {
    var status = itStatus(i), start = Date.parse(i.at), end = i.closed ? Date.parse(i.closed.at) : t1;
    var pct = function (t) { return Math.max(0, Math.min(100, (t - t0) / (t1 - t0) * 100)); };
    var marks = V.timeline.filter(function (t) { return t.iteration === i.id && (t.kind === "judgement" || t.kind === "evidence"); });
    var lane = h("div", { "class": "lane", "aria-hidden": "true" },
      h("div", { "class": "span " + (status === "not-used" ? "nu" : i.closed ? "closed" : "open"), style: "left:" + pct(start) + "%;width:" + Math.max(.6, pct(end) - pct(start)) + "%" }),
      marks.map(function (t) {
        return t.kind === "evidence" ? h("i", { "class": "mk ev", style: "left:" + pct(Date.parse(t.at)) + "%" })
          : h("i", { "class": "mk", style: "left:" + pct(Date.parse(t.at)) + "%;background:" + tone(t.status === "clean" ? "clean" : t.status) });
      }));
    var njs = i.judgements.length, nev = i.evidence.length;
    var b = h("button", { "class": "grow" + (status === "not-used" ? " notused" : ""), type: "button", style: "grid-template-columns:" + cols, id: i.id,
        "aria-label": i.title + ", " + st(status)[0] + (i.closed ? ", closed " + i.closed.as : ", open"),
        on: { click: function () { selectIt(i.id); }, keydown: function (ev) {
          var step = ev.key === "ArrowDown" ? 1 : ev.key === "ArrowUp" ? -1 : 0;
          if (!step) return;
          ev.preventDefault();
          for (var k = order.indexOf(i) + step; order[k]; k += step) {
            var nb = rowsEl[order[k].id];
            if (!nb.hidden) { nb.focus(); selectIt(order[k].id); return; }
          }
        } } },
      h("span", { "class": "gut" }),
      h("span", { "class": "gt" }, h("span", { "class": "tt" }, i.title), i.alternativeTo ? h("span", { "class": "tag acc" }, "alternative") : null,
        h("span", { "class": "chip t-" + st(status)[1], style: "margin-left:auto" }, icon(st(status)[2]), i.closed ? (i.closed.as === "done" ? "Done, " + st(status)[0].toLowerCase() : "Not used") : "Open, " + st(status)[0].toLowerCase())),
      lane);
    b.title = i.title + (njs || nev ? " (" + plural(njs, "judgement") + ", " + plural(nev, "evidence", "evidence") + ")" : "");
    rowsEl[i.id] = b;
    list.appendChild(mark(b, [st(status)[3], i.closed ? "" : "todo"], i.title + " " + i.id + " " + (i.closed && i.closed.why || "")));
  });
  list.appendChild(h("div", { "class": "nomatch" }, "No iteration matches the search or filter."));
  list.appendChild(h("div", { "class": "glegend" },
    h("span", null, svgDot("var(--ok)", true), "Closed done"), h("span", null, svgDot("var(--accent)", false), "Open"),
    h("span", null, svgDot("var(--off)", false, true), "Closed, not used"),
    h("span", null, h("svg", { width: 26, height: 8 }), "Alternatives joined by a dotted line"),
    h("span", null, h("i", { style: "width:8px;height:8px;border-radius:50%;background:var(--ok);display:inline-block" }), "Judgement"),
    h("span", null, h("i", { style: "width:2px;height:12px;border-radius:1px;background:var(--faint);display:inline-block" }), "Evidence added")));
  var alt = list.querySelector(".glegend svg"); alt.appendChild(s("path", { d: "M1 4H25", stroke: "var(--accent)", "stroke-width": 1.6, "stroke-dasharray": "1 3", "stroke-linecap": "round" }));
  detailEl = h("div", { "class": "gdetail panel" });
  detailTitle = h("h3", { "aria-live": "polite" });
  var open = V.iterations.filter(function (i) { return i.used && !i.closed; }).length, nu = V.iterations.filter(function (i) { return i.closed && i.closed.as === "not-used"; }).length;
  return section("iterations", "Iterations", plural(V.iterations.length, "iteration") + ", " + open + " open, " + nu + " not used",
    "The work as a graph, each part under the iteration it is part of, beside its time from start to close. Dots on a lane are judgements, coloured by status. Select an iteration for its judgements, evidence and why it closed; arrow keys move between them.",
    h("div", { "class": "graph" }, list, detailEl));
}
function svgDot(c, filled, dashed) {
  return h("span", { style: "width:10px;height:10px;border-radius:50%;display:inline-block;" + (filled ? "background:" + c : "border:2px " + (dashed ? "dashed " : "solid ") + c) });
}
var current;
function selectIt(id, scroll) {
  var i = I[id];
  if (!i) return;
  if (current && rowsEl[current]) rowsEl[current].removeAttribute("aria-current");
  current = id; rowsEl[id].setAttribute("aria-current", "true");
  var status = itStatus(i);
  var link = function (x) { return I[x] ? h("button", { "class": "linkish", type: "button", on: { click: function () { selectIt(x, true); } } }, I[x].title) : named(x); };
  var sep = function (xs) { return xs.length ? xs.map(function (x) { return h("div", null, link(x)); }) : "none"; };
  var js = i.judgements.map(function (x) { return J[x]; }).filter(Boolean).reverse();
  detailEl.textContent = "";
  detailTitle.textContent = i.title;
  add(detailEl, [
    h("div", { "class": "dh" }, chip(status, i.closed ? (i.closed.as === "done" ? "Closed done, " + st(status)[0].toLowerCase() : "Closed, not used") : "Open, " + st(status)[0].toLowerCase()),
      detailTitle, pathEl(i.id)),
    h("div", { "class": "db" },
      i.closed ? [h("h4", { id: i.closed.id }, i.closed.as === "done" ? "Why it closed" : "Why it was not used"), h("p", { style: "margin:0;overflow-wrap:anywhere" }, i.closed.why || "(no why given)")] : null,
      h("h4", null, "Where it sits"),
      h("dl", { "class": "kv" },
        h("dt", null, "Started"), h("dd", null, when(i.at) + " by " + i.by.name + " (" + i.by.kind + ")"),
        i.closed ? [h("dt", null, "Closed"), h("dd", null, when(i.closed.at) + " by " + i.closed.by.name + " (" + i.closed.by.kind + ")")] : null,
        h("dt", null, "Part of"), h("dd", null, i.parents.length ? sep(i.parents) : "the work item itself"),
        i.children.length ? [h("dt", null, "Parts"), h("dd", null, sep(i.children))] : null,
        i.alternativeTo ? [h("dt", null, "Alternative to"), h("dd", null, link(i.alternativeTo))] : null,
        i.alternatives.length ? [h("dt", null, "Alternatives"), h("dd", null, sep(i.alternatives))] : null,
        h("dt", null, "Own status"), h("dd", null, st(i.own)[0] + (i.children.length ? "; with its parts and their join: " + st(i.status)[0].toLowerCase() : ""))),
      h("h4", null, "Judgements, newest first (" + js.length + ")"),
      js.length ? js.map(function (j) { return judgement(j, { anchor: true }); }) : h("p", { style: "margin:0;color:var(--muted)" }, "None yet."),
      h("h4", null, "Evidence added here (" + i.evidence.length + ")"),
      i.evidence.length ? i.evidence.map(function (x) { return evidenceItem(E[x], true); }) : h("p", { style: "margin:0;color:var(--muted)" }, "None."))]);
  if (scroll) {
    rowsEl[id].scrollIntoView({ block: "nearest" });
    if (getComputedStyle(detailEl).position !== "sticky") detailEl.scrollIntoView({ block: "start", behavior: "smooth" });
  }
}

// ---------- Verification: top down ----------
function verification() {
  var t = h("div", { "class": "tree" });
  function node(open, label, kids) {
    return h("details", open ? { open: true } : null, h("summary", null, label), h("div", { "class": "kids" }, kids));
  }
  function itNode(i, line) {
    var js = (line ? L[line].judgements.map(function (x) { return J[x]; }).filter(function (j) { return j && j.iteration === i.id; })
      : i.judgements.map(function (x) { return J[x]; }).filter(function (j) { return j && (j.counted || j.unaccepted); }));
    return node(false, [chip(itStatus(i)), h("span", { "class": "lbl" }, i.title)], js.map(function (j) {
      var says = line ? j.lines.filter(function (x) { return x.id === line; })[0] : null;
      return node(false, [chip(jStatus(j)), h("span", { "class": "lbl" }, judgeName(j) + (says ? ", says " + says.says : "")), pathEl(j.id),
        j.unpinned ? h("span", { "class": "tag warn" }, "unpinned") : null, j.unaccepted ? h("span", { "class": "tag" }, WORDS.notAccepted) : null],
        j.evidence.length ? j.evidence.map(function (x) { var e = E[x]; return h("div", { "class": "leaf" }, h("code", null, e ? e.address : x), e ? h("span", null, e.what + (e.version ? " at " + short(e.version) : "")) : "not readable",
          e && e.author === "conflict" ? h("span", { "class": "tag bad" }, "conflict") : e && e.author !== "none" ? h("span", { "class": "tag" }, e.author) : null); })
          : h("div", { "class": "leaf" }, "No evidence named."));
    }));
  }
  var spoke = {};
  V.lines.forEach(function (l) { l.judgements.forEach(function (x) { if (J[x]) spoke[J[x].iteration] = 1; }); });
  add(t, node(true, [chip(o.done ? "delivered" : "not-yet", o.done ? "Done" : "Not done"), h("span", { "class": "lbl" }, o.ask.split("\n")[0])], [
    V.lines.map(function (l) {
      var its = V.iterations.filter(function (i) { return l.judgements.some(function (x) { return J[x] && J[x].iteration === i.id; }); });
      return node(false, [chip(l.status), pathEl(l.id), h("span", { "class": "lbl" }, l.text)],
        its.length ? its.map(function (i) { return itNode(i, l.id); }) : h("div", { "class": "leaf" }, "No judgement speaks to it yet."));
    }),
    node(false, [h("span", { "class": "lbl", style: "font-weight:600" }, "Other used iterations")],
      V.iterations.filter(function (i) { return i.used && !spoke[i.id]; }).map(function (i) { return itNode(i); })),
    node(false, [h("span", { "class": "lbl", style: "font-weight:600" }, "Closed, not used")],
      V.iterations.filter(function (i) { return i.closed && i.closed.as === "not-used"; }).map(function (i) {
        return h("div", { "class": "leaf" }, chip("not-used"), h("span", null, i.title + ": " + (i.closed.why || ""))); }))]));
  return section("verification", "Verification", "top down",
    "From the outcome to each line, the iterations and judgements that speak to it, and the evidence each judged.",
    h("div", { "class": "panel" }, t), [expander("verification", true), expander("verification", false)]);
}

// ---------- Evidence ----------
function evidence() {
  var latest = {};
  V.evidence.forEach(function (e) { latest[e.address + "|" + e.iteration] = e; });
  var es = Object.keys(latest).map(function (k) { return latest[k]; }).reverse();
  var counts = { agent: 0, human: 0, conflict: 0, none: 0 };
  es.forEach(function (e) { counts[e.author]++; });
  var rows = es.map(function (e) {
    var bad = e.author === "conflict";
    return mark(h("tr", null,
      h("td", { "class": "a" }, e.address, e.note ? h("div", { style: "font-family:var(--sans);font-weight:400;color:var(--muted);font-size:12.5px" }, e.note) : null),
      h("td", null, h("div", { style: "display:flex;gap:6px;flex-wrap:wrap" }, h("span", { "class": "tag" }, e.what), e.version ? h("span", { "class": "tag mono" }, short(e.version)) : h("span", { "class": "tag mono" }, "#" + short(e.hash)),
        e.unpinned ? h("span", { "class": "tag warn" }, "unpinned") : null), h("div", { style: "margin-top:6px" }, who(e))),
      h("td", null, h("button", { "class": "linkish", type: "button", on: { click: function () { selectIt(e.iteration, true); doc.getElementById("iterations").scrollIntoView(); } } }, itTitle(e.iteration))),
      h("td", { "class": "n" }, when(e.at))), [bad || e.unpinned ? "attn" : ""], e.address + " " + e.what + " " + itTitle(e.iteration) + " " + e.author);
  });
  var table = h("div", { "class": "panel", style: "overflow:hidden" }, es.length ? h("table", { "class": "etable" },
    h("thead", null, h("tr", null, h("th", null, "Address"), h("th", null, "What and who wrote it"), h("th", null, "Iteration"), h("th", null, "Added"))),
    h("tbody", null, rows)) : h("div", { "class": "empty" }, "No evidence yet."));
  if (es.length) table.appendChild(h("div", { "class": "nomatch" }, "No evidence matches the search or filter."));
  return section("evidence", "Evidence", plural(es.length, "piece", "pieces") + ": " + counts.agent + " by an agent, " + counts.human + " by a person, " + counts.conflict + " in conflict, " + counts.none + " with no author named",
    "The latest record per address and iteration, newest first. Who wrote it comes from the provenance source, checked against who made the iteration's records.", table);
}

// ---------- Decisions ----------
function decisions() {
  var ws = V.withdrawals.map(function (w) {
    return { at: w.at, el: mark(h("div", { "class": "dec" }, h("span", { "class": "av", "aria-hidden": "true" }, "$"),
      h("div", null, h("div", { "class": "m" }, h("span", null, "Charge removed"), h("span", { "class": "tag" }, "by " + w.by), h("span", null, when(w.at)), pathEl(w.id)),
        h("div", { "class": "what" }, "Removed a " + usd(w.usd) + " charge: " + w.why))), [""], "removed charge " + w.why + " " + w.by) };
  });
  var ds = V.decisions.map(function (d) {
    var person = d.by.kind === "person";
    return mark(h("div", { "class": "dec", id: d.id }, h("span", { "class": "av" + (person ? " person" : ""), "aria-hidden": "true" }, person ? "P" : d.by.kind === "agent" ? "A" : "L"),
      h("div", null, h("div", { "class": "m" }, h("span", null, "About ", I[d.about] ? I[d.about].title : named(d.about)), h("span", { "class": "tag " + (person ? "" : "acc") }, d.by.kind + ": " + d.by.name), h("span", null, when(d.at)), pathEl(d.id)),
        h("div", { "class": "what" }, d.what), h("div", { "class": "why" }, "Why: " + (d.why || "(none given)")),
        d.links.length ? h("div", { "class": "m", style: "margin-top:4px" }, "Links: ", d.links.map(function (x) { return I[x] ? h("button", { "class": "linkish", type: "button", on: { click: function () { selectIt(x, true); doc.getElementById("iterations").scrollIntoView(); } } }, I[x].title) : named(x); })) : null)),
      [V.needsYou.some(function (n) { return n.indexOf("decision " + d.id + " ") === 0; }) ? "attn" : ""], d.about + " " + d.what + " " + (d.why || "") + " " + d.by.name);
  });
  var rows = ds.map(function (el, k) { return { at: V.decisions[k].at, el: el }; }).concat(ws)
    .sort(function (a, b) { return Date.parse(b.at) - Date.parse(a.at); }).map(function (x) { return x.el; });
  return section("decisions", "Decisions", plural(V.decisions.length, "decision") + (V.withdrawals.length ? ", " + plural(V.withdrawals.length, "removed charge") : "") + ", newest first",
    "Every decision, with its author. An agent's counts once recorded; one about the blueprint, the store, who is a person or who approves waits under Needs you. A removed charge is a turn's cost taken out of the total, with who, why and when.", panel(rows, "No decisions recorded."));
}

// ---------- Decided by agents ----------
function agents() {
  var rows = V.agents.map(function (d) {
    return mark(h("div", { "class": "dec" }, h("span", { "class": "av", "aria-hidden": "true" }, "A"),
      h("div", null, h("div", { "class": "m" }, h("span", { "class": "tag acc" }, "by " + d.by), h("span", null, when(d.at)), pathEl(d.id)),
        h("div", { "class": "what" }, d.what), h("div", { "class": "why" }, "Why: " + (d.why || "(none given)")),
        h("div", { "class": "m", style: "margin-top:4px" }, capital(d.does) + ": ", h("code", null, d.overturn)))), [""], d.what + " " + (d.why || "") + " " + d.by);
  });
  return section("agents", WORDS.agents, plural(V.agents.length, "decision") + ", newest first",
    "Each counts already; none waits on you. Each says what its overturn does: a removed charge is charged again, unasked work an agent kept is off course again; for any other, an overturn records that you disagree and undoes nothing.",
    panel(rows, "No agent decisions to look at."));
}

// ---------- Off course ----------
function offCourse() {
  var groups = {}, keys = [];
  V.offCourse.forEach(function (x) { if (!groups[x.iteration]) { groups[x.iteration] = []; keys.push(x.iteration); } groups[x.iteration].push(x.text); });
  var rows = keys.map(function (k) {
    var prefix = new RegExp("^" + k.replace(/[.*+?^$()|[\]\\{}]/g, "\\$&") + " .*?: ");
    var d = h("details", null, h("summary", { "class": "row", style: "grid-template-columns:auto minmax(0,1fr) auto" }, icon("chev", "caret"), h("span", { "class": "txt" }, itTitle(k)),
        h("span", { "class": "side" }, h("span", { "class": "chip t-warn" }, String(groups[k].length)))),
      h("div", { "class": "body" }, h("ul", { style: "margin:0;padding-left:18px" }, groups[k].map(function (t) { return h("li", { style: "margin:4px 0;overflow-wrap:anywhere" }, t.replace(prefix, "")); }))));
    return mark(d, ["attn"], itTitle(k) + " " + groups[k].join(" "));
  });
  return section("off-course", "Off course", plural(V.offCourse.length, "item") + " across " + plural(keys.length, "iteration"),
    "Unasked work a model review saw, lines a judgement contradicted, and the same findings three times running; grouped by iteration, newest first.", panel(rows, "Nothing went off course."));
}

// ---------- Bar: sections, search, filter ----------
var FILTERS = [["all", "All"], ["attn", "Needs attention"], ["done", "Done"], ["todo", "Not yet"]], filter = "all", query = "";
function apply() {
  doc.querySelectorAll("[data-g]").forEach(function (el) {
    var g = el.getAttribute("data-g").split(" ");
    el.hidden = !((filter === "all" || g.indexOf(filter) >= 0) && (!query || el.getAttribute("data-q").indexOf(query) >= 0));
  });
  doc.querySelectorAll(".panel").forEach(function (p) {
    var rs = p.querySelectorAll("[data-g]");
    p.classList.toggle("allhidden", rs.length > 0 && Array.prototype.every.call(rs, function (r) { return r.hidden; }));
  });
  drawGutter();
}
function bar() {
  var tocs = [["done-when", "Done when", V.outcome.delivered + "/" + V.outcome.total], ["agents", WORDS.agents, V.agents.length],
    ["attention", "Findings", V.findings.length, V.findings.length > 0], ["iterations", "Iterations", V.iterations.length],
    ["verification", "Verification", ""], ["evidence", "Evidence", null], ["decisions", "Decisions", V.decisions.length + V.withdrawals.length],
    ["off-course", "Off course", V.offCourse.length]];
  var input = h("input", { "class": "search", type: "search", placeholder: "Search  ( / )", "aria-label": "Search the report",
    on: { input: function () { query = input.value.trim().toLowerCase(); apply(); } } });
  doc.addEventListener("keydown", function (ev) {
    if (ev.key === "/" && doc.activeElement !== input && !/INPUT|TEXTAREA/.test(doc.activeElement.tagName)) { ev.preventDefault(); input.focus(); }
  });
  var btns = FILTERS.map(function (f) {
    return h("button", { type: "button", "aria-pressed": f[0] === filter ? "true" : "false", on: { click: function () {
      filter = f[0]; btns.forEach(function (b, k) { b.setAttribute("aria-pressed", FILTERS[k][0] === filter ? "true" : "false"); }); apply(); } } }, f[1]);
  });
  return h("nav", { "class": "bar", "aria-label": "Sections" }, h("div", { "class": "wrap" },
    h("div", { "class": "toc" }, tocs.map(function (t) {
      return h("a", { href: "#" + t[0], "class": t[3] ? "hot" : "" }, t[1], t[2] !== null && t[2] !== "" ? h("b", null, String(t[2])) : null); })),
    h("div", { "class": "tools" }, input, h("div", { "class": "filter", role: "group", "aria-label": "Show by status" }, btns))));
}

// ---------- Page ----------
var app = doc.getElementById("app");
app.textContent = "";
add(app, [h("a", { "class": "skip", href: "#done-when" }, "Skip to the done-when lines"), hero(),
  h("div", { "class": "wrap" }, numbers()), bar(),
  h("main", { "class": "wrap", id: "main" }, doneWhen(), agents(), attention(), iterations(), verification(), evidence(), decisions(), offCourse(),
    h("footer", null, "Drawn from the work item's records by loopkit report. Time is " + V.numbers.time.label + "; cost is " + V.numbers.cost.label + "; rework: " + V.numbers.rework.label + "."))]);
drawGutter();
var frame;
addEventListener("resize", function () { cancelAnimationFrame(frame); frame = requestAnimationFrame(drawGutter); });
var firstOpen = order.filter(function (i) { return i.used && !i.closed && i.parents.length; }).pop() || order[0];
if (firstOpen) selectIt(firstOpen.id);
var firstBad = V.lines.filter(function (l) { return l.status !== "delivered"; })[0];
if (firstBad && doc.getElementById(firstBad.id)) doc.getElementById(firstBad.id).open = true;
// A link into the page (the status line's: #needs-you, #done-when, #attention, #numbers, #verification, or any path)
// opens what it names, scrolled to. Every thing with a path is drawn with that path as its id: an iteration's row; its
// evidence, judgements (those that no longer count too) and close in its panel, drawn when it is selected; a done-when
// line; an outcome version; a decision; a usage record under Cost. A path that names nothing opens the nearest prefix
// that does. The page is drawn after the browser looked for the anchor, so it is looked for again here.
function open(p) {
  var on = (J[p] || E[p] || C[p] || {}).iteration;
  if (I[on]) selectIt(on);
  else if (I[p]) selectIt(p);
  return doc.getElementById(p);
}
function follow() {
  var want = decodeURIComponent(location.hash.slice(1)), el = null;
  for (var p = want; p && !el; p = p.lastIndexOf(".") > 0 ? p.slice(0, p.lastIndexOf(".")) : "") el = open(p);
  if (!el) return;
  for (var d = el; d; d = d.parentElement) if (d.tagName === "DETAILS") d.open = true;   // it and whatever holds it
  el.scrollIntoView();
}
follow();
addEventListener("hashchange", follow);
var was = [];
addEventListener("beforeprint", function () { was = []; doc.querySelectorAll("details").forEach(function (d) { was.push([d, d.open]); d.open = true; }); });
addEventListener("afterprint", function () { was.forEach(function (x) { x[0].open = x[1]; }); });
})();
`;

/** The report page: one self-contained file, drawn in the browser from the view embedded in it. */
export function reportPage(view: View): string {
  const title = `${view.outcome.ask.split("\n")[0]!.slice(0, 120)}: loopkit report`;
  return ["<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
    '<meta name="viewport" content="width=device-width, initial-scale=1">', '<meta name="color-scheme" content="light dark">',
    `<title>${esc(title)}</title>`, `<style>${CSS}</style>`, "</head>", "<body>",
    `<div id="app"><noscript><p style="padding:24px">This page draws the report with its inline script. The same report, as text: loopkit report</p></noscript></div>`,
    `<script type="application/json" id="lk-data">${data(view)}</script>`,
    `<script>${JS}</script>`, "</body>", "</html>", ""].join("\n");
}
