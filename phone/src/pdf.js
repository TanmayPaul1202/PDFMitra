// Small helpers on top of MuPDF: open, save, stamp things on pages, read their layout.
import * as m from "mupdf";
export { m };

export class Fail extends Error {
  constructor(code, title, help = "") { super(title); this.code = code; this.title = title; this.help = help; }
}
const enc = new TextEncoder();
export const RGB = m.ColorSpace.DeviceRGB, GRAY = m.ColorSpace.DeviceGray;
export const A4 = [595.28, 841.89];

const loaded = {};
export function useFonts(fonts) {                       // {deva, gujr}: font bytes
  m.installLoadFontFunction((name, script, bold) => {
    const key = /^Guj/.test(script) ? "gujr" : /^Deva/.test(script) ? "deva" : null;
    if (!key || !fonts[key]) return null;
    return loaded[key] ||= new m.Font(key, fonts[key]);
  });
  m.setLog({ error() {}, warning() {} });
}

export function open(file) {
  let d;
  try { d = m.Document.openDocument(file.data, "application/pdf").asPDF(); } catch { d = null; }
  if (!d) throw new Fail("damaged", "This file is damaged", `“${file.name}” can't be opened, even after trying to repair it. Download it again, or ask the sender for a new copy.`);
  if (d.needsPassword()) {
    if (!file.password) throw new Fail("password", "This file has a password", "Type the password to open it. It is used once and not saved.");
    if (!d.authenticatePassword(file.password)) throw new Fail("password", "That password isn't right", "Check capital letters and try again.");
    d.wasLocked = true;
  }
  if (!d.countPages()) throw new Fail("damaged", "This file has no pages", "Ask the sender for a new copy.");
  return d;
}
export const save = (d, more = "") => d.saveToBuffer(`garbage=deduplicate,compress${more.includes("encrypt=") ? "" : ",encrypt=none"}${more && "," + more}`).asUint8Array().slice();

export const size = page => { const b = page.getBounds(); return [b[2] - b[0], b[3] - b[1]]; };
export function render(page, scale, extras = true) { return page.toPixmap(m.Matrix.scale(scale, scale), RGB, false, extras); }

export function pagesFrom(text, total) {                 // "1-3, 5" -> [[0,1,2],[4]]
  const out = [];
  for (const part of (text || "").replace(/[–—]/g, "-").split(/[,;\s]+(?![^-]*-\s)/).map(s => s.trim()).filter(Boolean)) {
    const k = part.match(/^(\d+)(?:\s*-\s*(\d+))?$/);
    if (!k) throw new Fail("pages", `“${part}” isn't a page number`, "Write pages like this: 1-3, 5, 8-10");
    const a = +k[1], b = +(k[2] || k[1]);
    if (a < 1 || b < a || b > total) throw new Fail("pages", `There is no page ${part}`, `This file has ${total} page${total > 1 ? "s" : ""}.`);
    out.push(Array.from({ length: b - a + 1 }, (_, i) => a - 1 + i));
  }
  return out;
}
export const somePages = (text, n) => { const g = pagesFrom(text, n).flat(); return g.length ? [...new Set(g)].sort((a, b) => a - b) : [...Array(n).keys()]; };

export const esc = t => String(t ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
export function layoutHtml(html, w, h, em = 11) {
  const d = m.Document.openDocument(enc.encode(html), "text/html");
  d.layout(w, h, em);
  return d;
}
export function toPdf(d, step = () => {}) {
  const buf = new m.Buffer(), wr = new m.DocumentWriter(buf, "pdf", ""), n = d.countPages();
  for (let i = 0; i < n; i++) {
    step(i / n);
    const p = d.loadPage(i), dev = wr.beginPage(p.getBounds());
    p.run(dev, m.Matrix.identity); dev.close(); wr.endPage(); p.destroy?.();
  }
  wr.close();
  return m.Document.openDocument(buf.asUint8Array().slice(), "application/pdf").asPDF();
}
const BARE = "@page{margin:0}body{margin:0;font-family:sans-serif}p{margin:0}";
export const htmlBox = (body, w, h, css = "") => layoutHtml(`<html><head><style>${BARE}${css}</style></head><body>${body}</body></html>`, w, h, 12);

// ---- drawing on an existing page. All positions are in points from the top left of the page as you see it.
let serial = 0;
const N = v => (+v).toFixed(4);
export class Pen {
  constructor(doc, page) {
    this.doc = doc; this.page = page; this.obj = page.getObject(); this.ops = "";
    let res = this.obj.getInheritable("Resources");
    if (!res || res.isNull()) { res = doc.newDictionary(); this.obj.put("Resources", res); res = this.obj.get("Resources"); }
    this.res = res; this.inv = m.Matrix.invert(page.getTransform());
  }
  add(kind, value) {
    let d = this.res.get(kind);
    if (d.isNull()) { this.res.put(kind, this.doc.newDictionary()); d = this.res.get(kind); }
    const name = "Pm" + ++serial; d.put(name, value); return name;
  }
  at(mat, ops) { this.ops += `q ${m.Matrix.concat(mat, this.inv).map(N).join(" ")} cm ${ops} Q\n`; }
  alpha(a, mode = "Normal") { return a >= 1 && mode === "Normal" ? "" : `/${this.add("ExtGState", this.doc.addObject({ Type: "ExtGState", ca: a, CA: a, BM: mode }))} gs `; }
  form(src, i = 0, map) {
    const key = src.pointer + ":" + i, forms = this.doc.pmForms ||= new Map();
    let f = forms.get(key);
    if (!f) {
      const graft = this.doc.pmGrafts ||= new Map(), g = graft.get(src.pointer) || graft.set(src.pointer, this.doc.newGraftMap()).get(src.pointer);
      const page = src.loadPage(i), o = page.getObject(), c = o.get("Contents"), parts = [];
      if (c.isArray()) c.forEach(s => parts.push(s.readStream().asUint8Array().slice(), enc.encode("\n"))); else if (!c.isNull()) parts.push(c.readStream().asUint8Array().slice());
      const all = new Uint8Array(parts.reduce((n, p) => n + p.length, 0)); let at = 0; for (const p of parts) { all.set(p, at); at += p.length; }
      const [w, h] = size(page), r = o.getInheritable("Resources");
      const ref = this.doc.addStream(all, { Type: "XObject", Subtype: "Form", BBox: [0, 0, 1, 1], Matrix: [1, 0, 0, 1, 0, 0] });
      const box = this.doc.newArray(), t = page.getTransform(), b = m.Rect.transform([0, 0, w, h], m.Matrix.invert(t));
      b.forEach(v => box.push(v)); ref.put("BBox", box);
      const mt = this.doc.newArray(); t.forEach(v => mt.push(v)); ref.put("Matrix", mt);   // the form now draws in top-left space
      if (r && !r.isNull()) ref.put("Resources", g.graftObject(r.resolve ? r.resolve() : r));
      forms.set(key, f = { ref, w, h });
    }
    this.at(map ? map(f.w, f.h) : m.Matrix.identity, `/${this.add("XObject", f.ref)} Do`);
    return f;
  }
  formIn(src, i, x, y, w, h) { return this.form(src, i, (a, b) => [w / a, 0, 0, h / b, x, y]); }
  html(body, x, y, w, h, css, alpha = 1) {
    const d = toPdf(htmlBox(body, w, h, css));
    if (alpha < 1) this.ops += "q " + this.alpha(alpha);
    this.form(d, 0, () => [1, 0, 0, 1, x, y]);
    if (alpha < 1) this.ops += "Q\n";
    return d;
  }
  image(ref, x, y, w, h, alpha = 1, angle = 0) {
    let k = [w, 0, 0, -h, -w / 2, h / 2];
    if (angle) k = m.Matrix.concat(k, m.Matrix.rotate(-angle));
    this.at(m.Matrix.concat(k, m.Matrix.translate(x + w / 2, y + h / 2)), `${this.alpha(alpha)}/${this.add("XObject", ref)} Do`);
  }
  draw(ops) { this.at(m.Matrix.identity, ops); }
  rect(r, { fill, stroke, width = 1, alpha = 1, mode } = {}) {
    this.draw(`${this.alpha(alpha, mode)}${fill ? rgb(fill) + " rg " : ""}${stroke ? rgb(stroke) + " RG " + width + " w " : ""}${N(r[0])} ${N(r[1])} ${N(r[2] - r[0])} ${N(r[3] - r[1])} re ${fill && stroke ? "B" : fill ? "f" : "S"}`);
  }
  done() {
    if (!this.ops) return;
    const old = this.obj.get("Contents"), list = this.doc.newArray();
    list.push(this.doc.addStream("q\n", {}));
    if (old.isArray()) old.forEach(s => list.push(s)); else if (!old.isNull()) list.push(old);
    list.push(this.doc.addStream("\nQ\n" + this.ops, {}));
    this.obj.put("Contents", list); this.ops = "";
  }
}
export const rgb = c => [1, 3, 5].map(i => (parseInt(c.slice(i, i + 2), 16) / 255).toFixed(3)).join(" ");
export const addPage = (doc, w, h) => { const o = doc.addPage([0, 0, w, h], 0, doc.addObject({}), ""); doc.insertPage(-1, o); return doc.loadPage(doc.countPages() - 1); };

// ---- reading the layout of a page
export function blocks(page, images = false) {
  const st = page.toStructuredText("preserve-whitespace" + (images ? ",preserve-images" : "")), out = [];
  let b, l;
  st.walk({
    onImageBlock(box, mat, image) { if (images) out.push({ image, box: [...box] }); },
    beginTextBlock(box) { b = { box: [...box], lines: [] }; },
    beginLine(box, wmode, dir) { l = { box: [...box], dir: [...dir], spans: [] }; },
    onChar(c, o, font, sz, q, color) {
      const col = "#" + (Array.isArray(color) ? color : [0, 0, 0]).map(v => Math.round((color.length === 3 ? v : 0) * 255).toString(16).padStart(2, "0")).join("").slice(0, 6).padEnd(6, "0");
      const name = font.getName().replace(/^[A-Z]{6}\+/, ""), last = l.spans.at(-1);
      const bold = font.isBold() || /bold|black|semibold/i.test(name), italic = font.isItalic() || /italic|oblique/i.test(name);
      const x0 = Math.min(q[0], q[4]), x1 = Math.max(q[2], q[6]);
      if (last && last.name === name && Math.abs(last.size - sz) < .2 && last.color === col) { last.text += c; last.x1 = x1; }
      else l.spans.push({ text: c, name, size: sz, bold, italic, color: col, x0, x1 });
    },
    endLine() { l.text = l.spans.map(s => s.text).join(""); if (l.text.trim()) b.lines.push(l); },
    endTextBlock() { if (b.lines.length) out.push(b); },
  });
  return out;
}

export function words(page) {
  const out = []; let w;
  const end = () => { if (w) out.push(w); w = null; };
  page.toStructuredText("preserve-whitespace").walk({
    beginLine: end, endLine: end,
    onChar(c, o, f, s, q) {
      if (/\s/.test(c)) return end();
      const r = [Math.min(q[0], q[4]), Math.min(q[1], q[3]), Math.max(q[2], q[6]), Math.max(q[5], q[7])];
      if (w && r[0] - w.r[2] > s * .6) end();
      if (w) { w.t += c; w.r = [w.r[0], Math.min(w.r[1], r[1]), r[2], Math.max(w.r[3], r[3])]; } else w = { t: c, r };
    },
  });
  end();
  return out;
}

// Lines of one row, and tables guessed from how short pieces of text line up.
export function rows(list) {
  const cells = [];
  for (const b of list) if (b.lines) for (const l of b.lines) if (Math.abs(l.dir[0]) > .9) cells.push({ box: l.box, text: l.text.replace(/\s+/g, " ").trim(), line: l, block: b });
  cells.sort((a, b) => a.box[1] + a.box[3] - b.box[1] - b.box[3]);
  const out = [];
  for (const c of cells) {
    const r = out.at(-1), mid = (c.box[1] + c.box[3]) / 2;
    if (r && mid < r.y1 - (r.y1 - r.y0) * .3 && !r.cells.some(k => c.box[0] < k.box[2] - 2 && c.box[2] > k.box[0] + 2)) { r.cells.push(c); r.y1 = Math.max(r.y1, Math.min(c.box[3], r.y1 + 3)); }
    else out.push({ y0: c.box[1], y1: c.box[3], cells: [c] });
  }
  for (const r of out) r.cells.sort((a, b) => a.box[0] - b.box[0]);
  return out;
}
export function tables(list) {
  const rs = rows(list), out = [];
  for (let i = 0; i < rs.length;) {
    let j = i, h = rs[i].y1 - rs[i].y0;
    if (rs[i].cells.length < 2) { i++; continue; }
    while (j + 1 < rs.length && rs[j + 1].y0 - rs[j].y1 < h * 2.2 && (rs[j + 1].cells.length > 1 || (rs[j + 2]?.cells.length > 1 && rs[j + 1].y0 - rs[j].y1 < h * .7))) j++;
    while (rs[j].cells.length < 2) j--;
    const part = rs.slice(i, j + 1), cells = part.flatMap(r => r.cells), len = cells.map(c => c.text.length).sort((a, b) => a - b);
    i = j + 1;
    if (part.length < 2 || len[len.length >> 1] > 34) continue;
    const cols = [];
    for (const c of [...cells].sort((a, b) => a.box[0] - b.box[0])) { const k = cols.at(-1); if (k && c.box[0] < k[1] - 1) k[1] = Math.max(k[1], c.box[2]); else cols.push([c.box[0], c.box[2]]); }
    if (cols.length < 2) continue;
    const grid = [];
    for (const r of part) {
      const row = Array(cols.length).fill("");
      for (const c of r.cells) { const k = cols.findIndex(q => c.box[0] < q[1] && c.box[2] > q[0]); row[k] = row[k] ? row[k] + " " + c.text : c.text; }
      if (r.cells.length === 1 && grid.length) grid.at(-1).forEach((v, k) => { if (row[k]) grid.at(-1)[k] = (v + " " + row[k]).trim(); }); else grid.push(row);
    }
    out.push({ box: [Math.min(...cols.map(c => c[0])), part[0].y0, Math.max(...cols.map(c => c[1])), part.at(-1).y1], grid, cols, lines: new Set(cells.map(c => c.line)) });
  }
  return out;
}
