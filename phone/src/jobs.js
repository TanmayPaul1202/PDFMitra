// Every tool of the phone app. run(id, files, opts, hooks) -> {files:[{name,data,mime}], notes, warnings, folder}
import mammoth from "mammoth";
import PptxGenJS from "pptxgenjs";
import { m, Fail, open, save, size, render, pagesFrom, somePages, esc, layoutHtml, toPdf, htmlBox, Pen, addPage, blocks, words, rows, tables, RGB, GRAY, A4 } from "./pdf.js";
import { NAMES, language } from "./translate.js";
import { writeDocx, writeXlsx, readXlsx, readPptx, unpack, MIME } from "./office.js";

const stem = n => n.replace(/\.[^.]{1,5}$/, "");
const out = (name, data) => ({ name, data, mime: MIME[name.split(".").pop()] });
const mb = n => n < 1024 * 1024 ? Math.max(1, Math.round(n / 1024)) + " KB" : (n / 1048576).toFixed(1) + " MB";
const list = a => (a.length === 1 ? "page " : "pages ") + a.slice(0, 6).map(i => i + 1).join(", ") + (a.length > 6 ? " and more" : "");
const HTML_CSS = "body{font-family:sans-serif;font-size:11pt;line-height:1.35}@page{margin:48pt}table{border-collapse:collapse;margin:6pt 0}td,th{border:.6pt solid #666;padding:3pt 5pt;vertical-align:top}h1{font-size:19pt}h2{font-size:15pt}h3{font-size:12.5pt}td p,th p{margin:0}p{margin:0 0 6pt}img{max-width:100%}pre{white-space:pre-wrap}.center{text-align:center}.right{text-align:right}.justify{text-align:justify}";

const J = {
  async photos(files, o, c) {
    const d = new m.PDFDocument();
    for (let i = 0; i < files.length; i++) {
      c.progress(i / files.length);
      const p = await c.image(files[i], 2600), [w, h] = o.size === "same" ? [p.w * .36, p.h * .36] : p.h >= p.w ? A4 : [A4[1], A4[0]];
      putPhoto(d, p, w, h, o.size === "same" ? 0 : 18);
    }
    return [out(stem(files[0].name) + (files.length > 1 ? " - photos" : "") + ".pdf", save(d))];
  },
  async scan(files, o, c) {
    const d = new m.PDFDocument();
    for (let i = 0; i < files.length; i++) {
      c.progress(i / files.length);
      const p = await c.scan(files[i], files[i].corners, o.look);
      putPhoto(d, p, ...(p.h >= p.w ? A4 : [A4[1], A4[0]]), 0);
    }
    if (o.read) await readPages(d, [...Array(files.length).keys()], o.lang, c);
    return [out(stem(files[0].name) + " - scan.pdf", save(d))];
  },
  async word([f], o, c) {
    const pack = unpack(f, "docx");
    const mark = p => {
      if (p.type !== "paragraph" || !["center", "right", "both"].includes(p.alignment)) return p;
      const a = p.alignment === "both" ? "justify" : p.alignment, h = /^(?:heading |title)(\d?)/i.exec(p.styleName || "");
      return p.numbering ? p : { ...p, styleId: null, styleName: `pm ${a} ${h ? h[1] || 1 : 0}` };
    };
    const map = ["center", "right", "justify"].flatMap(a => [`p[style-name='pm ${a} 0'] => p.${a}:fresh`, ...[1, 2, 3, 4].map(h => `p[style-name='pm ${a} ${h}'] => h${h}.${a}:fresh`)]);
    const buf = f.data.buffer.slice(f.data.byteOffset, f.data.byteOffset + f.data.byteLength);
    const src = typeof Buffer !== "undefined" && typeof window === "undefined" && typeof self === "undefined" ? { buffer: Buffer.from(f.data) } : { arrayBuffer: buf };
    let html;
    try { html = (await mammoth.convertToHtml(src, { styleMap: [...map, "p[style-name='Title'] => h1:fresh", "u => u"], transformDocument: mammoth.transforms._elements ? mammoth.transforms._elements(mark) : mammoth.transforms.paragraph(mark) })).value; }
    catch { throw new Fail("damaged", "This file is damaged", `“${f.name}” can't be read. Ask the sender for a new copy.`); }
    if (!html.replace(/<(?!img)[^>]+>/g, "").trim()) throw new Fail("empty", "This document is empty", "There is nothing to convert.");
    const sect = pack.xml("word/document.xml").getElementsByTagName("w:pgSz")[0], w = +(sect?.getAttribute("w:w") || 11906) / 20, h = +(sect?.getAttribute("w:h") || 16838) / 20;
    c.warn("The phone app keeps text, headings, tables and pictures. Fonts, headers and page breaks can differ from Word. Use the laptop app when the exact look matters.");
    return [out(stem(f.name) + ".pdf", htmlPdf(html, "", w, h, c))];
  },
  async slides([f], o, c) {
    const s = readPptx(f), d = new m.PDFDocument(), pics = new Map();
    s.slides.forEach((sl, i) => {
      c.progress(i / s.slides.length);
      const p = new Pen(d, addPage(d, s.w, s.h));
      if (sl.bg.toUpperCase() !== "#FFFFFF") p.rect([0, 0, s.w, s.h], { fill: sl.bg });
      for (const b of sl.items) {
        if (b.image) { let r = pics.get(b.key); if (r === undefined) { try { r = d.addImage(new m.Image(b.image)); } catch { r = null; s.skipped = true; } pics.set(b.key, r); } if (r) p.image(r, b.x, b.y, b.w, b.h, 1, b.rot); continue; }
        const box = [b.x, b.y, b.x + b.w, b.y + b.h];
        if (b.geom === "line") { if (b.line) p.draw(`${hex(b.line)} RG ${b.lw} w ${b.x} ${b.y} m ${b.x + b.w} ${b.y + b.h} l S`); }
        else if (b.fill || b.line) b.geom === "ellipse" ? p.draw(oval(box, b.fill, b.line, b.lw)) : p.rect(box, { fill: b.fill, stroke: b.line, width: b.lw });
        if (b.html) fitText(p, b);
      }
      p.done();
    });
    c.warn(s.skipped ? "Charts, SmartArt and some pictures were left out. Use the laptop app when the exact look matters." : "The phone app keeps text, shapes and pictures. Fonts and effects can differ from PowerPoint.");
    return [out(stem(f.name) + ".pdf", save(d))];
  },
  async sheet([f], o, c) {
    const sheets = readXlsx(f).filter(s => s.grid.length || s.chart); let html = "", cols = 1, chars = 0;
    for (const s of sheets) {
      const n = Math.max(1, ...s.grid.map(r => r?.length || 0)), used = new Set(); if (!s.grid.length) continue;
      cols = Math.max(cols, n);
      const wide = Array.from({ length: n }, (_, k) => Math.min(28, Math.max(3, ...s.grid.map(r => r?.[k]?.text.length || 0)))); chars = Math.max(chars, wide.reduce((a, b) => a + b, 0));
      html += `${sheets.length > 1 ? `<h2>${esc(s.name)}</h2>` : ""}<table>`;
      for (let r = 0; r < s.grid.length; r++) {
        html += "<tr>";
        for (let k = 0; k < n; k++) {
          if (used.has(r + ":" + k)) continue;
          const v = s.grid[r]?.[k], sp = s.spans[r + ":" + k];
          if (sp) for (let a = 0; a < sp[0]; a++) for (let b = 0; b < sp[1]; b++) used.add(r + a + ":" + (k + b));
          html += `<td${sp && sp[1] > 1 ? ` colspan="${Math.min(sp[1], n - k)}"` : ""}${sp && sp[0] > 1 ? ` rowspan="${sp[0]}"` : ""}${v?.align ? ` style="text-align:${/^(right|center)$/.test(v.align) ? v.align : "left"}"` : ""}>${v ? (v.bold ? `<b>${esc(v.text)}</b>` : esc(v.text)) : "&#160;"}</td>`;
        }
        html += "</tr>";
      }
      html += "</table>";
    }
    if (!html) throw new Fail("empty", "This spreadsheet is empty", "There is nothing to convert.");
    if (sheets.some(s => s.chart)) c.warn("Charts and pictures were left out. Use the laptop app to keep them.");
    const land = chars > 75 || cols > 7, w = land ? A4[1] : A4[0], fs = Math.max(4.5, Math.min(10, (w - 60) / (chars * .56 + cols * 1.2)));
    return [out(stem(f.name) + ".pdf", htmlPdf(html, `body{font-size:${fs}pt}td{padding:${fs * .25}pt ${fs * .45}pt}@page{margin:28pt}`, w, land ? A4[0] : A4[1], c))];
  },
  async html([f], o, c) {
    let t = new TextDecoder(/charset=["']?(windows-1252|iso-8859-1)/i.test(new TextDecoder("latin1").decode(f.data.slice(0, 2000))) ? "latin1" : "utf-8").decode(f.data);
    if (/^From |^MIME-Version|multipart\/related/m.test(t.slice(0, 600)) && !/<html/i.test(t.slice(0, 200))) t = fromMhtml(t);
    if (/<img[^>]+src=["']?(?!data:)/i.test(t)) c.warn("Pictures that are not inside the page file were left out.");
    t = t.replace(/<(script|style|noscript|svg|nav|iframe)\b[\s\S]*?<\/\1>/gi, "").replace(/<link[^>]*>/gi, "").replace(/<img[^>]+src=["']?(?!data:|["'])[^>]*>/gi, "");
    return [out(stem(f.name) + ".pdf", htmlPdf(t.replace(/^[\s\S]*<body[^>]*>|<\/body>[\s\S]*$/gi, ""), "", ...A4, c))];
  },

  async to_word([f], o, c) {
    const d = open(f), n = d.countPages(); if (o.read) await readScans(d, o.lang, c);
    const [w, h] = size(d.loadPage(0)), items = []; let any = false;
    for (let i = 0; i < n; i++) {
      c.progress(i / n); if (i) items.push({ page: true });
      const pg = d.loadPage(i), [pw, ph] = size(pg), bs = evenOcr(blocks(pg, true)), tb = tables(bs), got = [];
      for (const t of tb) got.push([t.box[1], { table: t.grid, size: [...t.lines][0].spans[0].size }]);
      const text = bs.filter(b => b.lines).map(b => ({ ...b, lines: b.lines.filter(l => !tb.some(t => t.lines.has(l))) })).filter(b => b.lines.length);
      const L = Math.min(...text.map(b => b.box[0])), R = Math.max(...text.map(b => b.box[2]));
      for (const b of text) for (const g of paras(b)) {
        const x0 = Math.min(...g.map(l => l.box[0])), x1 = Math.max(...g.map(l => l.box[2])), lh = x0 - 0, rh = pw - x1;
        const align = Math.abs(lh - rh) < 12 && lh > L + 25 ? "center" : x0 > pw * .5 && Math.abs(x1 - R) < 8 ? "right" : null, runs = [];
        g.forEach((l, k) => l.spans.forEach((s, q) => { let t = s.text; if (q === l.spans.length - 1 && k < g.length - 1) t = /[a-z]-\s*$/.test(t) ? t.replace(/-\s*$/, "") : t.replace(/\s*$/, " "); runs.push({ text: t, bold: s.bold, italic: s.italic, size: Math.round(s.size * 2) / 2, color: s.color, font: /helv|arial|sans/i.test(s.name) ? "Arial" : /times|serif|roman/i.test(s.name) ? "Times New Roman" : /cour|mono/i.test(s.name) ? "Courier New" : null }); }));
        got.push([g[0].box[1], { runs, align }]); any = true;
      }
      const covers = text.length > 0;
      for (const b of bs) if (b.image && !(covers && (b.box[2] - b.box[0]) * (b.box[3] - b.box[1]) > pw * ph * .8)) { const p = picture(b.image); if (p && b.box[2] - b.box[0] > 8) got.push([b.box[1], { image: p.data, ext: p.ext, w: b.box[2] - b.box[0], h: b.box[3] - b.box[1] }]); }
      items.push(...got.sort((a, b) => a[0] - b[0]).map(g => g[1]));
      if (tb.length) any = true;
    }
    if (!any) c.warn("No text was found, so the pages came in as pictures.");
    return [out(stem(f.name) + ".docx", writeDocx(items, { w, h }))];
  },
  async to_slides([f], o, c) {
    const d = open(f), n = d.countPages(), [w, h] = size(d.loadPage(0)), k0 = Math.min(1, 3900 / Math.max(w, h)), show = new PptxGenJS(), pics = [], I = 72;
    show.defineLayout({ name: "P", width: w * k0 / I, height: h * k0 / I }); show.layout = "P";
    for (let i = 0; i < n; i++) {
      c.progress(i / n);
      const pg = d.loadPage(i), [pw, ph] = size(pg), bs = blocks(pg), s = show.addSlide(), k = Math.min(w / pw, h / ph) * k0, dx = (w * k0 - pw * k) / 2, dy = (h * k0 - ph * k) / 2;
      if (!bs.length) pics.push(i);
      for (const b of bs) { const a = pg.createAnnotation("Redact"); a.setRect(b.box); }
      if (bs.length) pg.applyRedactions(false, 0, 0, 0);
      const pix = render(pg, Math.min(2, 2400 / Math.max(pw, ph)), false);
      s.addImage({ data: "image/png;base64," + b64(pix.asPNG()), x: dx / I, y: dy / I, w: pw * k / I, h: ph * k / I }); pix.destroy();
      for (const r of bs.flatMap(b => groups(b))) {
        const x0 = Math.min(...r.map(l => l.box[0])), y0 = Math.min(...r.map(l => l.box[1])), x1 = Math.max(...r.map(l => l.box[2])), y1 = Math.max(...r.map(l => l.box[3]));
        s.addText(r.flatMap((l, j) => l.spans.map((q, z) => ({ text: q.text.replace(/[\x00-\x1f]/g, ""), options: { fontSize: Math.max(1, Math.round(q.size * k * 10) / 10), bold: q.bold, italic: q.italic, color: q.color.slice(1), fontFace: /cour|mono/i.test(q.name) ? "Courier New" : /times|serif|roman/i.test(q.name) ? "Times New Roman" : "Arial", breakLine: z === l.spans.length - 1 && j < r.length - 1 } }))),
          { x: (dx + x0 * k) / I, y: (dy + y0 * k) / I, w: ((x1 - x0) * k * 1.08 + 6) / I, h: (y1 - y0) * k / I, margin: 0, valign: "top" });
      }
    }
    if (pics.length) c.warn(`Scanned ${list(pics)} came in as a picture. Use “Read scanned PDF” first to select its text.`);
    return [out(stem(f.name) + ".pptx", new Uint8Array(await show.write({ outputType: "arraybuffer" })))];
  },
  async to_excel([f], o, c) {
    const d = open(f), n = d.countPages(), sheets = [], loose = [], empty = [];
    for (let i = 0; i < n; i++) {
      c.progress(i / n); const bs = blocks(d.loadPage(i)); if (!bs.length) { empty.push(i); continue; }
      const t = tables(bs); t.forEach((q, k) => sheets.push({ name: `Page ${i + 1}${t.length > 1 ? " table " + (k + 1) : ""}`, rows: q.grid }));
      loose.push({ name: `Page ${i + 1}`, rows: rows(bs).map(r => r.cells.map(k => k.text)) });
    }
    if (!loose.length) throw new Fail("scan", "This PDF is a scan", "Use “Read scanned PDF” first, then convert the new file.");
    if (empty.length) c.warn(`No text on ${list(empty)}.`);
    if (!sheets.length) c.warn("No tables were found, so all the text was put in rows.");
    else c.note("Check the columns. The app works them out from how the words line up");
    return [out(stem(f.name) + ".xlsx", writeXlsx(sheets.length ? sheets : loose))];
  },
  async to_jpg([f], o, c) {
    const d = open(f), n = d.countPages(), res = [];
    if (o.what === "inside") {
      const seen = new Set();
      for (let i = 1; i < d.countObjects(); i++) {
        c.progress(i / d.countObjects()); const x = imageAt(d, i); if (!x || x.w < 24 || x.h < 24 || seen.has(i)) continue;
        try { const p = picture(d.loadImage(x.obj)); if (p) res.push(out(`${stem(f.name)} - picture ${res.length + 1}.${p.ext}`, p.data)); } catch {}
      }
      if (!res.length) throw new Fail("none", "There are no pictures inside this PDF", "Choose “Each page as a picture” instead.");
    } else for (const i of somePages(o.pages, n)) { c.progress(i / n); const p = d.loadPage(i), [w, h] = size(p), px = render(p, Math.min(+o.dpi / 72, 6000 / Math.max(w, h))); res.push(out(`${stem(f.name)} - page ${i + 1}.jpg`, px.asJPEG(88).slice())); px.destroy(); }
    if (res.length > 1) c.folder = stem(f.name) + " - pictures";
    return res;
  },
  async to_md([f], o, c) {
    const d = open(f), n = d.countPages(), pg = [...Array(n).keys()].map(i => blocks(d.loadPage(i))), sizes = {}, parts = [], empty = [];
    for (const s of pg.flat().flatMap(b => b.lines.flatMap(l => l.spans))) sizes[Math.round(s.size)] = (sizes[Math.round(s.size)] || 0) + s.text.length;
    const body = +Object.entries(sizes).sort((a, b) => b[1] - a[1])[0]?.[0] || 11, heads = Object.keys(sizes).map(Number).filter(s => s > body * 1.15).sort((a, b) => b - a).slice(0, 4);
    pg.forEach((bs, i) => {
      if (!bs.length) return empty.push(i);
      const tb = tables(bs), got = tb.map(t => [t.box[1], t.grid.map((r, k) => "| " + r.map(v => v.replace(/\|/g, "\\|")).join(" | ") + " |" + (k ? "" : "\n|" + " --- |".repeat(r.length))).join("\n")]);
      for (const b of bs) for (const g of paras({ ...b, lines: b.lines.filter(l => !tb.some(t => t.lines.has(l))) })) {
        const text = g.map(l => l.spans.map(s => s.bold && s.text.trim() && g.some(q => q.spans.some(z => !z.bold && z.text.trim())) ? s.text.replace(/^(\s*)(.*?)(\s*)$/, "$1**$2**$3") : s.text).join("").trim()).join(" ").replace(/([a-z])- (?=[a-z])/g, "$1").replace(/\s+/g, " ").trim(), k = heads.indexOf(Math.round(g[0].spans[0].size));
        if (text) got.push([g[0].box[1], k >= 0 ? "#".repeat(k + 1) + " " + text : text.replace(/^[•●▪◦‣]\s*/, "- ")]);
      }
      parts.push(...got.sort((a, b) => a[0] - b[0]).map(g => g[1]));
    });
    if (!parts.length) throw new Fail("scan", "This PDF is a scan", "Use “Read scanned PDF” first, then convert the new file.");
    if (empty.length) c.warn(`No text on ${list(empty)}.`);
    return [out(stem(f.name) + ".md", new TextEncoder().encode(parts.join("\n\n") + "\n"))];
  },

  async merge(files, o, c) {
    if (files.length < 2) throw new Fail("count", "Add at least two PDFs", "They are joined in the order of the list.");
    const d = new m.PDFDocument();
    files.forEach((f, i) => { c.progress(i / files.length); const s = open(f); try { s.bake(false, true); } catch {} const g = d.newGraftMap(); for (let k = 0; k < s.countPages(); k++) g.graftPage(-1, s, k); });
    return [out(stem(files[0].name) + " - merged.pdf", save(d))];
  },
  async split([f], o, c) {
    const n = open(f).countPages(), g = o.how === "each" ? [...Array(n).keys()].map(i => [i]) : o.how === "every" ? Array.from({ length: Math.ceil(n / o.every) }, (_, i) => Array.from({ length: Math.min(+o.every, n - i * o.every) }, (_, k) => i * o.every + k)) : pagesFrom(o.pages, n);
    if (!g.length) throw new Fail("pages", "Which pages?", "Write them like this: 1-3, 5, 8-10");
    if (g.length > 1) c.folder = stem(f.name) + " - split";
    return g.map((p, i) => { c.progress(i / g.length); return out(`${stem(f.name)} - ${p.length > 1 ? `pages ${p[0] + 1}-${p.at(-1) + 1}` : `page ${p[0] + 1}`}.pdf`, only(f, p)); });
  },
  async remove([f], o) {
    const n = open(f).countPages(), gone = new Set(o.picked);
    if (!gone.size) throw new Fail("pages", "Which pages?", "Tap the pages you want to remove.");
    if (gone.size === n) throw new Fail("pages", "That would remove every page", "Leave at least one page.");
    return [out(stem(f.name) + " - pages removed.pdf", only(f, [...Array(n).keys()].filter(i => !gone.has(i))))];
  },
  async extract([f], o) {
    if (!o.picked?.length) throw new Fail("pages", "Which pages?", "Tap the pages you want to keep.");
    return [out(stem(f.name) + " - some pages.pdf", only(f, [...o.picked].sort((a, b) => a - b)))];
  },
  async organise([f], o) {                                  // o.order: [{page, turn}]
    if (!o.order?.length) throw new Fail("pages", "No pages are left", "Leave at least one page.");
    return [out(stem(f.name) + " - organised.pdf", only(f, o.order.map(k => k.page), o.order.map(k => k.turn)))];
  },
  async rotate([f], o) {                                    // o.turns: {page: degrees}
    const d = open(f), t = Object.entries(o.turns || {}).filter(([, v]) => v % 360);
    if (!t.length) throw new Fail("choice", "Nothing is turned yet", "Tap a page to turn it, or turn all pages.");
    for (const [i, v] of t) turn(d, +i, v);
    return [out(stem(f.name) + " - rotated.pdf", save(d))];
  },
  async crop([f], o, c) {
    const it = o.items?.at(-1); if (!it) throw new Fail("choice", "Draw the part to keep", "Drag a box on the page first.");
    const d = open(f), [w, h] = size(d.loadPage(it.page)), k = [it.rect[0] / w, it.rect[1] / h, it.rect[2] / w, it.rect[3] / h];
    for (const i of o.all ? [...Array(d.countPages()).keys()] : [it.page]) {
      const p = d.loadPage(i), [a, b] = size(p), r = m.Rect.transform([k[0] * a, k[1] * b, k[2] * a, k[3] * b], m.Matrix.invert(p.getTransform())), box = d.newArray(); r.forEach(v => box.push(v)); p.getObject().put("CropBox", box);
    }
    c.note("The cut parts are hidden, not deleted. Use “Redact PDF” for private details");
    return [out(stem(f.name) + " - cropped.pdf", save(d))];
  },
  async compress([f], o, c) {
    const [side, q] = { light: [2400, 82], normal: [1600, 68], strong: [1000, 48] }[o.level], d = open(f), before = f.data.length;
    for (let i = 1, n = d.countObjects(); i < n; i++) {
      c.progress(i / n * .9); const x = imageAt(d, i);
      if (!x || x.mask || x.bits === 1) continue;
      try {
        const raw = x.obj.readRawStream().getLength(), im = d.loadImage(x.obj), k = Math.min(1, side / Math.max(x.w, x.h)); if (raw < 6000) continue;
        const gray = im.getColorSpace()?.isGray(), w = Math.round(x.w * k), h = Math.round(x.h * k), px = new m.Pixmap(gray ? GRAY : RGB, [0, 0, w, h], false); px.clear(255);
        const dev = new m.DrawDevice(m.Matrix.identity, px); dev.fillImage(im, [w, 0, 0, h, 0, 0], 1); dev.close();
        const jpg = px.asJPEG(q).slice(); px.destroy();
        if (jpg.length > raw * .92) continue;
        for (const key of ["DecodeParms", "Decode", "Intent"]) x.obj.delete(key);
        x.obj.writeRawStream(jpg);
        for (const [a, v] of [["Filter", "DCTDecode"], ["ColorSpace", gray ? "DeviceGray" : "DeviceRGB"]]) x.obj.put(a, d.newName(v));
        x.obj.put("Width", w); x.obj.put("Height", h); x.obj.put("BitsPerComponent", 8);
      } catch {}                                              // one odd picture shouldn't stop the rest
    }
    try { d.subsetFonts(); } catch {}
    const data = save(d, "compress-fonts,compress-images,objstms=yes");
    if (data.length >= before * .98) throw new Fail("small", "This file is already about as small as it can get", o.level === "strong" ? "No new file was made." : "No new file was made. You can try the “Smallest file” setting.");
    c.note(`${mb(before)} is now ${mb(data.length)}`);
    return [out(stem(f.name) + " - compressed.pdf", data)];
  },
  async repair([f], o, c) {
    const d = open(f), broken = d.wasRepaired(), good = [], n = d.countPages();
    for (let i = 0; i < n; i++) { c.progress(i / n); try { render(d.loadPage(i), .2).destroy(); good.push(i); } catch {} }
    if (!good.length) throw new Fail("damaged", "This file can't be repaired", "Download it again, or ask the sender for a new copy.");
    if (good.length < n) { d.rearrangePages(good); c.warn(`${n - good.length} of the pages could not be saved.`); }
    c.note(broken ? `Recovered ${good.length} page${good.length > 1 ? "s" : ""}` : "No damage was found. This is a clean copy");
    return [out(stem(f.name) + " - repaired.pdf", save(d))];
  },

  async edit([f], o, c, name = " - edited") {
    const d = open(f), items = o.items || [], hit = new Set(), pens = {}, terms = (o.find || "").split(",").map(s => s.trim()).filter(Boolean);
    const pen = i => pens[i] ||= new Pen(d, d.loadPage(i));
    for (const it of items) if (it.type === "redact") { d.loadPage(it.page).createAnnotation("Redact").setRect(it.rect); hit.add(it.page); }
    if (terms.length) {
      let n = 0; const blank = [];
      for (let i = 0; i < d.countPages(); i++) { const p = d.loadPage(i); if (!words(p).length) blank.push(i); for (const t of terms) for (const q of p.search(t, "ignore-case")) { for (const k of q) { const y0 = Math.min(k[1], k[3]), y1 = Math.max(k[5], k[7]), in_ = (y1 - y0) * .22; p.createAnnotation("Redact").setRect([Math.min(k[0], k[4]) + .3, y0 + in_, Math.max(k[2], k[6]) - .3, y1 - in_]); }; hit.add(i); n++; } }
      c.note(n ? `Removed ${n} match${n > 1 ? "es" : ""} for ${terms.join(", ")}` : `No matches for ${terms.join(", ")}`);
      if (blank.length) c.warn(`Scanned ${list(blank)} can't be searched. Cover the words there by hand.`);
    }
    if (!items.length && !hit.size) throw new Fail("choice", "Nothing to save yet", terms.length ? "None of those words are in this file." : "Add something to a page first.");
    for (const i of hit) d.loadPage(i).applyRedactions(true, m.PDFPage.REDACT_IMAGE_PIXELS, m.PDFPage.REDACT_LINE_ART_REMOVE_IF_TOUCHED, m.PDFPage.REDACT_TEXT_REMOVE);
    if (hit.size) { d.getTrailer().delete("Info"); d.getTrailer().get("Root").delete("Metadata"); }     // hidden copies of the text
    for (const it of items) if (it.type === "fill") {
      const w = d.loadPage(it.page).getWidgets()[it.index]; if (!w) continue;
      if (w.isText()) w.setTextValue(it.value); else if (w.isChoice()) w.setChoiceValue(it.value); else if ((w.getValue() !== "Off") !== !!it.value) w.toggle();
      w.update();
    }
    for (const it of items) {
      const r = it.rect, col = it.color || "#000000", wd = it.width || 2;
      if (it.type === "text") { const p = pen(it.page), w = Math.max(40, r[2] - r[0]) + 6; p.html(`<p>${esc(it.text).replace(/\n/g, "<br/>")}</p>`, r[0], r[1], w, Math.max(it.size * 1.6 * (it.text.split("\n").length + 1), r[3] - r[1] + it.size * 2), `p{font-size:${it.size}pt;line-height:1.2;color:${col};font-weight:${it.bold ? "bold" : "normal"}}`); }
      else if (it.type === "image") pen(it.page).image(d.addImage(new m.Image(it.data)), r[0], r[1], r[2] - r[0], r[3] - r[1]);
      else if (it.type === "box") pen(it.page).rect(r, { stroke: col, width: wd });
      else if (it.type === "oval") pen(it.page).draw(oval(r, null, col, wd));
      else if (it.type === "highlight") pen(it.page).rect(r, { fill: col, alpha: .55, mode: "Multiply" });
      else if (it.type === "cover") pen(it.page).rect(r, { fill: "#FFFFFF" });
      else if (it.type === "line" || it.type === "draw") pen(it.page).draw(`1 J 1 j ${hex(col)} RG ${wd} w ${it.points.map((p, i) => `${p[0].toFixed(2)} ${p[1].toFixed(2)} ${i ? "l" : "m"}`).join(" ")}${it.points.length === 1 ? ` ${it.points[0][0] + .1} ${it.points[0][1]} l` : ""} S`);
    }
    Object.values(pens).forEach(p => p.done());
    return [out(stem(f.name) + name + ".pdf", save(d))];
  },
  sign: (f, o, c) => J.edit(f, o, c, " - signed"),
  forms: (f, o, c) => J.edit(f, o, c, " - filled"),
  redact: (f, o, c) => J.edit(f, o, c, " - redacted"),
  async watermark([f], o, c) {
    const d = open(f), a = o.angle === "45" ? 45 : 0, S = 600; let stamp, img, ratio;
    if (o.kind === "image") { if (!o.image) throw new Fail("choice", "Choose a picture", "Pick the logo or picture first."); const p = await c.image(o.image, 1200, true); img = d.addImage(new m.Image(p.data)); ratio = p.h / p.w; }
    else {
      if (!o.text?.trim()) throw new Fail("choice", "Write the watermark text", "For example: Draft");
      const fs = Math.min(150, S * 1.55 / Math.max(3, [...o.text].length)), w = S * 1.4, d1 = toPdf(htmlBox(`<p>${esc(o.text)}</p>`, w, fs * 1.5, `p{font-size:${fs}pt;font-weight:bold;text-align:center;color:${o.color}}`)); stamp = [d1, w, fs * 1.5];
    }
    for (const i of somePages(o.pages, d.countPages())) {
      const pg = d.loadPage(i), [W, H] = size(pg), p = new Pen(d, pg), al = o.strength / 100, spots = [], w = W * (o.place === "tile" ? .28 : o.place === "middle" ? .75 : .3);
      if (o.place === "tile") for (let y = W / 6; y < H; y += W / 3) for (let x = W / 6; x < W; x += W / 3) spots.push([x, y]);
      else { const e = 20 + w * (a ? .36 : .12); spots.push({ middle: [W / 2, H / 2], top: [W - w / 2 - 20, e], bottom: [W - w / 2 - 20, H - e] }[o.place]); }
      for (const [x, y] of spots) {
        if (img) { p.image(img, x - w / 2, y - w * ratio / 2, w, w * ratio, al, a); continue; }
        const k = w / S * (a ? .95 : 1); p.ops += "q " + p.alpha(al);
        p.form(stamp[0], 0, (sw, sh) => m.Matrix.concat(m.Matrix.concat([k, 0, 0, k, -sw * k / 2, -sh * k / 2], m.Matrix.rotate(-a)), m.Matrix.translate(x, y))); p.ops += "Q\n";
      }
      p.done();
    }
    return [out(stem(f.name) + " - watermark.pdf", save(d))];
  },
  async numbers([f], o) {
    const d = open(f), pg = somePages(o.pages, d.countPages()), last = +o.start + pg.length - 1, [v, h] = o.place.split(" ");
    pg.forEach((i, k) => {
      const n = +o.start + k, text = { 1: `${n}`, p: `Page ${n}`, of: `Page ${n} of ${last}`, "-": `- ${n} -` }[o.style], page = d.loadPage(i), [W, H] = size(page), p = new Pen(d, page);
      p.html(`<p>${text}</p>`, 36, v === "top" ? 16 : H - 16 - o.size * 1.4, W - 72, o.size * 2, `p{font-size:${o.size}pt;line-height:1.2;text-align:${{ left: "left", middle: "center", right: "right" }[h]}}`); p.done();
    });
    return [out(stem(f.name) + " - numbered.pdf", save(d))];
  },
  async protect([f], o, c) {
    if ((o.new || "").length < 4) throw new Fail("choice", "Use a longer password", "Write at least 4 letters or numbers.");
    if (o.new !== o.again) throw new Fail("choice", "The two passwords are different", "Type the same password in both boxes.");
    if (/[,=]/.test(o.new)) throw new Fail("choice", "Leave out , and =", "Other letters, numbers and signs are fine.");
    const d = open(f); c.note("Keep the password safe. Nobody can open the new file without it");
    return [out(stem(f.name) + " - protected.pdf", save(d, `encrypt=aes-256,user-password=${o.new},owner-password=${o.new}`))];
  },
  async unlock([f]) {
    const d = open(f), locked = d.wasLocked || !d.getTrailer().get("Encrypt").isNull();
    if (!locked) throw new Fail("none", "This file has no password", "You can already open it.");
    return [out(stem(f.name) + " - unlocked.pdf", save(d))];
  },

  async ocr([f], o, c) {
    const d = open(f), pg = [...Array(d.countPages()).keys()].filter(i => o.all || scanned(d.loadPage(i)));
    if (!pg.length) throw new Fail("none", "This PDF already has text you can select", "Turn on “Read every page again” if the text is wrong.");
    const text = await readPages(d, pg, o.lang, c);
    if (!text.trim()) throw new Fail("none", "No text was found", "Check the language, or try a sharper scan.");
    c.note(`Read ${pg.length} page${pg.length > 1 ? "s" : ""}. You can now search and copy the text`);
    return [out(stem(f.name) + " - searchable.pdf", save(d))];
  },
  async compare(files, o, c) {
    if (files.length !== 2) throw new Fail("count", "Add exactly two PDFs", "Put the older one first.");
    const ds = files.map(open), W = ds.map(d => [...Array(d.countPages()).keys()].flatMap(i => words(d.loadPage(i)).map(w => ({ ...w, i }))));
    if (!W[0].length || !W[1].length) throw new Fail("scan", "One of these files is a scan", "Use “Read scanned PDF” on it first.");
    const [gone, added] = diff(W[0].map(w => w.t), W[1].map(w => w.t)), pens = [{}, {}];
    [[0, gone, "#E5402F"], [1, added, "#1AA65A"]].forEach(([k, idx, col]) => { for (const q of idx) { const w = W[k][q]; (pens[k][w.i] ||= new Pen(ds[k], ds[k].loadPage(w.i))).rect(w.r, { fill: col, alpha: .35 }); } Object.values(pens[k]).forEach(p => p.done()); });
    const fresh = ds.map(d => open({ name: "x", data: save(d) })), d = new m.PDFDocument(), n = Math.max(...fresh.map(q => q.countPages()));
    for (let i = 0; i < n; i++) {
      c.progress(i / n); const s = fresh.map(q => i < q.countPages() ? size(q.loadPage(i)) : null), [a, b] = [s[0] || s[1], s[1] || s[0]], p = new Pen(d, addPage(d, a[0] + b[0] + 30, Math.max(a[1], b[1]) + 40)), x = [10, 20 + a[0]];
      [["Older file: words removed or changed are red", a], ["Newer file: words added or changed are green", b]].forEach(([t, z], k) => { p.html(`<p>${t}</p>`, x[k], 8, z[0], 24, "p{font-size:11pt}"); if (s[k]) p.formIn(fresh[k], i, x[k], 30, ...z); p.rect([x[k], 30, x[k] + z[0], 30 + z[1]], { stroke: "#B3B3B3", width: .5 }); });
      p.done();
    }
    c.note(gone.length + added.length ? `${gone.length} words removed or changed, ${added.length} words added or changed` : "The words are the same in both files");
    return [out(stem(files[1].name) + " - compared.pdf", save(d))];
  },
  async translate([f], o, c) {                               // the translation goes where the old text was, in the same size and colour
    const d = open(f), want = o.to || "hi", chosen = somePages(o.pages, d.countPages()), scans = new Set(chosen.filter(i => scanned(d.loadPage(i)))), jobs = [], all = {}; let found = 0;
    if (scans.size && o.read) await readPages(d, [...scans], o.lang || "eng", c);
    for (const i of chosen) for (const lines of all[i] = pieces(d.loadPage(i))) {
      found++; const text = lines.map(l => l.text.trim()).join(" ").replace(/([a-z])- (?=[a-z])/g, "$1").replace(/\s+/g, " "), mark = text.match(BULLET)?.[0] || "", body = text.slice(mark.length), have = language(body.replace(/\S+@\S+|https?:\/\/\S+|www\.\S+/g, ""));
      if (scans.has(i) && !/[A-Za-z]{3}|[\u0900-\u0aff]{2}/.test(body)) continue;      // lines of a table, misread as letters
      if (have && have !== want) jobs.push({ i, lines, mark: mark.trim(), body, have });
    }
    if (!jobs.length) throw found ? new Fail("none", `This PDF is already in ${NAMES[want]}`, "Choose another language to translate into.") : new Fail("none", "No readable text was found", "If this is a scan, switch on “Read text in scanned pages”.");
    let done = 0; for (const have of new Set(jobs.map(j => j.have))) { const mine = jobs.filter(j => j.have === have), got = await c.translate(mine.map(j => j.body), have, want, v => c.progress((done + v * mine.length) / jobs.length, `Translating from ${NAMES[have]}`)); mine.forEach((j, k) => j.out = got[k]); done += mine.length; }
    const small = new Set();
    for (const i of new Set(jobs.map(j => j.i))) {
      const page = d.loadPage(i), [W, H] = size(page), scan = scans.has(i), mine = jobs.filter(j => j.i === i), boxes = all[i].flat().map(l => l.box), shot = scan ? render(page, 1) : null, covers = [];
      for (const j of mine) for (const l of j.lines) { const [a, b, x, y] = l.box, h = y - b; if (scan) { const r = [a - 2, b - h * .12, x + 2, y + h * .28]; covers.push([r, paper(shot, r)]); } else page.createAnnotation("Redact").setRect([a, b + h * .22, x, y - h * .22]); }
      if (!scan) page.applyRedactions(false, m.PDFPage.REDACT_IMAGE_NONE, m.PDFPage.REDACT_LINE_ART_NONE, m.PDFPage.REDACT_TEXT_REMOVE);
      else for (const [r] of covers) page.createAnnotation("Redact").setRect(r);
      if (scan) page.applyRedactions(false, m.PDFPage.REDACT_IMAGE_PIXELS, m.PDFPage.REDACT_LINE_ART_NONE, m.PDFPage.REDACT_TEXT_REMOVE); shot?.destroy();
      const pen = new Pen(d, d.loadPage(i)); for (const [r, col] of covers) pen.rect(r, { fill: col });
      for (const j of mine) {
        const n = j.lines.length, r = [0, 1, 2, 3].map(k => Math[k < 2 ? "min" : "max"](...j.lines.map(l => l.box[k]))), look = j.lines[0].spans.slice().sort((a, b) => b.text.length - a.text.length)[0];
        const mid = n < 4 && Math.abs(r[0] + r[2] - W) < 12 && r[0] > W * .15;
        const beside = boxes.filter(b => b[0] >= r[2] - 1 && b[1] < r[3] && b[3] > r[1]).map(b => b[0]), below = boxes.filter(b => b[1] >= r[3] - 2 && b[0] < r[2] && b[2] > r[0]).map(b => b[1]);
        let right = Math.min(...beside, Math.max(r[2], W - Math.max(30, Math.min(r[0], 72)))) - 2; const foot = Math.max(Math.min(...below, H - 18), r[3] + 1), left = mid ? W - right : r[0];
        if (n > 1 && !mid) right = Math.max(r[2] + 2, Math.min(right, r[2] + (r[2] - r[0]) * .05));
        const w = Math.max(12, right - left), full = scan ? j.lines.reduce((s, l) => s + l.box[3] - l.box[1], 0) / n * .95 : look.size, body = `<p>${esc((j.mark + " " + j.out).trim())}</p>`; let sz = full, doc;
        for (;;) { doc = htmlBox(body, w, foot - r[1] + 1, `p{font-size:${sz.toFixed(2)}pt;line-height:1.2;color:${scan ? "#000000" : look.color};font-weight:${look.bold ? "bold" : "normal"};text-align:${mid ? "center" : "left"}}`); if (doc.countPages() < 2 || sz < 3) break; sz *= .93; }
        if (sz < full * .7) small.add(i); const ready = toPdf(doc); ready.subsetFonts(); pen.form(ready, 0, () => [1, 0, 0, 1, left, r[1]]);
      }
      pen.done();
    }
    if (small.size) c.warn(`The translation is longer than the space on ${list([...small])}, so the letters there are small.`); if (scans.size && !o.read) c.warn(`Scanned ${list([...scans])} stayed as they are.`);
    c.note("Translated on this phone. Check names, numbers and important sentences");
    return [out(`${stem(f.name)} - ${NAMES[want]}.pdf`, save(d))];
  },
  async points([f], o, c) {
    const d = open(f), sents = [];
    for (let i = 0; i < d.countPages(); i++) for (const b of blocks(d.loadPage(i))) for (const s of b.lines.map(l => l.text.trim()).join(" ").replace(/([a-z])- (?=[a-z])/g, "$1").replace(/\s+/g, " ").split(/(?<=[.!?।])\s+(?=\S)/)) { const n = s.split(" ").length; if (n >= 6 && n <= 60) sents.push([i, s.trim()]); }
    if (sents.length < 3) throw new Fail("none", "There isn't enough text to pick from", "If this PDF is a scan, use “Read scanned PDF” first.");
    const norm = sents.map(([, s]) => new Set((s.toLowerCase().match(/[\p{L}\p{M}]{3,}/gu) || []).filter(w => !STOP.has(w)))), freq = {}; for (const w of norm.flatMap(s => [...s])) freq[w] = (freq[w] || 0) + 1;
    const score = norm.map(s => s.size ? [...s].reduce((n, w) => n + freq[w], 0) / (s.size + 4) : 0), pick = [];
    for (const k of [...sents.keys()].sort((a, b) => score[b] - score[a])) { if (pick.length >= +o.count) break; if (pick.every(j => [...norm[k]].filter(w => norm[j].has(w)).length < .6 * Math.max(1, norm[k].size))) pick.push(k); }
    pick.sort((a, b) => a - b); c.note("These are sentences copied from your file, chosen by how often their ideas repeat");
    c.text = pick.map(k => `${sents[k][1]} (page ${sents[k][0] + 1})`);
    return [out(stem(f.name) + " - summary.docx", writeDocx([{ head: 1, runs: [{ text: "Summary: " + stem(f.name) }] }, ...c.text.map(t => ({ bullet: true, runs: [{ text: t }] }))]))];
  },
  async workflow([f], o, c) {
    if (!o.steps?.length) throw new Fail("choice", "Add a step", "Choose what to do with the file.");
    let cur = [f], res;
    for (const [i, s] of o.steps.entries()) {
      const sub = Object.create(c, { progress: { value: p => c.progress((i + p) / o.steps.length) } });
      res = await J[s.id](cur, s.opts, sub); if (sub.folder) c.folder = sub.folder;
      cur = [{ ...res[0] }];
    }
    return res.map((r, i) => res.length > 1 ? r : out(stem(f.name) + " - finished." + r.name.split(".").pop(), r.data));
  },
};

// ---- helpers
const hex = c => [1, 3, 5].map(i => (parseInt(c.slice(i, i + 2), 16) / 255).toFixed(3)).join(" ");
const b64 = u => { let s = ""; for (let i = 0; i < u.length; i += 32768) s += String.fromCharCode(...u.subarray(i, i + 32768)); return btoa(s); };
function oval(r, fill, line, w) {
  const [cx, cy, a, b] = [(r[0] + r[2]) / 2, (r[1] + r[3]) / 2, (r[2] - r[0]) / 2, (r[3] - r[1]) / 2], k = .5523, p = (...v) => v.map(n => n.toFixed(2)).join(" ");
  return `${fill ? hex(fill) + " rg " : ""}${line ? hex(line) + " RG " + w + " w " : ""}${p(cx + a, cy)} m ${p(cx + a, cy + b * k, cx + a * k, cy + b, cx, cy + b)} c ${p(cx - a * k, cy + b, cx - a, cy + b * k, cx - a, cy)} c ${p(cx - a, cy - b * k, cx - a * k, cy - b, cx, cy - b)} c ${p(cx + a * k, cy - b, cx + a, cy - b * k, cx + a, cy)} c h ${fill && line ? "B" : fill ? "f" : "S"}`;
}
function putPhoto(d, p, w, h, margin) {
  const k = Math.min((w - 2 * margin) / p.w, (h - 2 * margin) / p.h), pen = new Pen(d, addPage(d, w, h));
  pen.image(d.addImage(new m.Image(p.data)), (w - p.w * k) / 2, (h - p.h * k) / 2, p.w * k, p.h * k); pen.done();
}
function htmlPdf(html, css, w, h, c) {
  const d = layoutHtml(`<html><head><style>${HTML_CSS}${css}</style></head><body>${html}</body></html>`, w, h, 11);
  return save(toPdf(d, c.progress));
}
function fitText(p, b) {
  const pad = b.table ? 0 : 5, w = Math.max(20, b.w - 2 * pad), css = "table{border-collapse:collapse;width:100%}td{border:.6pt solid #888;padding:3pt}p{line-height:1.15}"; let k = 1, d, used = 0;
  for (; k > .35; k *= .9) {
    d = htmlBox(b.html, w / k, 4000, css); const st = d.loadPage(0).toStructuredText(""); used = 0; st.walk({ beginLine(r) { used = Math.max(used, r[3]); } });
    if (used * k <= b.h * 1.06 + 4 || b.table) break;
  }
  const pdf = toPdf(d), y = b.valign === "ctr" ? b.y + (b.h - used * k) / 2 : b.valign === "b" ? b.y + b.h - used * k - 3 : b.y + (b.table ? 0 : 3);
  const mat = [k, 0, 0, k, b.x + pad, Math.max(b.y - 2, y)], cx = b.x + b.w / 2, cy = b.y + b.h / 2;
  p.form(pdf, 0, () => b.rot ? m.Matrix.concat(m.Matrix.concat(m.Matrix.concat(mat, m.Matrix.translate(-cx, -cy)), m.Matrix.rotate(b.rot)), m.Matrix.translate(cx, cy)) : mat);
}
function fromMhtml(t) {
  const b = /boundary="?([^"\r\n;]+)/i.exec(t)?.[1]; if (!b) return t;
  const parts = t.split("--" + b).map(p => { const k = p.search(/\r?\n\r?\n/); return { head: p.slice(0, k), body: p.slice(k).trim() }; }), pics = {}; let html = "";
  for (const p of parts) {
    const type = /content-type:\s*([^;\s]+)/i.exec(p.head)?.[1] || "", how = /content-transfer-encoding:\s*(\S+)/i.exec(p.head)?.[1]?.toLowerCase(), loc = /content-location:\s*(\S+)/i.exec(p.head)?.[1];
    if (type === "text/html" && !html) { const raw = how === "quoted-printable" ? p.body.replace(/=\r?\n/g, "").replace(/=([0-9A-F]{2})/g, (_, h) => String.fromCharCode(parseInt(h, 16))) : how === "base64" ? atob(p.body.replace(/\s/g, "")) : p.body; html = how ? new TextDecoder().decode(Uint8Array.from(raw, ch => ch.charCodeAt(0) & 255)) : raw; }
    else if (/^image\/(png|jpe?g)/.test(type) && how === "base64" && loc) pics[loc] = `data:${type};base64,${p.body.replace(/\s/g, "")}`;
  }
  return html.replace(/src="([^"]+)"/g, (s, u) => pics[u.replace(/&amp;/g, "&")] ? `src="${pics[u.replace(/&amp;/g, "&")]}"` : s);
}
function only(f, pages, turns) {
  const d = open(f), seen = new Set(); if (pages.some(p => seen.size === seen.add(p).size)) throw new Fail("pages", "A page is in the list twice", "Remove one of the copies.");
  d.rearrangePages(pages); turns?.forEach((t, i) => { if (t % 360) turn(d, i, t); });
  return save(d);
}
function turn(d, i, v) { const o = d.findPage(i), r = o.getInheritable("Rotate"); o.put("Rotate", (((r && !r.isNull() ? r.asNumber() : 0) + +v) % 360 + 360) % 360); }
function imageAt(d, i) {
  let o; try { o = d.newIndirect(i); if (!o.isStream() || o.get("Subtype").isNull() || o.get("Subtype").asName() !== "Image") return null; } catch { return null; }
  const g = k => { const v = o.get(k); return v.isNull() ? null : v; };
  return { obj: o, w: g("Width")?.asNumber() || 0, h: g("Height")?.asNumber() || 0, bits: g("BitsPerComponent")?.asNumber() || 8, mask: !!(g("ImageMask")?.asBoolean() || g("Mask") || !g("ColorSpace")) };
}
function picture(im) {
  try { let p = im.toPixmap(); const cs = p.getColorSpace(); if (!cs) return null; const alpha = !!im.getMask(); if (!cs.isRGB() && !cs.isGray()) p = p.convertToColorSpace(RGB); if (p.getAlpha() || alpha || im.getBitsPerComponent() === 1) return { data: p.asPNG().slice(), ext: "png" }; return { data: p.asJPEG(88).slice(), ext: "jpg" }; } catch { return null; }
}
function groups(b) {                                       // lines that sit side by side become separate boxes
  const g = [];
  for (const l of b.lines) { const p = g.at(-1)?.at(-1); if (p && l.box[1] > p.box[1] + (p.box[3] - p.box[1]) * .5 && l.box[0] < p.box[2] && l.box[2] > p.box[0]) g.at(-1).push(l); else g.push([l]); }
  return g;
}
function paras(b) {                                         // a block can hold short separate lines, such as an address
  const g = [], R = b.box[2];
  for (const l of b.lines) { const p = g.at(-1)?.at(-1), full = p && p.box[2] > R - (R - b.box[0]) * .22; if (p && full && !/^\s*([•●▪◦‣]|\d+[.)]\s)/.test(l.text) && Math.abs(p.spans[0].size - l.spans[0].size) < 1.5) g.at(-1).push(l); else g.push([l]); }
  return g;
}
const BULLET = /^\s*([•▪◦●*–-]|\(?(\d{1,3}|[a-zA-Z])[.)])\s+/;
function pieces(page) {                                     // the page's text in pieces that belong together: lists of lines
  const res = [];
  for (const b of blocks(page)) {
    const cols = []; for (const l of b.lines) {                // lines side by side, as in a table row, are separate pieces
      const p = cols.at(-1)?.at(-1)?.box; if (p && l.box[1] > p[1] + (p[3] - p[1]) * .5 && l.box[0] < p[2] && l.box[2] > p[0]) cols.at(-1).push(l); else cols.push([l]);
    }
    for (const lines of cols) {
      const x0 = Math.min(...lines.map(l => l.box[0])), x1 = Math.max(...lines.map(l => l.box[2])); let part = [];
      for (const l of lines) {
        if (Math.abs(l.dir[1]) > .01 || l.dir[0] < 0) continue; const last = part.at(-1), z = l.spans[0].size;
        if (last && (BULLET.test(l.text) || Math.abs(z - last.spans[0].size) > .15 * z || (last.box[2] < x1 - .25 * (x1 - x0) && /[.!?।:]\s*$/.test(last.text)))) { res.push(part); part = []; }
        part.push(l);
      }
      if (part.length) res.push(part);
    }
  }
  return res;
}
function paper(px, r) {                                     // the most common colour in a part of a page picture
  const w = px.getWidth(), h = px.getHeight(), s = px.getStride(), n = px.getNumberOfComponents(), d = px.getPixels(), seen = new Map(); let best = "#ffffff", top = 0;
  for (let y = Math.max(0, r[1] | 0); y < Math.min(h, r[3]); y++) for (let x = Math.max(0, r[0] | 0); x < Math.min(w, r[2]); x += 2) { const k = y * s + x * n, c = "#" + [0, 1, 2].map(i => d[k + i].toString(16).padStart(2, "0")).join(""), v = (seen.get(c) || 0) + 1; seen.set(c, v); if (v > top) { top = v; best = c; } }
  return best;
}
function evenOcr(bs) {                                      // text read from a picture has jumpy letter sizes
  const all = bs.flatMap(b => b.lines || []).flatMap(l => l.spans).filter(s => /glyphless/i.test(s.name)), sizes = all.map(s => s.size).sort((a, b) => a - b), mid = sizes[sizes.length >> 1];
  for (const s of all) s.size = s.size > mid * 1.35 && s.size < mid * 3 ? Math.round(s.size) : mid;
  return bs;
}
const scanned = p => { const [w, h] = size(p), b = blocks(p, true), n = b.filter(k => k.lines).flatMap(k => k.lines).reduce((s, l) => s + l.text.trim().length, 0); return n < 20 && b.some(k => k.image && (k.box[2] - k.box[0]) * (k.box[3] - k.box[1]) > w * h * .3); };
async function readPages(d, list, lang, c) {
  let all = "";
  for (const [k, i] of list.entries()) {
    c.progress(k / list.length, `Reading page ${i + 1}`);
    const page = d.loadPage(i), [w, h] = size(page), px = render(page, Math.min(250 / 72, 3200 / Math.max(w, h))), png = px.asPNG().slice(); px.destroy();
    const r = await c.ocr(png, lang, v => c.progress((k + v) / list.length, `Reading page ${i + 1}`)); all += r.text;
    if (r.text.trim()) { const p = new Pen(d, page); p.formIn(m.Document.openDocument(r.pdf, "application/pdf").asPDF(), 0, 0, 0, w, h); p.done(); }
  }
  return all;
}
async function readScans(d, lang, c) { const pg = [...Array(d.countPages()).keys()].filter(i => scanned(d.loadPage(i))); if (pg.length) await readPages(d, pg, lang, c); }

export function diff(a, b) {                               // words only in a, words only in b
  const gone = [], added = [];
  (function go(i, i2, j, j2) {
    while (i < i2 && j < j2 && a[i] === b[j]) { i++; j++; }
    while (i < i2 && j < j2 && a[i2 - 1] === b[j2 - 1]) { i2--; j2--; }
    if (i === i2 || j === j2) { for (; i < i2; i++) gone.push(i); for (; j < j2; j++) added.push(j); return; }
    const n = i2 - i, k = j2 - j;
    if (n * k <= 4e6) {
      const L = new Uint16Array((n + 1) * (k + 1)), at = (x, y) => x * (k + 1) + y;
      for (let x = n - 1; x >= 0; x--) for (let y = k - 1; y >= 0; y--) L[at(x, y)] = a[i + x] === b[j + y] ? L[at(x + 1, y + 1)] + 1 : Math.max(L[at(x + 1, y)], L[at(x, y + 1)]);
      let x = 0, y = 0; while (x < n && y < k) if (a[i + x] === b[j + y]) { x++; y++; } else if (L[at(x + 1, y)] >= L[at(x, y + 1)]) gone.push(i + x++); else added.push(j + y++);
      while (x < n) gone.push(i + x++); while (y < k) added.push(j + y++); return;
    }
    // long texts: line up on groups of words that appear once in both
    const idx = (t, s, e) => { const q = new Map(); for (let p = s; p + 3 < e; p++) { const key = t.slice(p, p + 4).join(" "); q.set(key, q.has(key) ? -1 : p); } return q; }, A = idx(a, i, i2), B = idx(b, j, j2), pairs = [];
    for (const [key, p] of A) { const q = B.get(key); if (p >= 0 && q >= 0) pairs.push([p, q]); }
    const tails = [], prev = []; pairs.forEach((p, z) => { let lo = 0, hi = tails.length; while (lo < hi) { const mid = lo + hi >> 1; pairs[tails[mid]][1] < p[1] ? lo = mid + 1 : hi = mid; } prev[z] = lo ? tails[lo - 1] : -1; tails[lo] = z; });
    const chain = []; for (let z = tails.at(-1) ?? -1; z >= 0; z = prev[z]) chain.push(pairs[z]);
    if (!chain.length) { for (; i < i2; i++) gone.push(i); for (; j < j2; j++) added.push(j); return; }
    for (const [p, q] of chain.reverse()) { if (p < i || q < j) continue; go(i, p, j, q); i = p + 1; j = q + 1; } go(i, i2, j, j2);
  })(0, a.length, 0, b.length);
  return [gone, added];
}
const STOP = new Set("the and for are was were been being have has had this that these those with from into onto about above below under over then than there their them they you your our his her its who whom which what when where why how all any both each few more most other some such not only own same too very can will just should now also may might must could would shall does did done but because while during before after again further here once between through against upon within without per via use used using one two three है हैं था थे थी और का की के को से में पर यह वह जो कि एक ने भी नहीं तो ही अन्य લઈને છે અને માટે એક આ તે જે કે પણ નથી હતા હતી હતું".split(" "));

export async function run(id, files, opts, hooks) {
  const c = { notes: [], warnings: [], folder: "", text: null, note(t) { this.notes.push(t); }, warn(t) { if (!this.warnings.includes(t)) this.warnings.push(t); }, progress() {}, ...hooks };
  c.note = c.note.bind(c); c.warn = c.warn.bind(c);
  const res = await J[id](files, opts, c);
  if (files.some(f => f.password) && !["unlock", "protect"].includes(id)) c.warn("The new file has no password. Use “Protect PDF” to lock it.");
  return { files: res, notes: c.notes, warnings: c.warnings, folder: c.folder, text: c.text };
}

// ---- for the screens: page pictures, form fields
export function info(f) { const d = open(f), n = d.countPages(); return { pages: n }; }
const docs = new Map();
const cached = f => { let d = docs.get(f.id); if (!d) { if (docs.size > 2) docs.clear(); docs.set(f.id, d = open(f)); } return d; };
export function view(f, i, px, max = 3) {
  const d = cached(f), p = d.loadPage(i), [w, h] = size(p), pix = render(p, Math.min(max, px / w)), r = { w, h, jpg: pix.asJPEG(82).slice() }; pix.destroy();
  return r;
}
export function fields(f, i) {
  return cached(f).loadPage(i).getWidgets().map((w, index) => ({ index, rect: [...w.getBounds()], kind: w.isText() ? "text" : w.isChoice() ? "choice" : w.isCheckbox() || w.isRadioButton() ? "check" : "other", value: w.getValue(), multi: w.isText() && w.isMultiline(), options: w.isChoice() ? w.getOptions() : [], locked: w.isReadOnly(), label: w.getLabel() || w.getName() })).filter(w => w.kind !== "other" && !w.locked);
}
export const pageCount = f => cached(f).countPages();
