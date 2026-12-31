import "./style.css";
import { TOOLS, TOOL, GROUPS, KINDS, NEXT, kindOf } from "./tools.js";
import * as dev from "./device.js";
import { Editor, signatures } from "./editor.js";
import { scene, DOING, SECONDS } from "./scenes.js";
import { h, put, svg, ask, sheet, closeSheet, sheetOpen, pickColor } from "./dom.js";

const app = document.getElementById("app");
// ---------------------------------------------------------------- engine
let worker, calls = new Map(), callId = 0, onStep = () => {};
function boot() {
  worker = new Worker(new URL("./engine.js", import.meta.url), { type: "module" });
  worker.onmessage = ({ data: r }) => {
    if (r.ask) return worker.postMessage({ answer: r.ask, data: dev.decode(r.data) });
    if (r.progress != null) return onStep(r.progress, r.text);
    const c = calls.get(r.id); calls.delete(r.id); if (!c) return; if (r.fail) c.no(r.fail); else c.ok(r.ok);
  };
  worker.onerror = e => { console.error(e.message); for (const c of calls.values()) c.no({ code: "error", title: "PDFMitra stopped working on this file", help: "It may be too big for this phone. Try fewer pages, or the laptop app." }); calls.clear(); };
}
export const call = (op, arg) => new Promise((ok, no) => { calls.set(++callId, { ok, no }); worker.postMessage({ id: callId, op, arg }); });
const stopEngine = () => { worker.terminate(); calls.clear(); boot(); };
const slim = f => ({ id: f.id, name: f.name, data: f.data, password: f.password, corners: f.corners });
const jpg = d => URL.createObjectURL(new Blob([d], { type: "image/jpeg" }));

// ---------------------------------------------------------------- state
let S = { at: "home", group: null, find: "", tool: null, files: [], opts: {}, waiting: [] }, fileId = 0, homeTop = 0;
const defaults = t => Object.fromEntries(t.opts.map(o => [o.key, o.def]));
const mem = { get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } }, set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} } };

const ICON = { back: "M15 5l-7 7 7 7", del: "M6 6l12 12M18 6L6 18", up: "M12 19V6M6 11l6-6 6 6", down: "M12 5v13M6 13l6 6 6-6" };
const ic = (name, label, fn, more = {}) => h("button", { class: "icon", "aria-label": label, onclick: fn, ...more }, svg(ICON[name]));
const still = matchMedia("(prefers-reduced-motion: reduce)");
function film(id, loop = true) {                              // plays the little film of one tool for as long as it is on the page
  const box = h("div", { class: "film", "aria-hidden": "true" }), t0 = performance.now(); let seen = false, last = 0;
  const paint = t => { box.innerHTML = `<svg viewBox="0 0 320 200">${scene(id, t)}</svg>`; }; paint(still.matches ? (loop ? .8 : .99) : 0); if (still.matches) return box;
  const tick = now => { if (seen && !box.isConnected) return; seen ||= box.isConnected; const v = (now - t0) / SECONDS / 1000; if (now - last > 30) { last = now; paint(loop ? v % 1 : Math.min(v, .99)); } if (loop || v < 1) requestAnimationFrame(tick); };
  requestAnimationFrame(tick); return box;
}
const wait = ms => new Promise(ok => setTimeout(ok, ms));
const art = (id, cls = "") => h("img", { src: `./art/${id}.svg`, alt: "", class: cls });

// ---------------------------------------------------------------- home
function home() {
  S = { at: "home", group: S.group, find: "", tool: null, files: [], opts: {}, waiting: S.waiting };
  const cards = h("div"), pills = h("div", { class: "pills", role: "group", "aria-label": "Kinds of tool" });
  const box = h("input", { type: "search", placeholder: "Find a tool, such as merge or sign", "aria-label": "Find a tool", enterkeyhint: "search", oninput() { S.find = box.value; if (S.find) S.group = null; list(); } });
  function list() {
    const q = S.find.toLowerCase().split(/\s+/).filter(Boolean), kind = S.waiting[0]?.kind;
    const ok = t => (!kind || (t.kind === kind && !(S.waiting.length > 1 && (t.one || t.max < S.waiting.length)))) && (q.length ? q.every(w => `${t.name} ${t.blurb} ${t.id}`.toLowerCase().includes(w)) : !S.group || t.group === S.group);
    put(pills, [[null, "All tools"], ...GROUPS].map(([id, name]) => h("button", { "aria-pressed": S.group === id, onclick() { S.group = id; S.find = box.value = ""; list(); } }, name)));
    const shown = GROUPS.map(([id, name]) => [name, TOOLS.filter(t => t.group === id && ok(t))]).filter(g => g[1].length);
    put(cards, shown.length ? shown.map(([name, ts]) => h("section", { class: "group" }, h("h2", {}, name), h("div", { class: "cards" }, ts.map(t => h("button", { class: "card", onclick: () => openTool(t) }, art(t.id), h("strong", {}, t.name), h("span", {}, t.blurb)))))) : h("p", { class: "group soft" }, "No tool has that name. Try a shorter word."));
  }
  const page = h("div", { class: "scroll" },
    h("header", { class: "hero" }, h("b", {}, "PDFMitra"), h("h1", {}, "Your friend for every PDF job"), h("p", {}, "Works without internet. Your files stay on this phone."), art("mitra"), box),
    S.waiting.length ? h("div", { class: "body", style: "padding-bottom:0" }, h("div", { class: "note row" }, h("span", { style: "flex:1" }, h("strong", {}, S.waiting.length > 1 ? `${S.waiting.length} files are ready` : S.waiting[0].name), "Choose what to do."), h("button", { onclick() { S.waiting = []; home(); } }, "Clear"))) : null,
    pills, cards);
  list(); put(app, page); page.scrollTop = S.waiting.length ? 0 : homeTop; page.onscroll = () => { homeTop = page.scrollTop; };
}

// ---------------------------------------------------------------- one tool
function openTool(t, files = null) {
  const saved = mem.get("opts:" + t.id, {}); delete saved.image;
  S = { at: "tool", group: S.group, find: "", tool: t, files: [], opts: { ...defaults(t), ...(t.id === "protect" ? {} : saved) }, waiting: [], start: files || S.waiting, steps: [], picked: new Set(), turns: {}, order: null, sel: null, items: [] };
  if (t.id === "workflow") S.steps = mem.get("steps", []).filter(s => TOOL[s.id]);
  const start = S.start; S.start = null; draw(); if (start.length) addFiles(start);
}
const top = (title, icon) => h("header", { class: "bar" }, ic("back", "Back", goBack), icon ? art(icon) : null, h("h1", {}, title));
const plural = t => { const n = KINDS[t.kind].name; return t.one ? `Choose ${/^[aeiou]/i.test(n) ? "an" : "a"} ${n}` : `Choose ${n}s`; };

function picker(t, camera) {
  const i = h("input", { type: "file", accept: camera ? "image/*" : KINDS[t.kind].accept, hidden: true }); if (camera) i.setAttribute("capture", "environment"); else if (!t.one) i.multiple = true;
  i.onchange = async () => { const fs = []; for (const f of i.files) fs.push({ name: camera ? `Photo ${S.files.length + 1}.jpg` : f.name, type: f.type, data: new Uint8Array(await f.arrayBuffer()) }); i.remove(); addFiles(fs); };
  document.body.append(i); i.click();
}
async function addFiles(list) {
  const t = S.tool, wrong = [], room = t.one ? 1 : t.max || 99; if (t.one) { S.files = []; Object.assign(S, { picked: new Set(), turns: {}, order: null, sel: null, items: [] }); }
  for (const f of list) {
    const kind = kindOf(f.name, f.type);
    if (kind !== t.kind) { wrong.push(f.name); continue; }
    if (S.files.length < room) S.files.push({ id: ++fileId, name: f.name, data: f.data, kind, password: f.password });
  }
  draw();
  if (wrong.length) ask("This tool can't use that file", `“${wrong[0]}” isn't a ${KINDS[t.kind].name}.`);
  for (const f of [...S.files]) if (f.pic === undefined) await look(f);
}
async function look(f) {                                     // page count and a small picture
  f.pic = null; const mine = S;
  try {
    if (f.kind === "image") { const p = await call("photo", { file: slim(f), px: 700 }); f.pic = jpg(p.jpg); f.w = p.w; f.h = p.h; if (S.tool?.id === "scan") f.corners = f.corners || await call("edges", slim(f)); }
    else if (f.kind === "pdf") { f.pages = await call("pages", slim(f)); const v = await call("view", { file: slim(f), page: 0, px: 130 }); f.pic = jpg(v.jpg); }
    f.bad = null;
  } catch (e) {
    if (e.code === "password" && S === mine) { const w = await password(f, e); if (w) { f.password = w; return look(f); } S.files = S.files.filter(x => x !== f); }
    else if (e.code !== "password") f.bad = S.tool?.raw ? null : e;
  }
  if (S === mine && S.at === "tool") draw();
}
const password = (f, e) => new Promise(ok => {
  const i = h("input", { type: "password", "aria-label": "Password", autocomplete: "off" }), go = () => { closeSheet(); ok(i.value); };
  i.onkeydown = k => { if (k.key === "Enter" && i.value) go(); };
  sheet(h("h2", {}, e.title), h("p", { class: "soft" }, f.name), h("p", {}, e.help), i, h("button", { class: "go", onclick: go }, "Open file"), h("button", { onclick() { closeSheet(); ok(null); } }, "Cancel")); i.focus();
  sheet.closed = () => ok(null);
});

function draw() {
  if (S.at === "done") return result(); const t = S.tool; if (!t) return home();
  const old = app.querySelector(".scroll"), y = old?.scrollTop || 0, add = plural(t);
  if (!S.files.length) {
    put(app, top(t.name, t.id), h("div", { class: "empty" }, film(t.id), h("h2", {}, t.blurb), h("p", { class: "soft" }, t.max === 2 ? "Choose the older file first." : t.id === "html" ? "Save a page in Chrome first, then choose it here." : t.together ? "They are joined in the order of the list." : "Your file stays on this phone."),
      t.camera ? h("button", { class: "go", onclick: () => picker(t, true) }, "Take a photo") : null, h("button", { class: t.camera ? "" : "go", onclick: () => picker(t) }, add)));
    return;
  }
  const f0 = S.files[0], ready = S.files.every(f => !f.bad) && S.files.length >= (t.need || 1);
  if (t.editor && f0.pages) return editorScreen(t, f0);
  const before = places();
  const body = h("div", { class: "scroll" }, h("div", { class: "body" },
    t.grid && f0.pages ? gridView(t, f0) : S.files.map((f, i) => fileRow(t, f, i)),
    t.grid && f0.pages ? null : h("div", { class: "row two" }, !t.one && S.files.length < (t.max || 99) ? h("button", { onclick: () => picker(t) }, `Add more ${KINDS[t.kind].name}s`) : null, t.camera ? h("button", { onclick: () => picker(t, true) }, "Take another photo") : null),
    t.steps ? stepsBox(t) : null,
    t.opts.length ? h("div", { class: "box" }, h("h2", {}, "Settings"), options(t.opts, S.opts)) : null));
  put(app, top(t.name, t.id), body, h("footer", { class: "foot" }, S.files.length < (t.need || 1) ? h("p", { class: "soft" }, "Add one more PDF to continue.") : null, h("button", { class: "go", disabled: !ready, onclick: start }, t.button)));
  body.scrollTop = y; glide(before);
}
// Files and pages that changed place move there, instead of jumping.
const places = () => new Map([...app.querySelectorAll("[data-key]")].map(e => [e.dataset.key, e.getBoundingClientRect()]));
function glide(before) {
  if (still.matches) return;
  for (const e of app.querySelectorAll("[data-key]")) { const a = before.get(e.dataset.key), b = e.getBoundingClientRect(); if (a && (Math.abs(a.left - b.left) > 2 || Math.abs(a.top - b.top) > 2)) e.animate([{ transform: `translate(${a.left - b.left}px,${a.top - b.top}px)` }, { transform: "none" }], { duration: 260, easing: "cubic-bezier(.2,.8,.2,1)" }); }
}
function fileRow(t, f, i) {
  const move = (a, b) => { S.files.splice(b, 0, S.files.splice(a, 1)[0]); draw(); };
  const age = performance.now() - (f.born ||= performance.now()), fresh = age < 600;
  return h("div", { class: "file" + (fresh ? " fresh" : ""), "data-key": "f" + f.id, style: fresh ? `animation-delay:${Math.round(Math.min(i, 4) * 60 - age)}ms` : null }, h("div", { class: "pic" }, f.pic ? h("img", { src: f.pic, alt: "" }) : art(t.id, "art")),
    h("div", { class: "t" }, h("strong", {}, f.name), f.bad ? h("span", {}, `${f.bad.title}. ${f.bad.help}`) : h("span", { class: "soft" }, f.pages ? `${f.pages} page${f.pages > 1 ? "s" : ""}` : size(f.data.length)),
      t.id === "scan" && f.pic ? h("div", { class: "row" }, h("button", { onclick: () => adjust(f) }, "Adjust edges")) : null),
    t.together && i ? ic("up", `Move ${f.name} up`, () => move(i, i - 1)) : null, ic("del", `Remove ${f.name}`, () => { S.files.splice(i, 1); draw(); }));
}
const size = n => n < 1048576 ? Math.max(1, Math.round(n / 1024)) + " KB" : (n / 1048576).toFixed(1) + " MB";

function options(opts, vals, changed = () => mem.set("opts:" + S.tool.id, { ...S.opts, image: null, new: "", again: "", find: "" })) {
  const wrap = h("div", { style: "display:contents" });
  const paint = () => put(wrap, opts.filter(o => !o.when || o.when(vals)).map(o => {
    const set = v => { vals[o.key] = v; changed(); }, id = "o" + Math.random().toString(36).slice(2);
    if (o.type === "check") return h("label", { class: "check" }, h("input", { type: "checkbox", checked: !!vals[o.key], onchange() { set(this.checked); paint(); } }), o.label);
    if (o.type === "choice") return h("div", { class: "opt" }, h("span", { id }, o.label), h("div", { class: "chips", role: "group", "aria-labelledby": id }, o.list.map(([v, name]) => h("button", { "aria-pressed": vals[o.key] === v, onclick() { set(v); paint(); } }, name))));
    if (o.type === "file") return h("div", { class: "opt" }, h("span", {}, o.label), h("button", { onclick() { const i = h("input", { type: "file", accept: "image/*" }); i.onchange = async () => { const f = i.files[0]; vals[o.key] = { name: f.name, data: new Uint8Array(await f.arrayBuffer()) }; paint(); }; i.click(); } }, vals[o.key] ? vals[o.key].name : "Choose a picture"));
    const input = o.type === "select" ? h("select", { id, onchange() { set(this.value); } }, o.list.map(([v, n]) => h("option", { value: v, selected: vals[o.key] === v }, n)))
      : h("input", { id, type: o.type, value: vals[o.key], min: o.min, max: o.max, inputmode: o.type === "number" ? "numeric" : null, autocomplete: "off", oninput() { set(o.type === "number" ? Math.min(o.max, Math.max(o.min, +this.value || o.min)) : this.value); }, onchange() { if (o.type === "number") this.value = vals[o.key]; } });
    return h("div", { class: "opt" }, h("label", { class: "l", for: id }, o.label), input, o.hint ? h("small", {}, o.hint) : null);
  }));
  paint(); return wrap;
}
function stepsBox(t) {
  const keepSteps = () => mem.set("steps", S.steps.map(s => ({ id: s.id, opts: { ...s.opts, new: "", again: "", image: null } })));
  return h("div", { class: "box" }, h("h2", {}, "Steps"), S.steps.length ? null : h("p", { class: "soft" }, "Add the tools to run, in order. They are remembered for next time."),
    S.steps.map((s, i) => h("div", { class: "box", style: "padding:12px" }, h("div", { class: "row" }, art(s.id, "stepart"), h("strong", { style: "flex:1" }, `${i + 1}. ${TOOL[s.id].name}`), ic("del", "Remove step", () => { S.steps.splice(i, 1); keepSteps(); draw(); })), options(TOOL[s.id].opts, s.opts, keepSteps))),
    h("button", { onclick() { sheet(h("h2", {}, "Add a step"), h("div", { class: "more" }, t.steps.filter(id => !S.steps.some(s => s.id === id)).map(id => h("button", { onclick() { closeSheet(); const last = S.steps.findIndex(s => /^to_|protect/.test(s.id)), step = { id, opts: defaults(TOOL[id]) }; if (last >= 0 && !/^to_/.test(id)) S.steps.splice(last, 0, step); else { if (/^to_/.test(id)) S.steps = S.steps.filter(s => !/^to_|protect/.test(s.id)); S.steps.push(step); } keepSteps(); draw(); } }, art(id), TOOL[id].name)))); } }, "Add a step"));
}

// ---------------------------------------------------------------- page pictures: pick, turn, order
const thumbs = new Map();
const watch = new IntersectionObserver(es => es.forEach(async e => {
  if (!e.isIntersecting) return; watch.unobserve(e.target); const { f, page } = e.target.pm, key = f.id + ":" + page;
  try { if (!thumbs.has(key)) thumbs.set(key, call("view", { file: slim(f), page, px: 220 }).then(v => jpg(v.jpg))); e.target.src = await thumbs.get(key); } catch { thumbs.delete(key); }
}), { rootMargin: "300px" });
function thumb(f, page, turn) { const i = h("img", { alt: "", style: turn % 180 ? `transform:rotate(${turn}deg) scale(.75)` : `transform:rotate(${turn}deg)` }); i.pm = { f, page }; watch.observe(i); return i; }
function gridView(t, f) {
  const all = [...Array(f.pages).keys()]; if (t.grid === "order" && !S.order) S.order = all.map(page => ({ page, turn: 0 }));
  const out = [h("div", { class: "row" }, h("p", { style: "flex:1" }, t.help), h("button", { onclick: () => picker(t) }, "Change file"))];
  if (t.grid === "turn") out.push(h("div", { class: "row two" }, h("button", { onclick() { all.forEach(i => S.turns[i] = ((S.turns[i] || 0) + 270) % 360); draw(); } }, "Turn all left"), h("button", { onclick() { all.forEach(i => S.turns[i] = ((S.turns[i] || 0) + 90) % 360); draw(); } }, "Turn all right")));
  if (t.grid === "pick" && f.pages > 6) out.push(h("div", { class: "row" }, h("button", { onclick() { all.forEach(i => i % 2 ? S.picked.delete(i) : S.picked.add(i)); draw(); } }, "Odd pages"), h("button", { onclick() { all.forEach(i => i % 2 ? S.picked.add(i) : S.picked.delete(i)); draw(); } }, "Even pages"), h("button", { onclick() { S.picked.clear(); draw(); } }, "Clear")));
  const cell = (page, turn, on, label, fn, cls = "") => h("button", { class: "pg " + cls, "data-key": "p" + page, "aria-pressed": on, "aria-label": `Page ${page + 1}${on ? ", selected" : ""}`, onclick: fn }, h("div", { class: "v" }, thumb(f, page, turn)), label);
  out.push(h("div", { class: "grid" }, t.grid === "order" ? S.order.map((o, i) => cell(o.page, o.turn, S.sel === i, `${o.page + 1}`, () => { S.sel = S.sel === i ? null : i; draw(); }))
    : all.map(i => t.grid === "turn" ? cell(i, S.turns[i] || 0, !!(S.turns[i] || 0), `${i + 1}`, () => { S.turns[i] = ((S.turns[i] || 0) + 90) % 360; draw(); }) : cell(i, 0, S.picked.has(i), `${i + 1}`, () => { S.picked.has(i) ? S.picked.delete(i) : S.picked.add(i); draw(); }, t.id === "remove" ? "gone" : ""))));
  if (t.grid === "order" && S.sel != null) {
    const go = d => { const j = S.sel + d; if (j < 0 || j >= S.order.length) return; [S.order[S.sel], S.order[j]] = [S.order[j], S.order[S.sel]]; S.sel = j; draw(); };
    queueMicrotask(() => app.querySelector(".foot")?.prepend(h("div", { class: "tools" }, h("button", { onclick: () => go(-1) }, "Move earlier"), h("button", { onclick: () => go(1) }, "Move later"), h("button", { onclick() { S.order[S.sel].turn = (S.order[S.sel].turn + 90) % 360; draw(); } }, "Turn"), h("button", { onclick() { S.order.splice(S.sel, 1); S.sel = null; draw(); } }, "Delete"), h("button", { onclick() { S.order.unshift(S.order.splice(S.sel, 1)[0]); S.sel = 0; draw(); } }, "Make first"))));
  }
  return out;
}

// ---------------------------------------------------------------- scan corners
function adjust(f) {
  let pts = (f.corners || [[0, 0], [1, 0], [1, 1], [0, 1]]).map(p => [...p]); const NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"); s.setAttribute("viewBox", "0 0 1000 1000"); s.setAttribute("preserveAspectRatio", "none");
  const poly = document.createElementNS(NS, "polygon"); poly.setAttribute("style", "fill:rgba(255,192,46,.25);stroke:#FFC02E;stroke-width:3;vector-effect:non-scaling-stroke"); s.append(poly);
  const max = Math.min(innerWidth - 70, (innerHeight * .56) * f.w / f.h), quad = h("div", { class: "quad", style: `width:${max}px` }, h("img", { src: f.pic, alt: "Photo of the page" }), s);
  const dots = pts.map((_, i) => { const d = h("div", { style: "position:absolute;width:48px;height:48px;margin:-24px;display:grid;place-items:center" }, h("div", { style: "width:26px;height:26px;border-radius:50%;background:#FFC02E;border:3px solid #1D2547" })); quad.append(d); return d; });
  const paint = () => { poly.setAttribute("points", pts.map(p => p.map(v => v * 1000).join()).join(" ")); dots.forEach((d, i) => { d.style.left = pts[i][0] * 100 + "%"; d.style.top = pts[i][1] * 100 + "%"; }); };
  let on = null; quad.onpointerdown = e => { const r = quad.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height; on = pts.map((p, i) => [Math.hypot((p[0] - x) * r.width, (p[1] - y) * r.height), i]).sort((a, b) => a[0] - b[0])[0][1]; quad.setPointerCapture(e.pointerId); };
  quad.onpointermove = e => { if (on == null) return; const r = quad.getBoundingClientRect(); pts[on] = [Math.min(1, Math.max(0, (e.clientX - r.left) / r.width)), Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))]; paint(); }; quad.onpointerup = quad.onpointercancel = () => { on = null; };
  paint(); sheet(h("h2", {}, "Drag the corners to the page"), h("div", { style: "padding:12px 0" }, quad), h("div", { class: "row two" }, h("button", { onclick() { pts = [[0, 0], [1, 0], [1, 1], [0, 1]]; paint(); } }, "Whole photo")), h("button", { class: "go", onclick() { f.corners = pts; closeSheet(); draw(); } }, "Use these corners"));
}

// ---------------------------------------------------------------- editor
let ed = null;
function editorScreen(t, f) {
  ed = new Editor({ tool: t, file: f, call, slim, items: S.items, values: S.fieldValues ||= {} });
  put(app, top(t.name, t.id), ed.el, h("footer", { class: "foot" }, ed.bar, t.opts.length ? options(t.opts, S.opts) : null, h("button", { class: "go", onclick: start }, t.button)));
  ed.show(0);
}

// ---------------------------------------------------------------- running
let cancelled = false;
async function start() {
  const t = S.tool, opts = { ...S.opts }; document.activeElement?.blur?.();
  if (t.grid === "pick") opts.picked = [...S.picked]; if (t.grid === "turn") opts.turns = S.turns; if (t.grid === "order") opts.order = S.order; if (t.steps) opts.steps = S.steps; if (t.editor) opts.items = ed.result();
  const bar = h("i"), word = h("p", { class: "soft" }, S.files.length > 1 && t.together ? `${S.files.length} files` : S.files[0].name), begun = performance.now(); cancelled = false;
  const veil = h("div", { class: "veil busy", role: "status" }, film(t.id), h("h2", {}, DOING[t.id] || "Working on it"), h("div", { class: "track run" }, bar), word, h("button", { onclick() { cancelled = true; stopEngine(); veil.remove(); } }, "Stop")); document.body.append(veil);
  const groups = t.together ? [S.files] : S.files.map(f => [f]), out = { files: [], notes: [], warnings: [], fails: [], text: null };
  onStep = (v, text) => { bar.parentNode.classList.remove("run"); bar.style.width = Math.max(4, v * 100) + "%"; if (text) word.textContent = text; };
  for (const [i, g] of groups.entries()) {
    if (cancelled) return; if (groups.length > 1) { word.textContent = `File ${i + 1} of ${groups.length}`; bar.style.width = "0"; bar.parentNode.classList.add("run"); }
    try {
      const r = await call("run", { id: t.id, files: g.map(slim), opts }); if (cancelled) return; word.textContent = "Saving"; for (const f of r.files) out.files.push(await dev.keep(f, r.folder));
      out.notes.push(...r.notes); out.warnings.push(...r.warnings.filter(w => !out.warnings.includes(w))); out.text ||= r.text;
    } catch (e) {
      if (cancelled) return;
      if (e.code === "password") { veil.remove(); const w = await password(g[0], e); if (w) { g[0].password = w; return start(); } return; }
      out.fails.push(e.code ? e : { code: "save", title: "The new file couldn't be saved", help: "Check that the phone has free space, then try again." }); if (e.detail) console.error(e.detail);
      if (!e.code) out.fails.at(-1).name = g[0].name; else e.name = g[0].name;
    }
  }
  if (out.files.length && !still.matches) { bar.parentNode.classList.remove("run"); bar.style.width = "100%"; veil.lastChild.disabled = true; await wait(Math.max(300, 1300 - (performance.now() - begun))); if (cancelled) return; }
  veil.remove();
  if (!out.files.length && groups.length === 1) return ask(out.fails[0].title, out.fails[0].help);
  S = { ...S, at: "done", out }; result();
}
function result() {
  const { out, tool: t } = S, n = out.files.length, one = n === 1 ? out.files[0] : null, first = one?.f, kind = first && kindOf(first.name);
  const next = kind === "pdf" ? NEXT.filter(id => id !== t.id && !(t.id === "protect")).slice(0, 4) : [];
  put(app, top(t.name, t.id), h("div", { class: "scroll" }, h("div", { class: "body" },
    h("div", { class: "done" }, n ? film("done", false) : art("mitra"), h("h2", {}, n ? n > 1 ? `Your ${n} files are ready` : "Your file is ready" : "Nothing could be made"), n && dev.inApp ? h("p", { class: "soft" }, "Saved in Downloads, in the PDFMitra folder.") : null, out.notes.map(x => h("p", {}, x + "."))),
    out.fails.map(e => h("div", { class: "note e" }, h("strong", {}, e.name), `${e.title}. ${e.help}`)), out.warnings.map(w => h("div", { class: "note w" }, w)),
    out.text ? h("div", { class: "box" }, h("ul", { class: "words" }, out.text.map(x => h("li", {}, x)))) : null,
    one ? h("div", { class: "file new" }, h("div", { class: "pic" }, art(t.id, "art")), h("div", { class: "t" }, h("strong", { style: "white-space:normal" }, first.name), h("span", { class: "soft" }, size(first.data.length)))) : null,
    one ? h("div", { class: "row two" }, h("button", { onclick: () => open(one) }, "Open"), h("button", { class: "go", style: "width:auto;min-height:46px;font-size:19px", onclick: () => dev.inApp ? dev.share([one]) : dev.download(one) }, dev.inApp ? "Share" : "Download")) : null,
    n > 1 ? [h("button", { class: "go", onclick: () => dev.share(out.files) }, dev.inApp ? "Share all" : "Download all"), out.files.map(f => h("div", { class: "file new" }, h("div", { class: "t" }, h("strong", {}, f.f.name), h("span", { class: "soft" }, size(f.f.data.length))), h("button", { onclick: () => open(f) }, "Open")))] : null,
    next.length ? [h("h2", { style: "font-size:21px;margin-top:8px" }, "Do more with this file"), h("div", { class: "more" }, next.map(id => h("button", { onclick() { openTool(TOOL[id], [{ ...first }]); } }, art(id), TOOL[id].name)))] : null)),
    h("footer", { class: "foot" }, h("button", { onclick() { home(); } }, "All tools")));
}
function open(k) { if (!dev.openFile(k)) ask("No app can open this file", "Install a viewer, such as Google Docs, Sheets or a PDF reader, from the Play Store. You can also share the file."); }

// ---------------------------------------------------------------- back button and files from other apps
function goBack() {
  if (document.querySelector(".busy")) return true;
  if (sheetOpen()) { sheet.closed?.(); closeSheet(); return true; }
  if (S.at === "done") { S.at = "tool"; draw(); return true; }
  if (S.at === "tool") {
    const dirty = S.items.length || S.order || S.picked.size || Object.keys(S.turns).length;
    if (dirty) { sheet(h("h2", {}, "Leave without saving?"), h("p", {}, "The changes you made here will be lost."), h("button", { class: "go", onclick: closeSheet }, "Keep working"), h("button", { onclick() { closeSheet(); home(); } }, "Leave")); return true; }
    home(); return true;
  }
  if (S.waiting.length || S.group || S.find) { S.waiting = []; S.group = null; home(); return true; }
  return false;
}
window.goBack = goBack;
window.takeIncoming = async () => { const fs = (await dev.incoming()).map(f => ({ ...f, kind: kindOf(f.name, f.type) })); if (!fs.length) return; const ok = fs.filter(f => f.kind === fs.find(x => x.kind)?.kind); if (!ok.length || !ok[0].kind) return ask("PDFMitra can't use that file", `“${fs[0].name}” isn't a PDF, photo, Word, Excel, PowerPoint or web page file.`); closeSheet(); S.waiting = ok; S.group = null; home(); };
boot(); home(); window.pmReady = true; window.takeIncoming();
