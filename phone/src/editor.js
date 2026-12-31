// Put things on a page by touch: text, drawings, pictures, signatures, boxes to black out, a crop frame, form values.
import { h, put, sheet, closeSheet, ask, pickColor } from "./dom.js";
const NS = "http://www.w3.org/2000/svg", el = (t, a) => { const e = document.createElementNS(NS, t); for (const k in a) e.setAttribute(k, a[k]); return e; };
const NAMES = { text: "Text", highlight: "Highlight", draw: "Draw", image: "Picture", box: "Box", oval: "Circle", line: "Line", cover: "White out", sign: "Signature", date: "Date", tick: "Tick", redact: "Black out", crop: "Choose area" };
const HOLD = ["highlight", "draw", "redact", "cover"];      // these stay on, so several can be made in a row
export const signatures = { get() { try { return localStorage.getItem("signature"); } catch { return null; } }, set(v) { try { localStorage.setItem("signature", v); } catch {} } };
const bytesOf = url => Uint8Array.from(atob(url.split(",")[1]), c => c.charCodeAt(0));

export class Editor {
  constructor({ tool, file, call, slim, items, values }) {
    Object.assign(this, { tool, file, call, slim, items, values, page: 0, zoom: 1, mode: tool.editor.length === 1 ? tool.editor[0] : null, sel: null, color: "#D32F2F", width: 3 });
    this.pic = h("img", { alt: "" }); this.svg = el("svg", {}); this.sheet = h("div", { class: "page" }, this.pic, this.svg); this.form = h("div", { class: "body", style: "padding:14px 4px" });
    this.el = h("div", { class: "stage" }, this.sheet, this.form); this.bar = h("div", { style: "display:flex;flex-direction:column;gap:8px" });
    this.svg.onpointerdown = e => this.down(e); this.svg.onpointermove = e => this.move(e); this.svg.onpointerup = this.svg.onpointercancel = e => this.up(e);
  }
  async show(i) {
    this.page = i; this.sel = null; const w = Math.min(this.el.clientWidth - 24, 720);
    try { const v = await this.call("view", { file: this.slim(this.file), page: i, px: Math.min(1800, w * devicePixelRatio * 1.6), max: 4 }); if (this.page !== i) return; this.w = v.w; this.h = v.h; URL.revokeObjectURL(this.pic.src); this.pic.src = URL.createObjectURL(new Blob([v.jpg], { type: "image/jpeg" })); this.svg.setAttribute("viewBox", `0 0 ${v.w} ${v.h}`); } catch (e) { return ask(e.title, e.help); }
    this.fit(); if (this.tool.form) await this.fields(); this.paint();
  }
  fit() { const w = Math.min(this.el.clientWidth - 24, 720) * this.zoom; this.sheet.style.width = w + "px"; this.sheet.style.aspectRatio = `${this.w}/${this.h}`; this.k = w / this.w; }
  at(e) { const r = this.svg.getBoundingClientRect(); return [Math.min(this.w, Math.max(0, (e.clientX - r.left) / r.width * this.w)), Math.min(this.h, Math.max(0, (e.clientY - r.top) / r.height * this.h))]; }
  here() { return this.items.filter(i => i.page === this.page); }

  paint() {
    this.svg.replaceChildren(); this.sheet.classList.toggle("on", !!this.mode);
    for (const it of this.here()) {
      const g = el("g", { class: "it" }), r = it.rect, c = it.color; g.it = it;
      if (it.type === "text") { const t = el("text", { "font-size": it.size, fill: c, "font-weight": it.bold ? 700 : 400, "font-family": "Arimo,Roboto,Helvetica,Arial,Mukta,sans-serif" }); it.text.split("\n").forEach((l, k) => { const s = el("tspan", { x: r[0], y: r[1] + it.size * (.98 + k * 1.2) }); s.textContent = l || " "; t.append(s); }); g.append(t); }
      else if (it.type === "image") { const m = el("image", { x: r[0], y: r[1], width: r[2] - r[0], height: r[3] - r[1], href: it.url, preserveAspectRatio: "none" }); g.append(m); }
      else if (it.type === "line" || it.type === "draw") g.append(el("polyline", { points: it.points.map(p => p.join()).join(" "), fill: "none", stroke: c, "stroke-width": it.width, "stroke-linecap": "round", "stroke-linejoin": "round" }));
      else if (it.type === "oval") g.append(el("ellipse", { cx: (r[0] + r[2]) / 2, cy: (r[1] + r[3]) / 2, rx: (r[2] - r[0]) / 2, ry: (r[3] - r[1]) / 2, fill: "transparent", stroke: c, "stroke-width": it.width }));
      else if (it.type === "crop") { g.append(el("path", { d: `M0 0H${this.w}V${this.h}H0ZM${r[0]} ${r[1]}V${r[3]}H${r[2]}V${r[1]}Z`, fill: "rgba(20,28,66,.5)", "fill-rule": "evenodd" }), el("rect", { x: r[0], y: r[1], width: r[2] - r[0], height: r[3] - r[1], fill: "transparent", stroke: "#FFC02E", "stroke-width": 3 / this.k })); }
      else { const a = { x: r[0], y: r[1], width: r[2] - r[0], height: r[3] - r[1], ...{ box: { fill: "transparent", stroke: c, "stroke-width": it.width }, highlight: { fill: c, style: "mix-blend-mode:multiply", "fill-opacity": .55 }, cover: { fill: "#fff", stroke: "#A9B8E8", "stroke-width": .6 }, redact: { fill: "#000" } }[it.type] }; g.append(el("rect", a)); }
      this.svg.append(g);
      if (it.type === "text") { const b = g.getBBox(); it.rect = [r[0], r[1], r[0] + b.width, r[1] + it.size * 1.2 * it.text.split("\n").length]; }
    }
    const s = this.sel;
    if (s) { const b = this.bounds(s), p = 5 / this.k; if (s.type !== "crop") this.svg.append(el("rect", { x: b[0] - p, y: b[1] - p, width: b[2] - b[0] + 2 * p, height: b[3] - b[1] + 2 * p, fill: "none", stroke: "#2340B8", "stroke-width": 2 / this.k, "stroke-dasharray": `${6 / this.k} ${4 / this.k}` })); if (!["draw", "line"].includes(s.type)) this.svg.append(el("circle", { cx: b[2] + (s.type === "crop" ? 0 : p), cy: b[3] + (s.type === "crop" ? 0 : p), r: 11 / this.k, fill: "#FFC02E", stroke: "#1D2547", "stroke-width": 2 / this.k })); }
    this.tools();
  }
  bounds(it) { if (it.rect) return it.rect; const x = it.points.map(p => p[0]), y = it.points.map(p => p[1]); return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)]; }
  tools() {
    const s = this.sel, many = this.tool.editor.length > 1, row = [];
    if (s && s.type !== "crop") {
      row.push(h("button", { onclick: () => { this.items.splice(this.items.indexOf(s), 1); this.sel = null; this.paint(); } }, "Delete"));
      if (s.type === "text") row.push(h("button", { onclick: () => this.textSheet(s) }, "Change text"));
      if (!many || !this.tool.editor.includes("text")) {} else row.push(h("button", { onclick: () => { this.sel = null; this.paint(); } }, "Done"));
    }
    const pens = ["draw", "box", "oval", "line", "highlight"].includes(this.mode) || (s && ["draw", "box", "oval", "line", "highlight"].includes(s.type));
    const hint = { highlight: "Drag over the words.", draw: "Draw with your finger.", box: "Drag to make a box.", oval: "Drag to make a circle.", line: "Drag to make a line.", cover: "Drag over what you want to hide.", redact: "Drag over what you want to remove for good.", crop: "Drag a box around the part to keep." }[this.mode];
    put(this.bar,
      h("div", { class: "row" }, this.file.pages > 1 ? [h("button", { disabled: !this.page, onclick: () => this.show(this.page - 1) }, "Previous"), h("span", { style: "flex:1;text-align:center" }, `${this.page + 1} of ${this.file.pages}`), h("button", { disabled: this.page >= this.file.pages - 1, onclick: () => this.show(this.page + 1) }, "Next")] : h("span", { style: "flex:1" }), h("button", { "aria-label": this.zoom > 1 ? "Zoom out" : "Zoom in", onclick: () => { this.zoom = this.zoom > 1 ? 1 : 2.2; this.fit(); this.paint(); } }, this.zoom > 1 ? "Fit" : "Zoom")),
      hint ? h("p", { class: "soft" }, hint) : null,
      pens ? pickColor(s ? s.color : this.color, c => { this.color = c; if (s) { s.color = c; this.paint(); } }) : null,
      row.length ? h("div", { class: "tools" }, row) : many ? h("div", { class: "tools", role: "group", "aria-label": "Add to page" }, [this.mode ? h("button", { onclick: () => { this.mode = null; this.paint(); } }, "Move") : null, this.tool.editor.map(m => h("button", { "aria-pressed": this.mode === m, onclick: () => this.choose(m) }, NAMES[m]))]) : null);
  }
  choose(m) {
    this.sel = null;
    if (m === "text") return this.textSheet(); if (m === "image") return this.pickImage(); if (m === "sign") return this.signSheet();
    if (m === "date") return this.place({ type: "text", text: new Date().toLocaleDateString("en-IN"), size: 14, color: "#1D2547" }); if (m === "tick") return this.place({ type: "draw", points: [[0, 7], [5, 12], [14, 0]], color: "#1D2547", width: 2.4 });
    this.mode = this.mode === m ? null : m; if (this.mode === "highlight") this.color = "#FFE14D"; else if (this.color === "#FFE14D") this.color = "#D32F2F"; this.paint();
  }
  middle() { const a = this.el.getBoundingClientRect(), b = this.svg.getBoundingClientRect(), y0 = Math.max(a.top, b.top), y1 = Math.min(a.bottom, b.bottom), x0 = Math.max(a.left, b.left), x1 = Math.min(a.right, b.right); return [((x0 + x1) / 2 - b.left) / this.k, ((y0 + y1) / 2 - b.top) / this.k]; }
  place(it, w = 0, ht = 0) {
    const [x, y] = this.middle(); it.page = this.page;
    if (it.points) it.points = it.points.map(p => [p[0] + x - 7, p[1] + y - 6]); else { const X = Math.max(4, x - (w || (it.text ? it.text.split("\n")[0].length * it.size * .25 : 0)) / (w ? 2 : 1)); it.rect = [X, y - ht / 2, X + (w || 50), y + (ht ? ht / 2 : 20)]; }
    this.items.push(it); this.sel = it; this.mode = null; this.paint();
  }
  textSheet(it) {
    const t = h("textarea", { rows: 3, "aria-label": "Text" }); t.value = it?.text || ""; let size = it?.size || 14, bold = !!it?.bold, color = it?.color || "#1D2547";
    const sizes = h("div", { class: "chips", role: "group", "aria-label": "Size" }), paint = () => put(sizes, [["Small", 10], ["Medium", 14], ["Large", 20], ["Huge", 32]].map(([n, v]) => h("button", { "aria-pressed": Math.abs(size - v) < .5, onclick() { size = v; paint(); } }, n))); paint();
    sheet(h("h2", {}, it ? "Change text" : "Add text"), t, sizes, h("label", { class: "check" }, h("input", { type: "checkbox", checked: bold, onchange() { bold = this.checked; } }), "Bold"), pickColor(color, c => { color = c; }),
      h("button", { class: "go", onclick: () => { const text = t.value.replace(/\s+$/, ""); if (!text) return t.focus(); closeSheet(); if (it) { Object.assign(it, { text, size, bold, color }); this.paint(); } else this.place({ type: "text", text, size, bold, color }); } }, it ? "Save text" : "Put on page")); t.focus();
  }
  pickImage() {
    const i = h("input", { type: "file", accept: "image/*" });
    i.onchange = async () => { try { const f = i.files[0], p = await this.call("photo", { file: { name: f.name, data: new Uint8Array(await f.arrayBuffer()) }, px: 1600 }), w = this.w * .4; this.place({ type: "image", data: p.jpg, url: URL.createObjectURL(new Blob([p.jpg])) }, w, w * p.h / p.w); } catch (e) { ask(e.title, e.help); } };
    i.click();
  }
  putSignature(url) { const im = new Image(); im.onload = () => { const w = Math.min(150, this.w * .3); this.place({ type: "image", data: bytesOf(url), url }, w, w * im.height / im.width); }; im.src = url; }
  signSheet() {
    const old = signatures.get(), pad = h("canvas", { class: "pad", "aria-label": "Draw your signature here" }); let ink = "#1D2547", box = null, last = null, strokes = [];
    const c = pad.getContext("2d"), redo = () => { const r = pad.getBoundingClientRect(), d = devicePixelRatio; pad.width = r.width * d; pad.height = r.height * d; c.scale(d, d); c.lineCap = c.lineJoin = "round"; c.lineWidth = 3; c.strokeStyle = ink; for (const s of strokes) { c.beginPath(); s.forEach((p, i) => i ? c.lineTo(...p) : c.moveTo(...p)); if (s.length === 1) c.lineTo(s[0][0] + .1, s[0][1]); c.stroke(); } };
    const pos = e => { const r = pad.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    pad.onpointerdown = e => { pad.setPointerCapture(e.pointerId); last = [pos(e)]; strokes.push(last); redo(); }; pad.onpointermove = e => { if (last) { for (const q of e.getCoalescedEvents?.() || [e]) last.push(pos(q)); redo(); } }; pad.onpointerup = pad.onpointercancel = () => { last = null; };
    sheet(h("h2", {}, "Your signature"), old ? h("button", { onclick: () => { closeSheet(); this.putSignature(old); }, style: "display:flex;align-items:center;gap:12px" }, h("img", { src: old, alt: "", style: "height:44px;max-width:45%" }), "Use this one") : null, h("p", { class: "soft" }, old ? "Or draw a new one below." : "Draw it with your finger. It is kept on this phone for next time."), pad, pickColor(ink, v => { ink = v; redo(); }),
      h("div", { class: "row two" }, h("button", { onclick() { strokes = []; redo(); } }, "Clear")), h("button", { class: "go", onclick: () => {
        if (!strokes.length) return; const p = strokes.flat(), x0 = Math.min(...p.map(q => q[0])) - 4, y0 = Math.min(...p.map(q => q[1])) - 4, w = Math.max(...p.map(q => q[0])) + 4 - x0, ht = Math.max(...p.map(q => q[1])) + 4 - y0, d = 3, o = h("canvas"); o.width = w * d; o.height = ht * d; const k = o.getContext("2d"); k.scale(d, d); k.translate(-x0, -y0); k.lineCap = k.lineJoin = "round"; k.lineWidth = 3; k.strokeStyle = ink;
        for (const s of strokes) { k.beginPath(); s.forEach((q, i) => i ? k.lineTo(...q) : k.moveTo(...q)); if (s.length === 1) k.lineTo(s[0][0] + .1, s[0][1]); k.stroke(); } const url = o.toDataURL("image/png"); signatures.set(url); closeSheet(); this.putSignature(url); } }, "Put on page")); redo();
  }
  async fields() {
    const fs = await this.call("fields", { file: this.slim(this.file), page: this.page }), key = f => this.page + ":" + f.index;
    put(this.form, fs.length ? [h("h2", { style: "font-size:20px" }, `Fields on page ${this.page + 1}`), fs.map((f, n) => {
      const val = this.values[key(f)]?.value ?? (f.kind === "check" ? f.value !== "Off" : f.value), set = v => { this.values[key(f)] = { type: "fill", page: this.page, index: f.index, value: v }; }, id = "f" + key(f);
      const focus = () => { this.svg.querySelector(".mark")?.remove(); this.svg.append(el("rect", { class: "mark", x: f.rect[0] - 2, y: f.rect[1] - 2, width: f.rect[2] - f.rect[0] + 4, height: f.rect[3] - f.rect[1] + 4, fill: "rgba(255,192,46,.35)", stroke: "#C98C00", "stroke-width": 2 / this.k })); }, name = f.label || `Field ${n + 1}`;
      if (f.kind === "check") return h("label", { class: "check" }, h("input", { type: "checkbox", checked: val, onfocus: focus, onchange() { set(this.checked); } }), name);
      return h("div", { class: "opt" }, h("label", { class: "l", for: id }, name), f.kind === "choice" ? h("select", { id, onfocus: focus, onchange() { set(this.value); } }, f.options.map(o => h("option", { value: o, selected: o === val }, o))) : h("input", { id, type: "text", value: val, onfocus: focus, oninput() { set(this.value); } }));
    })] : h("div", { class: "note" }, "This page has no form boxes. Use Text and Tick below to write on it."));
  }
  result() { return [...Object.values(this.values), ...this.items.map(({ url, ...i }) => i)]; }

  down(e) {
    const p = this.at(e), s = this.sel; this.svg.setPointerCapture(e.pointerId); this.start = p; this.act = null;
    if (s && !["draw", "line"].includes(s.type)) { const b = this.bounds(s); if (Math.hypot(p[0] - b[2], p[1] - b[3]) < 26 / this.k) { this.act = "size"; this.from = JSON.parse(JSON.stringify({ rect: s.rect, size: s.size })); return e.preventDefault(); } }
    if (!this.mode || s) {
      const near = 10 / this.k, hit = [...this.here()].reverse().find(it => { const b = this.bounds(it); return p[0] > b[0] - near && p[0] < b[2] + near && p[1] > b[1] - near && p[1] < b[3] + near; });
      if (hit && hit.type !== "crop") { this.sel = hit; this.act = "move"; this.from = JSON.parse(JSON.stringify({ rect: hit.rect, points: hit.points })); this.paint(); return e.preventDefault(); }
      if (s && s.type !== "crop") { this.sel = null; this.paint(); if (!this.mode) return; }
      if (!this.mode) return;
    }
    if (this.mode === "crop") this.items.splice(0);
    const it = { type: this.mode, page: this.page, color: this.color, width: this.width }; if (["draw", "line"].includes(this.mode)) it.points = [p, p]; else it.rect = [...p, ...p];
    this.items.push(it); this.fresh = it; this.act = "make"; this.paint(); e.preventDefault();
  }
  move(e) {
    if (!this.act) return; const p = this.at(e), dx = p[0] - this.start[0], dy = p[1] - this.start[1], f = this.from, s = this.sel;
    if (this.act === "make") { const it = this.fresh; if (it.type === "draw") it.points.push(p); else if (it.type === "line") it.points = [this.start, p]; else it.rect = [Math.min(p[0], this.start[0]), Math.min(p[1], this.start[1]), Math.max(p[0], this.start[0]), Math.max(p[1], this.start[1])]; }
    else if (this.act === "move") { if (f.rect) s.rect = [f.rect[0] + dx, f.rect[1] + dy, f.rect[2] + dx, f.rect[3] + dy]; else s.points = f.points.map(q => [q[0] + dx, q[1] + dy]); }
    else if (s.type === "text") s.size = Math.max(5, f.size * Math.max(.2, (f.rect[2] - f.rect[0] + dx) / (f.rect[2] - f.rect[0])));
    else if (s.type === "image") { const k = Math.max(.08, (f.rect[2] - f.rect[0] + dx) / (f.rect[2] - f.rect[0])); s.rect = [f.rect[0], f.rect[1], f.rect[0] + (f.rect[2] - f.rect[0]) * k, f.rect[1] + (f.rect[3] - f.rect[1]) * k]; }
    else s.rect = [f.rect[0], f.rect[1], Math.max(f.rect[0] + 6, f.rect[2] + dx), Math.max(f.rect[1] + 6, f.rect[3] + dy)];
    if (!this.tick) this.tick = requestAnimationFrame(() => { this.tick = 0; this.paint(); });
  }
  up() {
    if (this.act === "make") { const it = this.fresh, b = this.bounds(it); if (it.type !== "draw" && b[2] - b[0] < 5 && b[3] - b[1] < 5) this.items.splice(this.items.indexOf(it), 1); else if (!HOLD.includes(this.mode)) { this.sel = it; if (this.mode !== "crop") this.mode = null; } }
    if (this.act) { this.act = null; this.paint(); }
  }
}
