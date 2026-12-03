import { PATH } from "../core/paths";
import type { View } from "../core/view";
import { lines, raw, tidy } from "../core/said";

// The report page, as the owner approved it (Task 10c): one file, nothing fetched. The view goes in as JSON in a data
// block, every "<" escaped, so no recorded text can close it; the inline script draws the page from it with text
// nodes only, never parsed markup. Every word a person reads comes from the view (words.ts through `words`, and the
// core's own fields); the page parses no sentence. Record text (Task 10d) reaches the page with its control, bidi and
// format characters taken out (`data`), and record text inside one of loopkit's sentences shows in quotes (`T`).

const ESC: Record<string, string> = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
const esc = (s: string) => s.replace(/[&<>"']/g, c => ESC[c]!);
const data = (v: View) => JSON.stringify(v, (_, x) => typeof x === "string" ? x.replace(/[\x00-\x08\x0b-\x1f\x7f-\x9f\p{Cf}]/gu, "") : x).replace(/</g, "\\u003c").replace(/\u2028/g, "\\u2028").replace(/\u2029/g, "\\u2029");

const CSS = String.raw`
:root{color-scheme:light;
  --bg:#F4F5F8;--surface:#FFFFFF;--sunken:#EFF1F5;--hover:#F6F7FA;
  --ink:#151A24;--ink2:#485062;--ink3:#6B7486;--line:#E2E5EB;--line2:#D2D7E0;
  --accent:#3346C8;--accent-ink:#FFFFFF;--accent-soft:#E8EBFB;
  --ok:#17784B;--ok-soft:#E2F2E9;--stale:#985800;--stale-soft:#FAEFD9;
  --bad:#BF2F2A;--bad-soft:#FBE6E5;--todo:#8A93A4;--todo-soft:#ECEEF2;
  --shadow:0 1px 2px rgba(21,26,36,.05),0 0 0 1px var(--line);
  --s1:4px;--s2:8px;--s3:12px;--s4:16px;--s5:24px;--s6:32px;--s7:48px;
  --r1:5px;--r2:8px;--r3:12px;
  --f-xs:12px;--f-sm:13px;--f-md:14px;--f-lg:16px;--f-xl:20px;--f-2xl:24px;
  --sans:-apple-system,BlinkMacSystemFont,"Segoe UI Variable Text","Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif;
  --mono:ui-monospace,"SF Mono",SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){color-scheme:dark;
  --bg:#0D1015;--surface:#151920;--sunken:#1B2029;--hover:#1A1F27;
  --ink:#E8EBF1;--ink2:#AAB2C0;--ink3:#8A93A4;--line:#262C36;--line2:#323946;
  --accent:#8D9BFF;--accent-ink:#0D1015;--accent-soft:#232A4A;
  --ok:#4FC58C;--ok-soft:#16301F;--stale:#EDA640;--stale-soft:#33270F;
  --bad:#FF7469;--bad-soft:#3A1A19;--todo:#6E7788;--todo-soft:#20252E;--shadow:0 0 0 1px var(--line)}}
:root[data-theme=dark]{color-scheme:dark;
  --bg:#0D1015;--surface:#151920;--sunken:#1B2029;--hover:#1A1F27;
  --ink:#E8EBF1;--ink2:#AAB2C0;--ink3:#8A93A4;--line:#262C36;--line2:#323946;
  --accent:#8D9BFF;--accent-ink:#0D1015;--accent-soft:#232A4A;
  --ok:#4FC58C;--ok-soft:#16301F;--stale:#EDA640;--stale-soft:#33270F;
  --bad:#FF7469;--bad-soft:#3A1A19;--todo:#6E7788;--todo-soft:#20252E;--shadow:0 0 0 1px var(--line)}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:400 var(--f-md)/1.5 var(--sans);font-variant-numeric:tabular-nums;overflow-wrap:anywhere}
button{font:inherit;color:inherit;background:none;border:0;padding:0;cursor:pointer;text-align:left}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:var(--r1)}
h1,h2,h3,h4{margin:0;font-weight:600;letter-spacing:-.01em}
code,.mono{font-family:var(--mono);font-size:.92em}
.skip{position:absolute;left:-999px;top:8px;background:var(--surface);padding:8px 12px;z-index:30}
.skip:focus{left:12px}
.wrap{max-width:1400px;margin:0 auto;padding:0 var(--s5)}
.grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:var(--s5)}
.c-12{grid-column:1/-1}.c-8{grid-column:span 8}.c-4{grid-column:span 4}
.stack{display:flex;flex-direction:column;gap:var(--s5);min-width:0}
.muted{color:var(--ink3)}
.clamp1,.clamp2{display:-webkit-box;-webkit-box-orient:vertical;overflow:hidden}
.clamp1{-webkit-line-clamp:1}.clamp2{-webkit-line-clamp:2}
.clamp1.open,.clamp2.open{-webkit-line-clamp:unset;display:block}
.label{display:inline-block;font-size:11px;font-weight:500;color:var(--ink3);border:1px dashed var(--line2);border-radius:var(--r1);padding:0 6px;white-space:nowrap;vertical-align:1px}
/* top bar */
.top{position:sticky;top:0;z-index:5;background:color-mix(in srgb,var(--bg) 88%,transparent);backdrop-filter:blur(8px);-webkit-backdrop-filter:blur(8px);border-bottom:1px solid var(--line)}
.top .wrap{display:flex;align-items:center;gap:var(--s3);height:48px}
.brand{display:flex;align-items:center;gap:var(--s2);font-weight:600;flex:none}
.brand-mark{display:grid;place-items:center;width:24px;height:24px;border-radius:7px;background:var(--accent);color:var(--accent-ink);font-size:15px;line-height:1}
.crumb{color:var(--ink3);font-size:var(--f-sm);min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.top-right{margin-left:auto;display:flex;align-items:center;gap:var(--s3);flex:none}
.stamp{font-size:var(--f-xs);color:var(--ink3)}
.btn{display:inline-flex;align-items:center;gap:6px;height:28px;padding:0 10px;border-radius:var(--r1);border:1px solid var(--line2);background:var(--surface);font-size:var(--f-sm);font-weight:500;white-space:nowrap;flex:none}
.btn:hover{background:var(--hover)}
.btn svg{width:14px;height:14px;flex:none}
.btn.done{color:var(--ok);border-color:color-mix(in srgb,var(--ok) 40%,var(--line2))}
.btn-quiet{border-color:transparent;background:transparent;color:var(--ink2)}
.btn-quiet:hover{background:var(--sunken)}
/* hero */
.hero{padding:14px 0 12px}
.badges{display:flex;gap:var(--s2);flex-wrap:wrap;margin-bottom:8px}
.badge{display:inline-flex;align-items:center;gap:6px;height:24px;padding:0 9px;border-radius:999px;font-size:var(--f-xs);font-weight:600;background:var(--sunken);color:var(--ink2);white-space:nowrap}
.badge .dot{width:7px;height:7px;border-radius:50%;background:currentColor}
.badge.notdone{background:var(--stale-soft);color:var(--stale)}
.badge.isdone{background:var(--ok-soft);color:var(--ok)}
.badge.eta{background:var(--accent-soft);color:var(--accent)}
a.badge:hover{text-decoration:none;color:var(--ink)}
h1{font-size:var(--f-2xl);line-height:1.25;max-width:70ch}
.ask{cursor:pointer;font-size:var(--f-2xl);font-weight:600;line-height:30px;letter-spacing:-.01em;max-width:70ch}
.badge.work{display:inline-block;line-height:24px;max-width:min(460px,100%);overflow:hidden;text-overflow:ellipsis}
.askmore{margin:4px 0 0;color:var(--ink2);max-width:90ch;cursor:pointer;white-space:pre-line}
.meter{display:flex;gap:3px;margin-top:12px}
.seg{flex:1 1 0;min-width:0;display:flex;flex-direction:column;gap:4px;align-items:stretch;color:inherit}
.seg:hover{text-decoration:none}
.seg-bar{height:10px;border-radius:3px;background:var(--todo-soft);box-shadow:inset 0 0 0 1px var(--line2)}
.seg.delivered .seg-bar{background:var(--ok);box-shadow:none}
.seg.stale .seg-bar{background:repeating-linear-gradient(135deg,var(--stale) 0 4px,color-mix(in srgb,var(--stale) 55%,transparent) 4px 8px);box-shadow:none}
.seg.findings .seg-bar{background:var(--bad);box-shadow:none}
.seg-id{font-size:11px;color:var(--ink3);text-align:center;overflow:hidden;white-space:nowrap;line-height:1.2}
.seg:hover .seg-bar{filter:brightness(1.1);outline:2px solid var(--line2);outline-offset:1px}
.seg:hover .seg-id{color:var(--ink)}
/* cards */
main{padding-bottom:var(--s4)}
.card{background:var(--surface);border-radius:var(--r3);box-shadow:var(--shadow);min-width:0;scroll-margin-top:60px}
.card-head{display:flex;align-items:center;gap:var(--s2) var(--s3);flex-wrap:wrap;padding:var(--s3) var(--s4)}
.card-head h2{font-size:var(--f-lg)}
.count{display:inline-grid;place-items:center;min-width:22px;height:20px;padding:0 6px;border-radius:999px;background:var(--sunken);color:var(--ink2);font-size:var(--f-xs);font-weight:600}
.count.hot{background:var(--accent);color:var(--accent-ink)}
.card-sub{font-size:var(--f-sm);color:var(--ink3);flex-basis:100%;margin:-6px 0 0}
.head-tools{margin-left:auto;display:flex;gap:var(--s2);flex-wrap:wrap}
.more{display:flex;justify-content:center;padding:var(--s2) var(--s4);border-top:1px solid var(--line)}
.more button{font-size:var(--f-sm);font-weight:500;color:var(--accent);padding:4px 8px;border-radius:var(--r1)}
.more button:hover{background:var(--accent-soft)}
.empty{padding:var(--s3) var(--s4) var(--s4);color:var(--ink3);font-size:var(--f-sm);border-top:1px solid var(--line)}
.filter{display:inline-flex;background:var(--sunken);border-radius:var(--r2);padding:2px;gap:2px;flex-wrap:wrap}
.filter button{font-size:var(--f-xs);font-weight:500;color:var(--ink2);padding:3px 9px;border-radius:6px;white-space:nowrap}
.filter button[aria-pressed=true]{background:var(--surface);color:var(--ink);box-shadow:0 0 0 1px var(--line2)}
.filter b{font-weight:600;margin-left:3px;color:var(--ink3)}
/* state chips */
.state{display:inline-flex;align-items:center;gap:5px;font-size:var(--f-xs);font-weight:600;white-space:nowrap;padding:1px 8px;border-radius:999px}
.st-delivered,.st-clean{color:var(--ok);background:var(--ok-soft)}
.st-stale{color:var(--stale);background:var(--stale-soft)}
.st-not-yet,.st-unchecked{color:var(--ink2);background:var(--todo-soft)}
.st-findings{color:var(--bad);background:var(--bad-soft)}
.st-not-used{color:var(--ink3);background:transparent;box-shadow:inset 0 0 0 1px var(--line2)}
/* done when */
.list{list-style:none;margin:0;padding:0}
.ln{display:grid;grid-template-columns:30px minmax(0,1fr) 152px;gap:var(--s3);align-items:start;padding:4px var(--s4);border-top:1px solid var(--line);color:inherit;font-size:var(--f-sm);line-height:17px}
.ln .state{line-height:16px}
.ln:hover{background:var(--hover);text-decoration:none}
.lid{font-weight:600;color:var(--ink2)}
.cause{display:block;color:var(--stale);font-size:var(--f-xs);line-height:17px}
.lmeta{display:flex;flex-direction:column;align-items:flex-end;gap:0;text-align:right}
.judge{font-size:11px;line-height:14px;color:var(--ink3);white-space:nowrap}
/* needs you, decided by agents */
.need{border-top:1px solid var(--line)}
.need-top{display:flex;align-items:center;gap:var(--s2);padding:7px var(--s3) 7px var(--s4)}
.need-main{flex:1;min-width:0;display:flex;align-items:center;gap:var(--s3);padding:2px 0}
.kind{flex:none;width:72px;text-align:center;font-size:11px;font-weight:600;padding:2px 0;border-radius:var(--r1);background:var(--sunken);color:var(--ink2)}
.kind.k-approve,.kind.k-blueprint{background:var(--accent);color:var(--accent-ink)}
.kind.k-charge{background:var(--stale-soft);color:var(--stale)}
.need-what{flex:1;min-width:0;font-size:var(--f-sm);color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.chev{flex:none;width:14px;height:14px;color:var(--ink3);transition:transform .15s}
.need.open .chev{transform:rotate(90deg)}
.need-why{display:none;padding:0 var(--s4) var(--s3) calc(var(--s4) + 72px + var(--s3));font-size:var(--f-sm);color:var(--ink2)}
.need.open .need-why{display:block}
.need-why p{margin:0 0 var(--s2)}
.cmd{display:block;background:var(--sunken);border-radius:var(--r1);padding:5px 9px;font-family:var(--mono);font-size:12px;color:var(--ink);white-space:pre-wrap;overflow-wrap:anywhere;min-width:0}
.links{font-size:var(--f-xs);color:var(--ink3);margin-top:var(--s2)}
.agent{border-top:1px solid var(--line);padding:10px var(--s4);font-size:var(--f-sm)}
.agent .what{font-weight:500;cursor:pointer}
.agent .why{color:var(--ink2);cursor:pointer;margin-top:2px}
.agent .meta{color:var(--ink3);font-size:var(--f-xs);margin-top:4px}
.overturn{display:flex;gap:var(--s2);align-items:center;margin-top:6px;min-width:0}
.overturn .does{font-size:var(--f-xs);color:var(--ink3);min-width:0}
/* numbers */
.facts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));margin:0;border-top:1px solid var(--line)}
.fact{padding:10px var(--s4);min-width:0;border-top:1px solid var(--line)}
.fact:nth-child(even){border-left:1px solid var(--line)}
.fact:nth-child(-n+2){border-top:0}
.fact:last-child:nth-child(odd){grid-column:1/-1}
.fact dt{font-size:var(--f-xs);color:var(--ink3)}
.fact dd{margin:2px 0 0;font-size:var(--f-xl);font-weight:600;letter-spacing:-.01em;line-height:1.3}
.fact dd.words{font-size:var(--f-md);font-weight:500;letter-spacing:0}
.fact .sub{display:block;font-size:var(--f-xs);font-weight:400;color:var(--ink3);letter-spacing:0;line-height:1.4;margin-top:2px}
.fact.want dd{color:var(--accent)}
/* where work is */
.where{display:grid;grid-template-columns:84px minmax(0,1fr);gap:var(--s3);padding:9px var(--s4);border-top:1px solid var(--line);font-size:var(--f-sm);color:inherit}
.where:hover{background:var(--hover);text-decoration:none}
.where .w{color:var(--ink3)}
.where .sub{color:var(--ink3);font-size:var(--f-xs);margin-top:2px}
/* timeline */
.tl{padding:0 var(--s4) var(--s2)}
.tl-it{display:grid;grid-template-columns:minmax(0,300px) minmax(0,1fr) 104px;gap:var(--s3);align-items:center;padding:5px 0;border-top:1px solid var(--line);color:inherit}
a.tl-it:hover{background:var(--hover);text-decoration:none}
.tl-label{display:flex;gap:var(--s2);min-width:0;font-size:var(--f-sm)}
.tl-label .pid{flex:none;width:42px;color:var(--ink3);font-weight:500}
.tl-label .t{min-width:0;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.tl-label.alt{padding-left:14px}
.track{position:relative;height:18px}
.track::before{content:"";position:absolute;left:0;right:0;top:50%;border-top:1px dashed var(--line)}
.bar{position:absolute;top:4px;height:10px;border-radius:3px;min-width:3px}
.bar.clean{background:color-mix(in srgb,var(--ok) 30%,transparent);box-shadow:inset 0 0 0 1px color-mix(in srgb,var(--ok) 60%,transparent)}
.bar.findings,.bar.stale,.bar.unchecked{background:color-mix(in srgb,var(--stale) 25%,transparent);box-shadow:inset 0 0 0 1px var(--stale)}
.bar.not-yet{background:transparent;box-shadow:inset 0 0 0 1px var(--todo)}
.bar.not-used{background:transparent;box-shadow:inset 0 0 0 1px var(--todo);opacity:.6}
.tick{position:absolute;top:2px;width:2px;height:14px;border-radius:1px;transform:translateX(-1px)}
.tick.clean{background:var(--ok)}.tick.findings{background:var(--bad)}.tick.unchecked{background:var(--todo)}
.tl-end{font-size:var(--f-xs);color:var(--ink3);text-align:right;white-space:nowrap}
.axis{position:relative;height:18px;font-size:11px;color:var(--ink3)}
.axis span{position:absolute;top:2px;transform:translateX(-50%);white-space:nowrap}
.axis span.first{transform:none}
.cost-chart{position:relative;height:56px}
.cost-chart svg{position:absolute;left:0;top:0;width:100%;height:100%;overflow:visible}
.cost-area{fill:color-mix(in srgb,var(--accent) 14%,transparent)}
.cost-line{fill:none;stroke:var(--accent);stroke-width:1.5}
.cost-cap{font-size:var(--f-xs);color:var(--ink2);text-align:right}
.cost-cap b{display:block;font-size:var(--f-sm);color:var(--ink)}
.legend{display:flex;gap:var(--s4);flex-wrap:wrap;font-size:var(--f-xs);color:var(--ink3)}
.legend i{display:inline-block;vertical-align:middle;margin-right:5px}
.lg-bar{width:14px;height:8px;border-radius:2px;background:color-mix(in srgb,var(--ok) 30%,transparent);box-shadow:inset 0 0 0 1px var(--ok)}
.lg-tick{width:2px;height:11px;border-radius:1px}
.spent-band{position:relative;height:10px;border-radius:3px;overflow:hidden;background:var(--line)}
.spent-band span{position:absolute;top:0;bottom:0}
.lg-spent{width:10px;height:10px;border-radius:2px}
.sp-working{background:var(--ok)}.sp-waiting{background:var(--accent)}.sp-blocked{background:var(--bad)}.sp-idle{background:var(--todo)}
.spent-legend{margin-top:var(--s2)}
.lg-line{width:14px;height:2px;background:var(--accent)}
/* records: tabs and tables */
.tabs{display:flex;gap:2px;flex-wrap:wrap;padding:0 var(--s3);border-bottom:1px solid var(--line)}
.tab{display:inline-flex;align-items:center;gap:6px;padding:8px 10px 10px;font-size:var(--f-sm);font-weight:500;color:var(--ink3);border-bottom:2px solid transparent;margin-bottom:-1px}
.tab:hover{color:var(--ink)}
.tab[aria-selected=true]{color:var(--ink);border-bottom-color:var(--accent)}
.panel-tools{display:flex;gap:var(--s3);align-items:center;flex-wrap:wrap;padding:var(--s3) var(--s4);scroll-margin-top:60px}
.panel-tools p{margin:0;font-size:var(--f-sm);color:var(--ink3);flex:1 1 260px}
.thead,.trow{display:grid;grid-template-columns:var(--cols);gap:var(--s3);align-items:start;padding:7px var(--s4)}
.thead{font-size:var(--f-xs);color:var(--ink3);font-weight:500;border-top:1px solid var(--line);padding-top:5px;padding-bottom:5px;background:var(--sunken)}
.trow{border-top:1px solid var(--line);font-size:var(--f-sm);color:inherit}
a.trow:hover{background:var(--hover);text-decoration:none}
.trow>*{min-width:0}
.trow .p{font-weight:500;color:var(--ink2)}
.num{text-align:right}
.hash{font-family:var(--mono);font-size:12px;color:var(--ink2)}
.flag{color:var(--accent);font-weight:600;font-size:var(--f-xs);white-space:nowrap}
.group{padding:9px var(--s4) 4px;font-size:var(--f-xs);font-weight:600;color:var(--ink2);border-top:1px solid var(--line);background:var(--sunken)}
/* drawer: one record's trace */
.scrim{position:fixed;left:0;top:0;right:0;bottom:0;background:rgba(10,13,20,.32);z-index:20}
.drawer{position:fixed;top:0;right:0;bottom:0;width:min(560px,100%);background:var(--surface);z-index:21;box-shadow:-12px 0 32px rgba(10,13,20,.18);display:flex;flex-direction:column}
.drawer[hidden],.scrim[hidden]{display:none}
@media (prefers-reduced-motion:no-preference){.drawer:not([hidden]){animation:slide .18s ease-out}@keyframes slide{from{transform:translateX(24px);opacity:0}to{transform:none;opacity:1}}}
.dr-head{display:flex;align-items:flex-start;gap:var(--s3);padding:var(--s4) var(--s5);border-bottom:1px solid var(--line)}
.dr-head .k{font-size:var(--f-xs);color:var(--ink3)}
.dr-head h3{font-size:var(--f-lg);line-height:1.35;margin-top:2px}
.dr-head .btn{margin-left:auto}
.dr-body{overflow-y:auto;overflow-x:hidden;padding:var(--s4) var(--s5) var(--s6);flex:1}
.dr-body h4{margin:var(--s5) 0 var(--s2);font-size:var(--f-sm)}
.dr-body h4:first-child{margin-top:0}
.path{font-family:var(--mono);color:var(--ink2)}
.kv{display:grid;grid-template-columns:110px minmax(0,1fr);gap:6px var(--s3);font-size:var(--f-sm);margin:0}
.kv dt{color:var(--ink3)}.kv dd{margin:0;min-width:0}
.jcard{border:1px solid var(--line);border-radius:var(--r2);padding:var(--s3);margin-bottom:var(--s2);font-size:var(--f-sm)}
.jcard-head{display:flex;gap:var(--s2);align-items:center;flex-wrap:wrap}
.jcard-head .when{margin-left:auto;font-size:var(--f-xs);color:var(--ink3)}
.jcard ul{margin:var(--s2) 0 0;padding-left:18px;color:var(--ink2)}
.jcard li{margin-bottom:4px;cursor:pointer}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:var(--s2)}
.chip{display:inline-flex;align-items:center;gap:4px;font-size:var(--f-xs);padding:2px 7px;border-radius:var(--r1);background:var(--sunken);color:var(--ink2);max-width:100%}
a.chip:hover{text-decoration:none;color:var(--accent)}
.ev{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:var(--s2);align-items:center;padding:8px 0;border-top:1px solid var(--line);font-size:var(--f-sm)}
.ev .note{color:var(--ink3);font-size:var(--f-xs)}
.inline{display:flex;gap:var(--s2);align-items:center;min-width:0;flex-wrap:wrap}
footer{padding:var(--s5) 0 var(--s7);font-size:var(--f-xs);color:var(--ink3)}
[hidden]{display:none!important}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important;scroll-behavior:auto!important}}
@media (max-width:1180px){
  .c-8{grid-column:span 7}.c-4{grid-column:span 5}
  .tl-it{grid-template-columns:minmax(0,220px) minmax(0,1fr) 72px}
  .need .btn .lbl,.agent .btn .lbl{display:none}
  .need .btn,.agent .btn{width:28px;padding:0;justify-content:center}}
@media (max-width:900px){
  .c-8,.c-4,.c-12,.stack>.card{grid-column:1/-1}
  .stack{display:contents}
  #needs-you{order:1}#done-when{order:2}#numbers{order:3}#agents{order:4}#where{order:5}#iterations{order:6}#records{order:7}
  .ask.clamp1{-webkit-line-clamp:3}}
@media (max-width:640px){
  .wrap{padding:0 var(--s4)}
  .ask{font-size:20px;line-height:26px}
  .stamp,.crumb{display:none}
  .seg-id{font-size:9px}
  .meter{gap:2px}
  .ln{grid-template-columns:28px minmax(0,1fr);padding:8px var(--s3)}
  .lmeta{grid-column:2;flex-direction:row;align-items:center;gap:var(--s2);text-align:left}
  .need-top{padding-left:var(--s3)}
  .kind{width:64px}
  .need-why{padding-left:var(--s3)}
  .need .btn .lbl,.agent .btn .lbl{display:none}
  .agent{padding:10px var(--s3)}
  .fact{padding:10px var(--s3)}
  .fact dd{font-size:18px}
  .tl{padding:0 var(--s3) var(--s2)}
  .tl-it{grid-template-columns:minmax(0,1fr) auto;row-gap:4px}
  .tl-it .track,.tl-it .axis,.tl-it .cost-chart,.tl-it .spent-band{grid-column:1/-1}
  .tl-it .spacer,.axis .first{display:none}
  .tl-it .tl-end,.tl-it .cost-cap{grid-row:1;grid-column:2}
  .thead{display:none}
  .trow{grid-template-columns:var(--cols-sm);padding:9px var(--s3)}
  .trow .x-sm{display:none}
  .panel-tools{padding:var(--s3)}
  .tabs{padding:0 var(--s1)}.tab{padding:8px 6px 10px}
  .dr-head,.dr-body{padding-left:var(--s4);padding-right:var(--s4)}
  .kv{grid-template-columns:90px minmax(0,1fr)}
  .where{grid-template-columns:72px minmax(0,1fr);padding:9px var(--s3)}}
@media print{.top,.btn,.skip,.more,.drawer,.scrim,.filter{display:none!important}
  :root{--bg:#fff;--surface:#fff;--shadow:none}.card{break-inside:avoid;border:1px solid #ccc}
  .c-8,.c-4{grid-column:1/-1}.stack{display:contents}.clamp1,.clamp2{-webkit-line-clamp:unset;display:block}
  .need-why{display:block}a{color:inherit}}
`;

// The client: plain script, drawn from the data block with text nodes only. No backtick in it; its one interpolation is
// the path pattern, from paths.ts. Every sentence and label it shows comes from the view: words.ts's PAGE and the
// rest of the vocabulary, through `words`; it writes no English of its own (a test holds it to that).
const JS = String.raw`
(function () {
"use strict";
var V = JSON.parse(document.getElementById("lk-data").textContent);
var doc = document, R = doc.documentElement, W = V.words, P = W.page;
var SVGNS = "http://www.w3.org/2000/svg";

// ---------- building blocks ----------
function add(el, kids) {
  (Array.isArray(kids) ? kids : [kids]).forEach(function (c) {
    if (c === undefined || c === null || c === false || c === "") return;
    if (Array.isArray(c)) add(el, c); else el.appendChild(typeof c === "string" || typeof c === "number" ? doc.createTextNode(T(c)) : c);
  });
}
function h(tag, attrs) {
  var el = doc.createElement(tag), kids = Array.prototype.slice.call(arguments, 2);
  if (attrs) for (var k in attrs) {
    var v = attrs[k];
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") el.className = v; else if (k === "on") { for (var ev in v) el.addEventListener(ev, v[ev]); }
    else el.setAttribute(k, v === true ? "" : T(v));
  }
  add(el, kids);
  return el;
}
function s(tag, attrs) {
  var el = doc.createElementNS(SVGNS, tag);
  for (var k in attrs || {}) el.setAttribute(k, attrs[k]);
  add(el, Array.prototype.slice.call(arguments, 2));
  return el;
}
function icon(name, cls) {
  var g = s("svg", { viewBox: "0 0 16 16", fill: "none", stroke: "currentColor", "stroke-width": 1.5, "aria-hidden": "true", "class": cls || "" });
  if (name === "copy") add(g, [s("rect", { x: 5.5, y: 5.5, width: 8, height: 8, rx: 1.5 }), s("path", { d: "M10.5 5.5v-2a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2" })]);
  else if (name === "check") add(g, s("path", { d: "M3 8.5l3 3 7-7", "stroke-width": 1.8 }));
  else if (name === "chev") add(g, s("path", { d: "M6 3.5l4.5 4.5L6 12.5", "stroke-width": 1.6 }));
  else if (name === "sun") add(g, [s("circle", { cx: 8, cy: 8, r: 3 }), s("path", { d: "M8 1.5v1.5M8 13v1.5M1.5 8H3M13 8h1.5M3.4 3.4l1 1M11.6 11.6l1 1M3.4 12.6l1-1M11.6 4.4l1-1" })]);
  else if (name === "moon") add(g, s("path", { d: "M13.5 9.5A5.5 5.5 0 0 1 6.5 2.5a5.5 5.5 0 1 0 7 7z" }));
  else add(g, [s("circle", { cx: 8, cy: 8, r: 5.5 }), s("path", { d: "M8 2.5a5.5 5.5 0 0 1 0 11z", fill: "currentColor" })]);
  return g;
}
function byId(xs) { var m = {}; xs.forEach(function (x) { m[x.id] = x; }); return m; }
// Record text in a sentence of the view is marked as theirs (said.ts): shown in quotes, never as the page's own words.
function T(x) { return String(x).replace(/\uE000/g, "\u201C").replace(/\uE001/g, "\u201D"); }
function cap(x) { x = String(x || ""); return x.charAt(0).toUpperCase() + x.slice(1); }
// A template of words.ts with its values put in: fill gives text; say gives nodes, so a value may be a link.
function say(t, o) {
  return String(t).split(/(\{\w+\})/).filter(Boolean).map(function (part) {
    var m = /^\{(\w+)\}$/.exec(part);
    return m && o && o[m[1]] !== undefined ? o[m[1]] : part;
  });
}
function fill(t, o) { return say(t, o).map(function (x) { return typeof x === "object" ? x.textContent : T(x); }).join(""); }
function plural(n, w, ws) { return n + " " + (n === 1 ? w : (ws || w + "s")); }
var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function when(at) { var d = new Date(at); return d.getUTCDate() + " " + MONTHS[d.getUTCMonth()] + " " + d.toISOString().slice(11, 16); }
function hhmm(t) { return new Date(t).toISOString().slice(11, 16); }
function usd(n) { return typeof n !== "number" || !isFinite(n) ? "—" : "$" + n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
function dur(ms) {
  var m = Math.round(ms / 60000);
  return m < 1 ? "<1m" : m < 60 ? m + "m" : m < 2880 ? Math.floor(m / 60) + "h" + (m % 60 ? m % 60 + "m" : "")
    : Math.floor(m / 1440) + "d" + (Math.floor(m % 1440 / 60) ? Math.floor(m % 1440 / 60) + "h" : "");
}
function took(ms) { return ms < 60000 ? Math.round(ms / 1000) + "s" : dur(ms); }
function tokens(n) { return n >= 1e6 ? (n / 1e6).toFixed(1) + "M" : n >= 1e3 ? Math.round(n / 1e3) + "k" : String(n); }
// A long token shortened in the middle; the whole of it is in the title and what Copy copies.
function mid(x, head, tail) { x = String(x); head = head || 7; tail = tail || 4; return x.length <= head + tail + 1 ? x : x.slice(0, head) + "…" + x.slice(-tail); }
function token(x, head, tail) { return h("span", { "class": "hash", title: x }, mid(x, head, tail)); }

var L = byId(V.lines), I = byId(V.iterations), J = byId(V.judgements), E = byId(V.evidence), D = byId(V.decisions), U = byId(V.usage), O = byId(V.outcome.versions);
var C = {}; V.iterations.forEach(function (i) { if (i.closed) C[i.closed.id] = i.id; });
var NEEDS = {}; V.needs.forEach(function (n) { if (n.path) NEEDS[n.path] = n; });
var AGENTS = {}; V.agents.forEach(function (a) { AGENTS[a.id] = a; });
var root = V.iterations[0];
var PATH = new RegExp(${JSON.stringify(PATH.source)});

// A link to a path: it opens that record's trace.
function link(p, label) { return h("a", { href: "#" + p, title: cap(W.path.word) + " " + p }, label || p); }
function named(x) { return PATH.test(x) || L[x] || O[x] ? link(x) : h("span", null, x); }
// A path with each segment its own link to its prefix (1.12.e20: 1, 1.12, 1.12.e20); the dots are not links.
function pathEl(p) {
  var segs = String(p).split("."), kids = [];
  segs.forEach(function (seg, k) { if (k) kids.push("."); kids.push(h("a", { href: "#" + segs.slice(0, k + 1).join(".") }, seg)); });
  return h("code", { "class": "path", "data-path": p, title: cap(W.path.word) + ": " + W.path.means }, kids);
}

// ---------- the words of a status ----------
// A judge's kind as the vocabulary's terms name it: check, model review, person review.
var TERM = {};
["check", "model", "person"].forEach(function (k) { TERM[k] = Object.keys(W.terms).filter(function (t) { return t === k || t === k + " review"; })[0] || k; });
// A judge as a person reads it: its name, and its kind where the name does not already say it ("tests check", "model review").
// A judge in plain text, named: "model review", "your review", "tests (check)".
function judgeText(j) {
  var term = TERM[j.judge.kind] || j.judge.kind;
  return j.judge.kind === "person" ? j.name : j.name === "review" ? term : j.name + " (" + term + ")";
}
function judgeLabel(j) {
  var term = TERM[j.judge.kind] || j.judge.kind;
  return j.judge.kind === "person" ? j.name : j.name === "review" ? term : [j.name + " ", h("span", { "class": "muted" }, term)];
}
function lineState(l) {
  return h("span", { "class": "state st-" + l.status, title: l.cause ? W.line[l.status].word + ": " + l.cause : null }, W.line[l.status].mark + " " + W.line[l.status].word);
}
function jWord(j) {
  return j.stale ? W.line.stale.word : j.status === "findings" ? plural(j.findings.length, "finding") : j.status === "unchecked" ? W.noVerdict : W.verified.clean.word;
}
function jSaid(j) { return jWord(j) + (j.cause ? ": " + j.cause : ""); }
function jState(j) {
  return h("span", { "class": "state st-" + (j.stale ? "stale" : j.status), title: j.cause ? W.line.stale.word + ": " + j.cause : null }, jWord(j));
}
function iterWord(i) {
  return i.closed && i.closed.as === "not-used" ? W.mark["not-used"].word : W.verified[i.status].word + (i.cause ? ": " + i.cause : "");
}
function notAccepted(j) { return j.unaccepted ? h("span", { "class": "label", title: W.terms.blueprint }, W.notAccepted) : null; }

// ---------- copy ----------
function copyBtn(text, label) {
  label = label || P.copy;
  var lbl = h("span", { "class": "lbl" }, label);
  var b = h("button", { "class": "btn", type: "button", title: text, "aria-label": fill(P.copyAria, { text: text }) }, icon("copy"), lbl);
  var show = function (word, ok) {
    b.classList.toggle("done", ok); lbl.textContent = word;
    setTimeout(function () { b.classList.remove("done"); lbl.textContent = label; }, 1400);
  };
  b.addEventListener("click", function (ev) {
    ev.preventDefault(); ev.stopPropagation();
    var fallback = function () {
      var t = h("textarea", { style: "position:fixed;opacity:0" }), ok = false;
      t.value = text; doc.body.appendChild(t); t.select();
      try { ok = doc.execCommand("copy"); } catch (e) { ok = false; }
      t.remove(); show(ok ? P.copied : P.copyFailed, ok);
    };
    if (navigator.clipboard) navigator.clipboard.writeText(text).then(function () { show(P.copied, true); }, fallback); else fallback();
  });
  return b;
}
// Text clamped to n lines that opens on a click.
function clamp(text, n, attrs) {
  var el = h("span", attrs || null, text);
  el.className = ((attrs && attrs["class"]) || "") + " clamp" + n;
  el.title = T(text);
  el.addEventListener("click", function (ev) { if (ev.target === el) { ev.preventDefault(); ev.stopPropagation(); el.classList.toggle("open"); relayout(); } });
  return el;
}
// A card's list: the first n, and "Show all (N)".
function more(all, n, draw) {
  var box = h("div"), open = false;
  function render() {
    box.textContent = "";
    add(box, draw(open ? all : all.slice(0, n)));
    if (all.length > n) add(box, h("div", { "class": "more" }, h("button", { type: "button", "aria-expanded": open ? "true" : "false",
      on: { click: function () { open = !open; render(); relayout(); } } }, open ? P.showFewer : fill(P.showAll, { n: all.length }))));
  }
  render();
  return box;
}
function card(id, title, count, sub, tools, body, cls) {
  return h("section", { "class": "card " + (cls || ""), id: id, "aria-labelledby": "h-" + id },
    h("div", { "class": "card-head" }, h("h2", { id: "h-" + id }, title), count !== null && count !== undefined ? count : null,
      tools ? h("div", { "class": "head-tools" }, tools) : null, sub ? h("p", { "class": "card-sub" }, sub) : null),
    body);
}
function filters(label, opts, current, pick) {
  return h("div", { "class": "filter", role: "group", "aria-label": label }, opts.map(function (o) {
    return h("button", { type: "button", "aria-pressed": o[0] === current ? "true" : "false", on: { click: function () { pick(o[0]); relayout(); } } }, o[1], h("b", null, String(o[2])));
  }));
}

// ---------- top bar ----------
var o = V.outcome, n = V.numbers;
var themeBtn = h("button", { "class": "btn btn-quiet", type: "button", "aria-label": P.theme.label });
var THEMES = ["system", "light", "dark"], theme = "system";
try { theme = localStorage.getItem("lk-theme") || "system"; } catch (e) {}
function applyTheme() {
  if (theme === "system") R.removeAttribute("data-theme"); else R.setAttribute("data-theme", theme);
  themeBtn.textContent = "";
  add(themeBtn, [icon(theme === "light" ? "sun" : theme === "dark" ? "moon" : "auto"), h("span", null, P.theme[theme])]);
  themeBtn.title = fill(P.theme.title, { theme: P.theme[theme] });
}
themeBtn.addEventListener("click", function () { theme = THEMES[(THEMES.indexOf(theme) + 1) % 3]; try { localStorage.setItem("lk-theme", theme); } catch (e) {} applyTheme(); });
applyTheme();
var top = h("header", { "class": "top" }, h("div", { "class": "wrap" },
  h("span", { "class": "brand" }, h("span", { "class": "brand-mark", "aria-hidden": "true" }, "↻"), P.brand),
  h("span", { "class": "crumb", title: o.item }, mid(o.item, 22, 4)),
  h("span", { "class": "top-right" }, n.time.to ? h("span", { "class": "stamp" }, fill(P.updated, { when: when(n.time.to) })) : null, themeBtn)));

// ---------- hero: is it done, what is being worked on, the time left, the ask, the lines at a glance ----------
var openIts = V.iterations.filter(function (i) { return i.used && !i.closed && i.id !== root.id; }).sort(function (a, b) { return Date.parse(b.at) - Date.parse(a.at); });
var asked = o.ask.split("\n"), first = asked.shift();
var hero = h("section", { "class": "hero", id: "outcome", "aria-labelledby": "ask" },
  h("div", { "class": "badges" },
    h("span", { "class": "badge " + (o.done ? "isdone" : "notdone") }, h("span", { "class": "dot" }), cap(o.done ? P.done : P.notDone)),
    h("a", { "class": "badge", href: "#" + o.version }, fill(P.outcome, { version: cap(o.name), approved: o.approved ? P.approved : P.notApproved })),
    n.eta ? h("a", { "class": "badge eta", href: "#numbers", title: P.etaTitle }, n.eta) : null,
    openIts.length ? h("a", { "class": "badge work", href: "#" + openIts[0].id, title: openIts[0].id + " " + openIts[0].title },
      fill(P.workingOn, { path: openIts[0].id, title: openIts[0].title })) : null),
  clamp(first, 1, { "class": "ask", id: "ask", role: "heading", "aria-level": "1" }),
  asked.join("").trim() ? clamp(asked.join("\n").trim(), 2, { "class": "askmore" }) : null,
  h("div", { "class": "meter", role: "list", "aria-label": P.meter }, V.lines.map(function (l) {
    return h("a", { "class": "seg " + l.status, role: "listitem", href: "#" + l.id, title: l.id + " " + W.line[l.status].word + (l.cause ? ": " + l.cause : "") + ": " + l.text },
      h("span", { "class": "seg-bar" }), h("span", { "class": "seg-id" }, l.id));
  })));

// ---------- Done when: every line, its words, its state, the judge that decided it ----------
// Each line is at most two text lines high, so all of them fit the first screen: its words take two, or one when it
// is out of date, and its cause the other.
var lineFilter = "all";
var doneWhen = h("section", { "class": "card", id: "done-when", "aria-labelledby": "h-done-when" });
function drawLines() {
  var count = function (st) { return V.lines.filter(function (l) { return l.status === st; }).length; };
  var opts = [["all", P.all, V.lines.length]].concat(["delivered", "stale", "not-yet", "findings"]
    .map(function (k) { return [k, cap(W.line[k].word), count(k)]; }).filter(function (x) { return x[2]; }));
  var shown = V.lines.filter(function (l) { return lineFilter === "all" || l.status === lineFilter; });
  var c = card("done-when", W.title.done, h("span", { "class": "count" }, n.outcome.label), null,
    opts.length > 2 ? filters(P.filterLines, opts, lineFilter, function (k) { lineFilter = k; drawLines(); }) : null,
    shown.length ? h("ul", { "class": "list" }, shown.map(function (l) {
      var j = J[l.by];
      return h("li", null, h("a", { "class": "ln", href: "#" + l.id },
        h("span", { "class": "lid" }, l.id),
        h("span", null, h("span", { "class": l.cause ? "clamp1" : "clamp2", title: l.text }, l.text),
          l.cause ? h("span", { "class": "cause clamp1", title: W.line.stale.word + ": " + l.cause }, W.line.stale.word + ": " + l.cause) : null),
        h("span", { "class": "lmeta" }, lineState(l), h("span", { "class": "judge" }, j ? fill(P.judgedBy, { judge: judgeText(j), when: when(j.at) }) : P.noJudgement))));
    })) : h("p", { "class": "empty" }, P.noLines));
  doneWhen.textContent = "";
  while (c.firstChild) doneWhen.appendChild(c.firstChild);
}
drawLines();

// ---------- Needs you: what only you can do, one line each, the command to copy, the why on demand ----------
function needsCard() {
  var list = more(V.needs, 5, function (xs) {
    return h("ul", { "class": "list" }, xs.map(function (x, k) {
      var li = h("li", { "class": "need" });
      var why = h("div", { "class": "need-why", id: "why-" + k },
        h("p", null, cap(x.why) + "."), x.command ? h("code", { "class": "cmd" }, x.command) : null,
        x.path ? h("div", { "class": "links" }, say(P.opens, { path: link(x.path) })) : null);
      var main = h("button", { "class": "need-main", type: "button", "aria-expanded": "false", "aria-controls": "why-" + k },
        h("span", { "class": "kind k-" + x.kind }, cap(W.needKind[x.kind])), h("span", { "class": "need-what", title: x.what }, x.what), icon("chev", "chev"));
      main.addEventListener("click", function () { var on = li.classList.toggle("open"); main.setAttribute("aria-expanded", on ? "true" : "false"); relayout(); });
      add(li, [h("div", { "class": "need-top" }, main, x.command ? copyBtn(x.command) : null), why]);
      return li;
    }));
  });
  return card("needs-you", V.needs.length ? W.title.needs : P.nothingNeeds, V.needs.length ? h("span", { "class": "count hot" }, String(V.needs.length)) : null,
    V.needs.length ? P.needsSub : P.nothingNeedsSub, null, V.needs.length ? list : null);
}

// ---------- the numbers ----------
function numbersCard() {
  var fact = function (label, value, sub, cls, ddcls) { return h("div", { "class": "fact " + (cls || "") }, h("dt", null, label), h("dd", { "class": ddcls || null }, value, sub ? h("span", { "class": "sub" }, sub) : null)); };
  return card("numbers", W.title.numbers, null, null, null, h("dl", { "class": "facts" },
    fact(P.timeLeft, o.done ? cap(P.done) : n.eta || P.noEta, n.eta ? P.etaSub : null, "want"),
    fact(P.cost, usd(n.cost.usd)),
    fact(P.time, dur(n.time.hours * 3600000)),
    fact(P.rework, cap(n.rework.label), null, null, "words")));
}

// ---------- Decided by agents: what was decided, who and when, the one command that overturns it ----------
function agentsCard() {
  var list = more(V.agents, 2, function (xs) {
    return xs.map(function (a) {
      return h("div", { "class": "agent" },
        clamp(a.what, 2, { "class": "what" }), a.why ? clamp(fill(P.why, { why: a.why }), 2, { "class": "why" }) : null,   // the agent's own words, quoted in the view
        h("div", { "class": "meta" }, fill(P.decidedBy, { by: a.by, when: when(a.at) }) + ", ", link(a.id),
          a.about && a.id.indexOf(a.about + ".") !== 0 ? [", ", say(P.about, { about: named(a.about) })] : null),
        h("div", { "class": "overturn" }, a.overturn ? copyBtn(a.overturn, P.overturn) : null, h("span", { "class": "does" }, cap(a.does) + ".")));
    });
  });
  return card("agents", W.agents, h("span", { "class": "count" }, String(V.agents.length)),
    V.agents.length ? P.agentsSub : P.noAgents, null, V.agents.length ? list : null);
}

// ---------- Where work is: the open iterations and the last one closed ----------
function whereCard() {
  var closed = V.iterations.filter(function (i) { return i.closed && i.closed.as === "done" && i.id !== root.id; }).sort(function (a, b) { return Date.parse(b.closed.at) - Date.parse(a.closed.at); })[0];
  var latest = function (i) { var js = i.judgements.map(function (x) { return J[x]; }).filter(Boolean); return js[js.length - 1]; };
  var item = function (w, i, sub) {
    return h("li", null, h("a", { "class": "where", href: "#" + i.id }, h("span", { "class": "w" }, w),
      h("span", null, h("span", { "class": "clamp1" }, h("b", null, i.id), " " + i.title), h("span", { "class": "sub clamp1" }, sub))));
  };
  var its = openIts.slice(0, 4).map(function (i) {
    var j = latest(i);
    return item(P.open, i, j ? fill(P.lastJudged, { status: cap(iterWord(i)), judge: judgeText(j), said: jSaid(j) }) : fill(P.notJudged, { status: cap(iterWord(i)) }));
  });
  if (closed) its.push(item(P.lastClosed, closed, fill(P.closedDone, { when: when(closed.closed.at), why: closed.closed.why || "" })));
  return card("where", W.title.where, null, openIts.length > 4 ? fill(P.moreOpen, { n: openIts.length - 4 }) : null, null,
    its.length ? h("ul", { "class": "list" }, its) : h("p", { "class": "empty" }, P.onlyRoot));
}

// ---------- Timeline: where the time went, iterations on a time axis, judgements as ticks, the cost above ----------
var t0 = n.time.from ? Date.parse(n.time.from) : Date.now(), t1 = n.time.to ? Date.parse(n.time.to) : t0;
if (t1 - t0 < 60000) t1 = t0 + 60000;
function pct(t) { return Math.max(0, Math.min(100, (t - t0) / (t1 - t0) * 100)); }
function happenedCard() {
  var its = V.iterations.filter(function (i) { return i.id !== root.id; }).sort(function (a, b) { return Date.parse(b.at) - Date.parse(a.at); });
  var nOk = V.judgements.filter(function (j) { return j.status === "clean"; }).length, nF = V.judgements.filter(function (j) { return j.status === "findings"; }).length;
  var pts = V.timeline.map(function (t) { return [pct(Date.parse(t.at)) * 10, t.costUsd]; });
  var max = n.cost.usd || 1, y = function (v) { return (56 - v / max * 52).toFixed(1); };
  var line = "M0," + y(0) + pts.map(function (p) { return " L" + p[0].toFixed(1) + "," + y(p[1]); }).join("");
  var area = line + " L" + (pts.length ? pts[pts.length - 1][0] : 1000).toFixed(1) + ",56 L0,56 Z";
  var step = (t1 - t0) > 36 * 3600000 ? 6 * 3600000 : (t1 - t0) > 6 * 3600000 ? 3 * 3600000 : 3600000, ticks = [];
  for (var t = Math.ceil(t0 / step) * step; t < t1; t += step) {
    if (pct(t) > 12 && pct(t) < 94) ticks.push(h("span", { style: "left:" + pct(t).toFixed(2) + "%" }, new Date(t).getUTCHours() === 0 ? when(new Date(t).toISOString()).slice(0, -6) : hhmm(t)));
  }
  var list = more(its, 8, function (xs) {
    return h("div", { "class": "tl" },
      h("div", { "class": "tl-it", style: "border-top:0" }, h("span", { "class": "spacer" }),
        h("div", { "class": "cost-chart", role: "img", "aria-label": fill(P.costRising, { usd: usd(n.cost.usd) }) },
          s("svg", { viewBox: "0 0 1000 56", preserveAspectRatio: "none", "aria-hidden": "true" }, s("path", { "class": "cost-area", d: area }), s("path", { "class": "cost-line", d: line, "vector-effect": "non-scaling-stroke" }))),
        h("span", { "class": "cost-cap" }, h("b", null, usd(n.cost.usd)), P.total)),
      h("div", { "class": "tl-it" }, h("span", { "class": "tl-label" }, h("span", { "class": "t" }, P.legendSpent)),
        h("div", { "class": "spent-band", role: "img", "aria-label": V.spent.said }, V.spent.blocks.map(function (b) {
          var a = pct(Date.parse(b.from)), z = pct(Date.parse(b.to));
          return h("span", { "class": "sp-" + b.kind, title: W.spent[b.kind], style: "left:" + a.toFixed(2) + "%;width:" + Math.max(0.2, z - a).toFixed(2) + "%" });
        })), h("span")),
      xs.map(function (i) {
        var end = i.closed ? Date.parse(i.closed.at) : t1, a = pct(Date.parse(i.at)), b = pct(Math.max(end, Date.parse(i.at)));
        var cls = i.closed && i.closed.as === "not-used" ? "not-used" : i.status;
        return h("a", { "class": "tl-it", href: "#" + i.id, title: i.id + " " + i.title },
          h("span", { "class": "tl-label" + (i.parents[0] !== root.id ? " alt" : "") }, h("span", { "class": "pid" }, i.id), h("span", { "class": "t" }, i.title)),
          h("span", { "class": "track" }, h("span", { "class": "bar " + cls, style: "left:" + a.toFixed(2) + "%;width:" + Math.max(0.4, b - a).toFixed(2) + "%" }),
            i.judgements.map(function (x) { var j = J[x]; return j ? h("span", { "class": "tick " + j.status, style: "left:" + pct(Date.parse(j.at)).toFixed(2) + "%" }) : null; })),
          h("span", { "class": "tl-end" }, i.closed ? (i.closed.as === "not-used" ? W.mark["not-used"].word : fill(P.doneAt, { time: hhmm(Date.parse(i.closed.at)) })) : h("span", { "class": "state st-" + i.status }, P.openNow)));
      }),
      h("div", { "class": "tl-it" }, h("span", { "class": "spacer" }), h("div", { "class": "axis" }, h("span", { "class": "first", style: "left:0" }, when(new Date(t0).toISOString())), ticks), h("span")));
  });
  return card("iterations", P.happened, null,
    fill(P.happenedSub, { iterations: plural(its.length, "iteration"), judgements: plural(V.judgements.length, "judgement"), sent: nF }),
    [h("div", { "class": "legend" }, h("span", null, h("i", { "class": "lg-bar" }), P.legendIteration),
      h("span", null, h("i", { "class": "lg-tick", style: "background:var(--ok)" }), fill(P.legendClean, { n: nOk })),
      h("span", null, h("i", { "class": "lg-tick", style: "background:var(--bad)" }), fill(P.legendFindings, { n: nF })),
      h("span", null, h("i", { "class": "lg-line" }), P.legendCost)),
    // Where the time went: each bucket's total, the band's colours (derive.ts spent, words.ts SPENT).
    h("div", { "class": "legend spent-legend" }, Object.keys(W.spent).filter(function (k) { return V.spent.totals[k] > 0; }).map(function (k) {
      return h("span", null, h("i", { "class": "lg-spent sp-" + k }), W.spent[k] + " " + dur(V.spent.totals[k]));
    }))],
    its.length ? list : h("p", { "class": "empty" }, P.noIterations), "c-12");
}

// ---------- Records: one tab each, compact tables ----------
function newest(a, b) { return Date.parse(b.at) - Date.parse(a.at); }
function trow(href, cols, sm, kids) {
  return h(href ? "a" : "div", { "class": "trow", href: href ? "#" + href : null, style: "--cols:" + cols + ";--cols-sm:" + sm }, kids);
}
var offBy = {}; V.offCourse.forEach(function (x) { (offBy[x.iteration] = offBy[x.iteration] || []).push(x); });
var offRows = Object.keys(offBy).reduce(function (acc, k) { return acc.concat(offBy[k].map(function (x, i) { return { x: x, first: i === 0, of: offBy[k].length }; })); }, []);
function offText(x) {
  var pre = x.iteration + " " + (I[x.iteration] ? I[x.iteration].title : "") + ": ";
  return x.text.indexOf(pre) === 0 ? x.text.slice(pre.length) : x.text;
}
var kinds = []; V.evidence.forEach(function (e) { if (kinds.indexOf(e.what) < 0) kinds.push(e.what); });
var T_ = P.tabs;
var TABS = [
  { key: "attention", label: T_.attention.label, rows: V.findings.map(function (f) { return { f: f }; }).concat(V.look.map(function (l) { return { look: l }; })),
    intro: T_.attention.intro, cols: "92px minmax(0,1fr) 92px", sm: "minmax(0,1fr)", head: T_.attention.head,
    row: function (r) {
      return r.f ? trow(null, this.cols, this.sm, [link(r.f.iteration), clamp(r.f.text, 2), h("span", { "class": "x-sm" }, link(r.f.judgement))])
        : trow(null, this.cols, this.sm, [h("span", { "class": "muted" }, W.title.look), clamp(r.look, 2), h("span", { "class": "x-sm" })]);
    } },
  { key: "verification", label: T_.verification.label, rows: V.judgements.slice().sort(newest), intro: T_.verification.intro,
    filters: [["all", P.all], ["findings", T_.verification.findings], ["clean", cap(W.verified.clean.word)], ["unchecked", cap(W.noVerdict)], ["stale", cap(W.line.stale.word)], ["unaccepted", cap(W.notAccepted)]],
    match: function (j, f) { return f === "all" || (f === "stale" ? j.stale : f === "unaccepted" ? j.unaccepted : j.status === f); },
    cols: "76px minmax(0,1.1fr) 112px minmax(0,2.4fr) 92px", sm: "64px minmax(0,1fr) auto", head: T_.verification.head,
    row: function (j) {
      return trow(j.id, this.cols, this.sm, [h("span", { "class": "p" }, j.id), h("span", null, judgeLabel(j), " ", notAccepted(j)), h("span", null, jState(j)),
        h("span", { "class": "x-sm clamp2" }, j.findings.length ? j.findings[0] : j.lines.length ? j.lines.map(function (x) { return x.id + " " + W.line[x.says === "contradicted" ? "findings" : x.says].word; }).join(", ") : h("span", { "class": "muted" }, P.noFindings)),
        h("span", { "class": "x-sm muted" }, when(j.at))]);
    } },
  { key: "evidence", label: T_.evidence.label, rows: V.evidence.slice().sort(newest), intro: T_.evidence.intro,
    filters: [["all", P.all]].concat(kinds.map(function (k) { return [k, cap(k)]; })), match: function (e, f) { return f === "all" || e.what === f; },
    cols: "84px 64px minmax(0,1.3fr) 112px minmax(0,2fr) 92px", sm: "72px minmax(0,1fr) auto", head: T_.evidence.head,
    row: function (e) {
      return trow(e.id, this.cols, this.sm, [h("span", { "class": "p" }, e.id), h("span", { "class": "x-sm muted" }, e.what),
        h("span", { "class": "clamp1", title: e.address }, e.what === "tree" ? P.workingTree : mid(e.address, 16, 14)),
        token(e.hash), h("span", { "class": "x-sm clamp1 muted" }, e.note || ""), h("span", { "class": "x-sm muted" }, when(e.at))]);
    } },
  { key: "decisions", label: T_.decisions.label, rows: V.decisions.slice().sort(newest), intro: T_.decisions.intro,
    filters: [["all", P.all], ["needs", W.title.needs], ["agents", W.agents]], match: function (d, f) { return f === "all" || (f === "needs" ? !!NEEDS[d.id] : !!AGENTS[d.id]); },
    cols: "100px minmax(0,3fr) 120px 92px", sm: "84px minmax(0,1fr)", head: T_.decisions.head,
    row: function (d) {
      return trow(d.id, this.cols, this.sm, [h("span", { "class": "p" }, d.id), clamp(cap(d.what), 2),
        h("span", { "class": "x-sm" }, NEEDS[d.id] ? h("span", { "class": "flag" }, W.title.needs) : h("span", { "class": "muted" }, d.by.kind + ": " + d.by.name)), h("span", { "class": "x-sm muted" }, when(d.at))]);
    } },
  { key: "off-course", label: T_.offCourse.label, rows: offRows, intro: T_.offCourse.intro, cols: "minmax(0,1fr)", sm: "minmax(0,1fr)",
    row: function (r) {
      var x = r.x, u = x.unasked;
      return [r.first ? h("div", { "class": "group" }, link(x.iteration), " " + (I[x.iteration] ? I[x.iteration].title : ""), h("span", { "class": "muted" }, " (" + r.of + ")")) : null,
        trow(null, this.cols, this.sm, u ? h("span", null, clamp(cap(u.what), 2), h("span", { "class": "muted" }, cap(u.found) + " ", link(u.judgement))) : clamp(offText(x), 2))];
    } },
  { key: "cost", label: T_.cost.label, rows: V.usage.slice().sort(newest), intro: T_.cost.intro,
    filters: [["all", P.all], ["removed", cap(P.removed)]], match: function (u, f) { return f === "all" || u.withdrawn || !!u.corrects; },
    cols: "76px minmax(0,1fr) 100px 110px 92px", sm: "64px minmax(0,1fr) auto", head: T_.cost.head, nums: [2, 3],
    row: function (u) {
      return trow(u.id, this.cols, this.sm, [h("span", { "class": "p" }, u.id), h("span", null, u.by.name + " ", u.withdrawn ? h("span", { "class": "state st-not-used" }, P.removed) : u.corrects ? h("span", { "class": "muted" }, fill(P.removes, { path: u.corrects })) : null),
        h("span", { "class": "x-sm num muted" }, tokens(u.tokens)), h("span", { "class": "num" }, u.withdrawn ? h("s", { "class": "muted" }, usd(u.costUsd)) : usd(u.costUsd)), h("span", { "class": "x-sm muted" }, when(u.at))]);
    } }];
var TAB = {}; TABS.forEach(function (t) { TAB[t.key] = t; t.f = "all"; t.all = false; });
var tab = V.findings.length || V.look.length ? "attention" : "verification";
var records = h("section", { "class": "card c-12", id: "records", "aria-labelledby": "h-records" });
function drawRecords() {
  var T = TAB[tab], rows = T.rows.filter(function (r) { return !T.match || T.match(r, T.f); }), shown = T.all ? rows : rows.slice(0, 8);
  records.textContent = "";
  add(records, [h("div", { "class": "card-head", style: "padding-bottom:4px" }, h("h2", { id: "h-records" }, P.records)),
    h("div", { "class": "tabs", role: "tablist", "aria-labelledby": "h-records" }, TABS.map(function (t) {
      return h("button", { "class": "tab", type: "button", role: "tab", "aria-selected": t.key === tab ? "true" : "false", "data-tab": t.key,
        on: { click: function () { selectTab(t.key); records.querySelector("[data-tab=" + t.key + "]").focus(); } } }, t.label, h("span", { "class": "count" }, String(t.rows.length)));
    })),
    h("div", { role: "tabpanel" },
      h("div", { "class": "panel-tools", id: tab }, h("p", null, T.intro),
        T.filters ? filters(P.filter, T.filters.map(function (f) { return [f[0], f[1], T.rows.filter(function (r) { return T.match(r, f[0]); }).length]; }), T.f,
          function (k) { T.f = k; T.all = false; drawRecords(); }) : null),
      T.head && shown.length ? h("div", { "class": "thead", style: "--cols:" + T.cols }, T.head.map(function (x, k) { return h("span", { "class": T.nums && T.nums.indexOf(k) >= 0 ? "num" : null }, x); })) : null,
      shown.length ? shown.map(function (r) { return T.row(r); }) : h("p", { "class": "empty" }, P.nothingHere)),
    rows.length > 8 ? h("div", { "class": "more" }, h("button", { type: "button", on: { click: function () { T.all = !T.all; drawRecords(); } } }, T.all ? P.showFewer : fill(P.showAll, { n: rows.length }))) : null]);
}
function selectTab(k) { tab = k; drawRecords(); }
drawRecords();

// ---------- the trace: one record in the side panel ----------
var K = P.kv, X = P.trace;
function kv(pairs) {
  return h("dl", { "class": "kv" }, pairs.filter(function (p) { return p[1] !== undefined && p[1] !== null && p[1] !== "" && !(Array.isArray(p[1]) && !p[1].length); })
    .map(function (p) { return [h("dt", null, p[0]), h("dd", null, p[1])]; }));
}
function sep(xs) { return xs.reduce(function (acc, x, k) { return acc.concat(k ? [", ", link(x)] : [link(x)]); }, []); }
function evItem(e) {
  return h("div", { "class": "ev" }, h("div", { style: "min-width:0" },
    h("div", { "class": "inline" }, link(e.id), h("span", { "class": "muted" }, e.what), token(e.hash)),
    h("div", { "class": "note clamp1" }, e.what === "tree" ? e.note || P.workingTree : e.note || e.address)), e.copyable ? copyBtn(e.hash) : null);
}
function jCard(j, line) {
  var says = line ? j.lines.filter(function (x) { return x.id === line; })[0] : null;
  return h("div", { "class": "jcard" },
    h("div", { "class": "jcard-head" }, link(j.id), h("b", null, judgeLabel(j)), jState(j),
      says ? h("span", { "class": "chip" }, fill(X.says, { line: line, word: W.line[says.says === "contradicted" ? "findings" : says.says].word })) : null,
      notAccepted(j), j.counted ? null : h("span", { "class": "label" }, X.history),
      h("span", { "class": "when" }, [when(j.at), j.ms ? took(j.ms) : null, j.costUsd ? usd(j.costUsd) : null].filter(Boolean).join(", "))),
    j.cause ? h("div", { "class": "cause" }, W.line.stale.word + ": " + j.cause) : null,
    j.findings.length ? h("ul", null, j.findings.map(function (f) { return h("li", null, clamp(f, 2)); })) : null,
    j.evidence.length ? h("div", { "class": "chips" }, j.evidence.map(function (x) { var e = E[x]; return h("a", { "class": "chip", href: "#" + x, title: e ? e.address : x }, x + (e ? " " + e.what : "")); })) : null);
}
function answer(p) {
  var x = NEEDS[p], a = AGENTS[p];
  return [x ? [h("h4", null, W.title.needs), h("p", { style: "margin:0 0 8px" }, cap(x.what) + ". " + cap(x.why) + "."), x.command ? h("div", { "class": "inline" }, h("code", { "class": "cmd", style: "flex:1" }, x.command), copyBtn(x.command)) : null] : null,
    a ? [h("h4", null, W.agents), h("p", { style: "margin:0 0 8px" }, cap(a.does) + "."), a.overturn ? h("div", { "class": "inline" }, h("code", { "class": "cmd", style: "flex:1" }, a.overturn), copyBtn(a.overturn, P.overturn)) : null] : null];
}
// Lines written, by file: a file written in several sessions is one entry, its lines added up.
function byFile(ranges) {
  var m = {}, order = [];
  ranges.forEach(function (r) { if (!(r.file in m)) { m[r.file] = 0; order.push(r.file); } m[r.file] += r.count; });
  return order.map(function (f) { return [f, m[f]]; });
}
var VIEW = {
  line: function (l) {
    var js = l.judgements.map(function (x) { return J[x]; }).filter(Boolean).reverse(), seen = {};
    var evs = []; js.forEach(function (j) { j.evidence.forEach(function (x) { if (!seen[x] && E[x] && E[x].what !== "tree") { seen[x] = 1; evs.push(E[x]); } }); });
    var by = J[l.by];
    return { kind: cap(W.kind.line), title: l.text, body: [kv([[K.state, [lineState(l), l.cause ? h("span", { "class": "cause" }, l.cause) : null]],
        [K.decidedBy, by ? say(X.inIteration, { judge: by.name, path: link(by.id), when: when(by.at) }) : P.noJudgement]]),
      answer(l.id),
      h("h4", null, fill(X.onLine, { n: js.length })), js.length ? js.map(function (j) { return jCard(j, l.id); }) : h("p", { "class": "muted" }, X.lineNoneYet),
      evs.length ? [h("h4", null, fill(X.seen, { n: evs.length })), evs.map(evItem)] : null] };
  },
  iteration: function (i) {
    var js = i.judgements.map(function (x) { return J[x]; }).filter(Boolean).reverse(), es = i.evidence.map(function (x) { return E[x]; }).filter(Boolean).reverse();
    return { kind: i.id === root.id ? P.kinds.root : cap(W.kind.iteration), title: i.title, body: [kv([
        [K.status, h("span", { "class": "state st-" + (i.closed && i.closed.as === "not-used" ? "not-used" : i.status) }, iterWord(i))],
        [K.opened, fill(X.openedBy, { when: when(i.at), who: i.by.name })],
        [K.closed, i.closed ? say(X.closedAs, { when: when(i.closed.at), as: i.closed.as === "done" ? P.done : W.mark["not-used"].word, path: link(i.closed.id) }) : P.openNow],
        [K.why, i.closed && i.closed.why ? i.closed.why : ""], [K.partOf, sep(i.parents)], [K.parts, sep(i.children)],
        [K.alternatives, sep(i.alternatives.concat(i.alternativeTo ? [i.alternativeTo] : []))]]),
      answer(i.id),
      h("h4", null, fill(X.judgements, { n: js.length })), js.length ? js.slice(0, 12).map(function (j) { return jCard(j); }) : h("p", { "class": "muted" }, X.noneYet),
      js.length > 12 ? h("p", { "class": "muted" }, fill(X.older, { n: js.length - 12 })) : null,
      h("h4", null, fill(X.evidence, { n: es.length })), es.length ? es.slice(0, 12).map(evItem) : h("p", { "class": "muted" }, X.noneYet),
      es.length > 12 ? h("p", { "class": "muted" }, fill(X.older, { n: es.length - 12 })) : null] };
  },
  judgement: function (j) {
    return { kind: cap(W.kind.judgement), title: j.name + ": " + jSaid(j), body: [kv([[K.judge, judgeLabel(j)],
        [K.result, [jState(j), " ", notAccepted(j), j.cause ? h("span", { "class": "cause" }, j.cause) : null]],
        [K.iteration, [link(j.iteration), " " + (I[j.iteration] ? I[j.iteration].title : "")]], [K.when, when(j.at)], [K.took, j.ms ? took(j.ms) : ""],
        [K.cost, j.costUsd ? usd(j.costUsd) : ""], [K.startedBy, j.startedBy || ""], [K.moving, j.unpinned || ""],
        [K.says, j.lines.map(function (x, k) { return [k ? ", " : "", link(x.id), " " + W.line[x.says === "contradicted" ? "findings" : x.says].word]; })]]),
      answer(j.id),
      j.findings.length ? [h("h4", null, fill(X.findings, { n: j.findings.length })), h("div", { "class": "jcard" }, h("ul", { style: "margin:0" }, j.findings.map(function (f) { return h("li", null, f); })))] : null,
      j.extras.length ? [h("h4", null, fill(X.unasked, { n: j.extras.length })), h("div", { "class": "jcard" }, h("ul", { style: "margin:0" }, j.extras.map(function (f) { return h("li", null, f); })))] : null,
      h("h4", null, fill(X.judged, { n: j.evidence.length })), j.evidence.map(function (x) { return E[x] ? evItem(E[x]) : h("p", { "class": "muted" }, fill(X.unreadable, { path: x })); })] };
  },
  evidence: function (e) {
    var p = e.provenance, by = V.judgements.filter(function (j) { return j.evidence.indexOf(e.id) >= 0; });
    var prov = !p || p === "unchecked" ? "" : p.ranges ? p.source + ": " + fill(X.linesBy, { agent: plural(p.ranges.reduce(function (a, r) { return a + r.count; }, 0), "line"), people: plural(p.humans, "person", "people") }) : p.source + ": " + p.note;
    return { kind: cap(W.kind.evidence), title: e.note || (e.what === "tree" ? P.workingTree : e.address),
      body: [kv([[K.kind, e.what], [K.address, h("span", { title: e.address }, e.what === "tree" ? P.workingTree : e.address)],
        [K.version, h("span", { "class": "inline" }, token(e.hash), e.copyable ? copyBtn(e.hash) : null)], [K.iteration, [link(e.iteration), " " + (I[e.iteration] ? I[e.iteration].title : "")]],
        [K.added, fill(X.openedBy, { when: when(e.at), who: e.by.name })], [K.note, e.note || ""],
        [K.wrote, e.author === "conflict" ? X.authorConflict : e.author === "none" ? "" : e.author], [K.provenance, prov], [K.moving, e.unpinned ? X.movingWhy : ""]]),
      p && p.ranges && p.ranges.length ? [h("h4", null, X.byFile), byFile(p.ranges).map(function (r) { return h("div", { "class": "ev" }, h("span", { "class": "clamp1", title: r[0] }, r[0]), h("span", { "class": "muted" }, plural(r[1], "line"))); })] : null,
      h("h4", null, fill(X.judgedBy, { n: by.length })), by.length ? by.map(function (j) { return jCard(j); }) : h("p", { "class": "muted" }, X.unseen)] };
  },
  decision: function (d) {
    return { kind: cap(W.kind.decision), title: cap(d.what), body: [kv([[K.why, d.why ? cap(d.why) : X.noneGiven], [K.partOf, named(d.about)], [K.decidedBy, d.by.kind + ": " + d.by.name + ", " + when(d.at)], [K.parts, sep(d.links)]]), answer(d.id)] };
  },
  usage: function (u) {
    var w = V.withdrawals.filter(function (x) { return x.corrects === u.id; })[0];
    return { kind: cap(W.kind.usage), title: usd(u.costUsd) + ", " + u.by.name, body: [kv([[K.tokens, u.tokens ? tokens(u.tokens) : ""], [K.when, when(u.at)],
      [K.removedBy, w ? say(X.takenBack, { path: link(w.id), why: w.why }) : ""], [K.removes, u.corrects ? [link(u.corrects), u.why ? ": " + u.why : ""] : ""]]), answer(u.id)] };
  },
  version: function (v) {
    return { kind: cap(W.kind.outcome), title: o.ask, body: [kv([[K.approved, v.approved ? X.yes : X.notYet], [K.written, fill(X.openedBy, { when: when(v.at), who: v.by.name })], [K.why, v.why ? cap(v.why) : ""]]),
      answer(v.id),
      h("h4", null, X.versions), o.versions.map(function (x) { return h("div", { "class": "ev" }, h("span", null, link(x.id), h("span", { "class": "muted" }, " " + when(x.at))),
        h("span", { "class": "state " + (x.approved ? "st-clean" : "st-not-yet") }, x.approved ? P.approved : P.notApproved)); })] };
  }
};
var drawer = h("aside", { "class": "drawer", id: "drawer", role: "dialog", "aria-modal": "true", "aria-labelledby": "dr-title", hidden: true });
var scrim = h("div", { "class": "scrim", hidden: true });
var drKind = h("div", { "class": "k" }), drTitle = h("h3", { id: "dr-title" }), drBody = h("div", { "class": "dr-body" });
var drClose = h("button", { "class": "btn", type: "button" }, P.close);
add(drawer, [h("div", { "class": "dr-head" }, h("div", { style: "min-width:0" }, drKind, drTitle), drClose), drBody]);
var lastFocus = null;
// What a path opens: the record it names, drawn in the side panel on an element whose id is that path.
function view(p) {
  if (L[p]) return VIEW.line(L[p]);
  if (I[p]) return VIEW.iteration(I[p]);
  if (C[p]) { var v = VIEW.iteration(I[C[p]]); v.kind = P.kinds.close; return v; }
  if (J[p]) return VIEW.judgement(J[p]);
  if (E[p]) return VIEW.evidence(E[p]);
  if (D[p]) return VIEW.decision(D[p]);
  if (U[p]) return VIEW.usage(U[p]);
  if (O[p]) return VIEW.version(O[p]);
  return null;
}
function openPath(p) {
  var v = view(p);
  if (!v) return false;
  drKind.textContent = ""; add(drKind, [v.kind + " ", pathEl(p)]);
  drTitle.textContent = T(v.title);
  drBody.textContent = "";
  var at = h("div", { id: p }, v.body);
  add(drBody, at); drBody.scrollTop = 0;
  if (drawer.hidden) lastFocus = doc.activeElement;
  drawer.hidden = false; scrim.hidden = false; doc.body.style.overflow = "hidden";
  drClose.focus({ preventScroll: true });
  at.scrollIntoView({ block: "start" });
  return true;
}
function closeDrawer(clear) {
  if (drawer.hidden) return;
  drawer.hidden = true; scrim.hidden = true; doc.body.style.overflow = "";
  if (clear && location.hash) history.replaceState(null, "", location.pathname + location.search);
  if (lastFocus && lastFocus.focus) lastFocus.focus({ preventScroll: true });
}
drClose.addEventListener("click", function () { closeDrawer(true); });
scrim.addEventListener("click", function () { closeDrawer(true); });
doc.addEventListener("keydown", function (e) { if (e.key === "Escape" && !drawer.hidden) closeDrawer(true); });

// ---------- page ----------
var agents = agentsCard(), right = h("div", { "class": "c-4 stack" }, needsCard(), numbersCard(), agents);
var left = h("div", { "class": "c-8 stack" }, doneWhen, whereCard());
var app = doc.getElementById("app");
app.textContent = "";
add(app, [h("a", { "class": "skip", href: "#done-when" }, P.skip), top,
  h("div", { "class": "wrap" }, hero, h("main", { "class": "grid", id: "main" }, left, right, happenedCard(), records),
    h("footer", null, say(P.footer, { path: link(V.lines.length ? V.lines[0].id : o.version) }), " " + cap(W.path.word) + ": " + W.path.means + ".")),
  scrim, drawer]);

// A link into the page opens what it names: a section of the page (the status line's #done-when, #needs-you, #numbers,
// #attention, #verification), a tab of Records, or any path, in the side panel. A path that names nothing opens the
// nearest prefix that does. Links are followed at once, the same one twice too.
var SECTIONS = { outcome: 1, "done-when": 1, "needs-you": 1, numbers: 1, agents: 1, where: 1, iterations: 1, records: 1 };
function follow() {
  var want = decodeURIComponent(location.hash.slice(1));
  if (!want) { closeDrawer(false); return; }
  if (TAB[want]) { closeDrawer(false); selectTab(want); doc.getElementById(want).scrollIntoView({ block: "start" }); return; }
  if (SECTIONS[want]) { closeDrawer(false); var el = doc.getElementById(want); if (el) el.scrollIntoView({ block: "start" }); return; }
  for (var p = want; p; p = p.lastIndexOf(".") > 0 ? p.slice(0, p.lastIndexOf(".")) : "") if (openPath(p)) return;
}
doc.addEventListener("click", function (ev) {
  var a = ev.target.closest ? ev.target.closest("a[href^='#']") : null;
  if (!a || ev.defaultPrevented || ev.metaKey || ev.ctrlKey || ev.shiftKey) return;
  var to = a.getAttribute("href");
  if (to.length < 2) return;
  ev.preventDefault();
  if (location.hash !== to) history.pushState(null, "", to);
  follow();
});
addEventListener("hashchange", follow);
addEventListener("popstate", follow);
// No empty column: Decided by agents goes under whichever column is shorter without it (two columns only), again
// whenever a card opens or closes something.
function balance() {
  if (!left || getComputedStyle(left).display === "contents") return;
  agents.remove();
  var end = function (col) { return col.lastElementChild.getBoundingClientRect().bottom; };   // a column stretches to its row: its last card ends where its content does
  (end(left) < end(right) ? left : right).appendChild(agents);
}
function relayout() { if (agents && agents.parentNode) balance(); }
balance();
var resized;
addEventListener("resize", function () { cancelAnimationFrame(resized); resized = requestAnimationFrame(balance); });
follow();
})();
`;

/** The report page: one self-contained file, drawn in the browser from the view embedded in it. */
export function reportPage(view: View): string {
  const title = `${tidy(raw(lines(view.outcome.ask)[0]!)).slice(0, 120)}: loopkit report`;
  return ["<!doctype html>", '<html lang="en">', "<head>", '<meta charset="utf-8">',
    '<meta name="viewport" content="width=device-width, initial-scale=1">', '<meta name="color-scheme" content="light dark">',
    `<title>${esc(title)}</title>`, `<style>${CSS}</style>`, "</head>", "<body>",
    `<div id="app"><noscript><p style="padding:24px">${esc(view.words.page.noscript)}</p></noscript></div>`,
    `<script type="application/json" id="lk-data">${data(view)}</script>`,
    `<script>${JS}</script>`, "</body>", "</html>", ""].join("\n");
}
