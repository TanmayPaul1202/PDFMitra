// Reading and writing Word, Excel and PowerPoint files (they are zip files with XML inside).
import { zipSync, unzipSync, strToU8, strFromU8 } from "fflate";
import { DOMParser } from "@xmldom/xmldom";
import { Fail, esc } from "./pdf.js";
export const MIME = {
  pdf: "application/pdf", docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", pptx: "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  jpg: "image/jpeg", png: "image/png", md: "text/markdown", zip: "application/zip",
};
const x = t => esc(String(t ?? "").replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]/g, ""));
const HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>';
const OD = "http://schemas.openxmlformats.org/officeDocument/2006/relationships", PK = "http://schemas.openxmlformats.org/package/2006";
const rels = list => `${HEAD}<Relationships xmlns="${PK}/relationships">${list.map(([id, type, target]) => `<Relationship Id="${id}" Type="${OD}/${type}" Target="${target}"/>`).join("")}</Relationships>`;
const types = (list, defs = "") => `${HEAD}<Types xmlns="${PK}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>${defs}${list.map(([p, t]) => `<Override PartName="${p}" ContentType="application/vnd.openxmlformats-officedocument.${t}+xml"/>`).join("")}</Types>`;
const zip = files => zipSync(Object.fromEntries(Object.entries(files).map(([k, v]) => [k, typeof v === "string" ? strToU8(v) : [v, { level: 0 }]])));

// items: {runs:[{text,bold,italic,size,color,font}], align, head, bullet, after} | {table:[[text]]} | {image:bytes,ext,w,h} | {page:true}
export function writeDocx(items, { w = 595, h = 842, margin = 56 } = {}) {
  const media = {}, links = [["rId1", "styles", "styles.xml"]]; let n = 0;
  const run = r => {
    const pr = `${r.font ? `<w:rFonts w:ascii="${x(r.font)}" w:hAnsi="${x(r.font)}"/>` : ""}${r.bold ? "<w:b/><w:bCs/>" : ""}${r.italic ? "<w:i/><w:iCs/>" : ""}${r.color && r.color !== "#000000" ? `<w:color w:val="${r.color.slice(1).toUpperCase()}"/>` : ""}${r.size ? `<w:sz w:val="${Math.max(2, Math.round(r.size * 2))}"/><w:szCs w:val="${Math.max(2, Math.round(r.size * 2))}"/>` : ""}`;
    return `<w:r>${pr && `<w:rPr>${pr}</w:rPr>`}<w:t xml:space="preserve">${x(r.text)}</w:t></w:r>`;
  };
  const body = items.map(it => {
    if (it.page) return '<w:p><w:r><w:br w:type="page"/></w:r></w:p>';
    if (it.image) {
      const id = ++n, k = Math.min(1, (w - 2 * margin) / it.w, (h - 2 * margin - 20) / it.h), cx = Math.round(it.w * k * 12700), cy = Math.round(it.h * k * 12700);
      media[`word/media/i${id}.${it.ext}`] = it.image; links.push([`img${id}`, "image", `media/i${id}.${it.ext}`]);
      return `<w:p><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="${cx}" cy="${cy}"/><wp:docPr id="${id}" name="Picture ${id}"/><a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:nvPicPr><pic:cNvPr id="${id}" name="Picture ${id}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="img${id}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="${cx}" cy="${cy}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>`;
    }
    if (it.table) {
      const cols = it.table[0].length, cw = Math.round((w - 2 * margin) * 20 / cols);
      return `<w:tbl><w:tblPr><w:tblStyle w:val="Grid"/><w:tblW w:w="${cw * cols}" w:type="dxa"/></w:tblPr><w:tblGrid>${`<w:gridCol w:w="${cw}"/>`.repeat(cols)}</w:tblGrid>${it.table.map(r => `<w:tr>${r.map(c => `<w:tc><w:tcPr><w:tcW w:w="${cw}" w:type="dxa"/></w:tcPr><w:p>${run({ text: c, size: it.size })}</w:p></w:tc>`).join("")}</w:tr>`).join("")}</w:tbl><w:p/>`;
    }
    const pr = `${it.head ? `<w:pStyle w:val="Heading${it.head}"/>` : ""}${it.after != null ? `<w:spacing w:after="${Math.round(it.after * 20)}"/>` : ""}${it.bullet ? '<w:ind w:left="360" w:hanging="260"/>' : ""}${it.align ? `<w:jc w:val="${it.align}"/>` : ""}`;
    return `<w:p>${pr && `<w:pPr>${pr}</w:pPr>`}${it.bullet ? run({ text: "•  " }) : ""}${it.runs.map(run).join("")}</w:p>`;
  }).join("");
  const W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"';
  const style = (id, name, sz) => `<w:style w:type="paragraph" w:styleId="${id}"><w:name w:val="${name}"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="200" w:after="80"/><w:outlineLvl w:val="${id.slice(-1) - 1}"/></w:pPr><w:rPr><w:b/><w:sz w:val="${sz}"/></w:rPr></w:style>`;
  const line = s => `<w:${s} w:val="single" w:sz="4" w:space="0" w:color="808080"/>`;
  return zip({
    "[Content_Types].xml": types([["/word/document.xml", "wordprocessingml.document.main"], ["/word/styles.xml", "wordprocessingml.styles"]], '<Default Extension="jpg" ContentType="image/jpeg"/><Default Extension="png" ContentType="image/png"/>'),
    "_rels/.rels": rels([["rId1", "officeDocument", "word/document.xml"]]),
    "word/_rels/document.xml.rels": rels(links),
    "word/styles.xml": `${HEAD}<w:styles ${W}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Nirmala UI"/><w:sz w:val="22"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120"/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>${style("Heading1", "heading 1", 34)}${style("Heading2", "heading 2", 28)}${style("Heading3", "heading 3", 24)}<w:style w:type="table" w:styleId="Grid"><w:name w:val="Table Grid"/><w:tblPr><w:tblBorders>${["top", "left", "bottom", "right", "insideH", "insideV"].map(line).join("")}</w:tblBorders><w:tblCellMar><w:left w:w="100" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tblCellMar></w:tblPr></w:style></w:styles>`,
    "word/document.xml": `${HEAD}<w:document ${W} xmlns:r="${OD}" xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"><w:body>${body}<w:sectPr><w:pgSz w:w="${Math.round(w * 20)}" w:h="${Math.round(h * 20)}"/><w:pgMar w:top="${margin * 20}" w:right="${margin * 20}" w:bottom="${margin * 20}" w:left="${margin * 20}" w:header="400" w:footer="400" w:gutter="0"/></w:sectPr></w:body></w:document>`,
    ...media,
  });
}

const colName = i => { let s = ""; for (i++; i; i = Math.floor((i - 1) / 26)) s = String.fromCharCode(65 + (i - 1) % 26) + s; return s; };
export function writeXlsx(sheets) {                      // [{name, rows:[[text]]}]
  const cell = (v, r, c) => {
    if (v === "" || v == null) return "";
    const ref = colName(c) + (r + 1), plain = String(v).replace(/,/g, "");
    if (/^-?(0|[1-9]\d{0,14})(\.\d+)?$/.test(plain) && /^-?\d{1,3}(,\d{2,3})*(\.\d+)?$|^-?\d+(\.\d+)?$/.test(v)) return `<c r="${ref}"><v>${plain}</v></c>`;   // 007 and long ids stay as text
    return `<c r="${ref}" t="inlineStr"><is><t xml:space="preserve">${x(v)}</t></is></c>`;
  };
  const S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"', files = {};
  sheets.forEach((s, i) => {
    const n = Math.max(1, ...s.rows.map(r => r.length)), wide = Array.from({ length: n }, (_, c) => Math.min(60, Math.max(9, ...s.rows.map(r => String(r[c] ?? "").length + 2))));
    files[`xl/worksheets/sheet${i + 1}.xml`] = `${HEAD}<worksheet ${S}><cols>${wide.map((w, c) => `<col min="${c + 1}" max="${c + 1}" width="${w}" customWidth="1"/>`).join("")}</cols><sheetData>${s.rows.map((r, k) => `<row r="${k + 1}">${r.map((v, c) => cell(v, k, c)).join("")}</row>`).join("")}</sheetData></worksheet>`;
  });
  return zip({
    "[Content_Types].xml": types([["/xl/workbook.xml", "spreadsheetml.sheet.main"], ...sheets.map((_, i) => [`/xl/worksheets/sheet${i + 1}.xml`, "spreadsheetml.worksheet"])]),
    "_rels/.rels": rels([["rId1", "officeDocument", "xl/workbook.xml"]]),
    "xl/_rels/workbook.xml.rels": rels(sheets.map((_, i) => [`rId${i + 1}`, "worksheet", `worksheets/sheet${i + 1}.xml`])),
    "xl/workbook.xml": `${HEAD}<workbook ${S} xmlns:r="${OD}"><sheets>${sheets.map((s, i) => `<sheet name="${x(s.name.replace(/[\\/?*[\]:]/g, " ").slice(0, 31))}" sheetId="${i + 1}" r:id="rId${i + 1}"/>`).join("")}</sheets></workbook>`,
    ...files,
  });
}

// ---- reading
export function unpack(file, kind) {
  const d = file.data;
  if (d[0] === 0xd0 && d[1] === 0xcf) throw new Fail("old", "This is an old or locked Office file", `The phone app can't read it. Open it in an Office app and save it as .${kind} without a password, or use PDFMitra on the laptop.`);
  let z; try { z = unzipSync(d); } catch { throw new Fail("damaged", "This file is damaged", `“${file.name}” can't be opened. Download it again, or ask the sender for a new copy.`); }
  const names = Object.keys(z), want = { docx: "word/", xlsx: "xl/", pptx: "ppt/" }[kind];
  if (!names.some(n => n.startsWith(want))) throw new Fail("kind", "This isn't the kind of file this tool needs", `Choose a .${kind} file.`);
  const cache = {};
  const xml = p => cache[p] ||= z[p] ? new DOMParser({ onError() {}, errorHandler() {} }).parseFromString(strFromU8(z[p]), "text/xml") : null;
  const relsOf = p => { const k = p.lastIndexOf("/"), doc = xml(`${p.slice(0, k)}/_rels/${p.slice(k + 1)}.rels`), out = {}; if (doc) for (const r of all(doc, "Relationship")) out[r.getAttribute("Id")] = { type: r.getAttribute("Type").split("/").pop(), path: join(p.slice(0, k), r.getAttribute("Target")) }; return out; };
  return { z, xml, relsOf };
}
const join = (dir, t) => { if (t.startsWith("/")) return t.slice(1); const a = dir.split("/"); for (const s of t.split("/")) s === ".." ? a.pop() : s !== "." && a.push(s); return a.join("/"); };
const local = n => n.localName || n.nodeName.split(":").pop();
export const kids = (n, name) => { const o = []; for (let c = n?.firstChild; c; c = c.nextSibling) if (c.nodeType === 1 && (!name || local(c) === name)) o.push(c); return o; };
export const kid = (n, ...path) => { for (const p of path) { n = kids(n, p)[0]; if (!n) return null; } return n; };
export const all = (n, name) => { const o = []; (function go(p) { for (const c of kids(p)) { if (local(c) === name) o.push(c); go(c); } })(n); return o; };

export function readXlsx(file) {
  const { z, xml, relsOf } = unpack(file, "xlsx"), wb = "xl/workbook.xml", rl = relsOf(wb);
  const strings = z["xl/sharedStrings.xml"] ? kids(xml("xl/sharedStrings.xml").documentElement, "si").map(si => all(si, "t").filter(t => local(t.parentNode) !== "rPh").map(t => t.textContent).join("")) : [];
  const st = xml("xl/styles.xml"), codes = {}, xf = [];
  if (st) {
    for (const f of all(st, "numFmt")) codes[f.getAttribute("numFmtId")] = f.getAttribute("formatCode");
    const fonts = kids(kid(st.documentElement, "fonts"), "font").map(f => !!kid(f, "b"));
    for (const s of kids(kid(st.documentElement, "cellXfs"), "xf")) xf.push({ id: +s.getAttribute("numFmtId"), bold: fonts[+s.getAttribute("fontId")], align: kid(s, "alignment")?.getAttribute("horizontal") || "" });
  }
  const old = all(xml(wb), "workbookPr")[0]?.getAttribute("date1904") === "1";
  const show = (v, s) => {
    const id = xf[s]?.id || 0, code = (codes[id] || "").replace(/"[^"]*"|\[[^\]]*\]|\\./g, "").split(";")[0], n = +v;
    if (!Number.isFinite(n) || v === "") return v;
    if ((id >= 14 && id <= 22) || (id >= 45 && id <= 47) || /[dyhs]|m(?!in)/i.test(code)) {
      const t = new Date(Math.round((n + (old ? 1462 : 0) - 25569) * 86400) * 1000), p = k => String(k).padStart(2, "0");
      const day = `${p(t.getUTCDate())}/${p(t.getUTCMonth() + 1)}/${t.getUTCFullYear()}`, clock = `${p(t.getUTCHours())}:${p(t.getUTCMinutes())}`;
      const hasTime = [18, 19, 20, 21, 22, 45, 46, 47].includes(id) || /[hs]/i.test(code), hasDay = (id >= 14 && id <= 17) || id === 22 || /[dy]/i.test(code);
      return hasDay && hasTime ? `${day} ${clock}` : hasTime ? clock : day;
    }
    const places = { 1: 0, 2: 2, 3: 0, 4: 2, 9: 0, 10: 2 }[id] ?? (code && code !== "General" && /0/.test(code) ? (code.match(/\.([0]+)/)?.[1].length || 0) : null);
    const pct = id === 9 || id === 10 || code.includes("%"), group = id === 3 || id === 4 || code.includes(",");
    if (places == null) return String(+n.toPrecision(12));
    let t = (pct ? n * 100 : n).toFixed(places);
    if (group) t = t.replace(/\B(?=(\d{3})+(?!\d))/, ",").replace(/^(-?\d+)/, a => a.replace(/\B(?=(\d{3})+(?!\d))/g, ","));
    return pct ? t + "%" : t;
  };
  const out = [];
  for (const s of all(xml(wb), "sheet")) {
    if (/hidden/i.test(s.getAttribute("state") || "")) continue;
    const r = rl[s.getAttribute("r:id")], doc = r?.type === "worksheet" && xml(r.path);
    if (!doc) continue;
    const grid = [], root = doc.documentElement, col = a => { let n = 0; for (const c of a.replace(/\d/g, "")) n = n * 26 + c.charCodeAt(0) - 64; return n - 1; };
    let ri = -1;
    for (const row of kids(kid(root, "sheetData"), "row")) {
      ri = +(row.getAttribute("r") || ri + 2) - 1; let ci = -1;
      if (row.getAttribute("hidden") === "1") continue;
      for (const c of kids(row, "c")) {
        ci = c.getAttribute("r") ? col(c.getAttribute("r")) : ci + 1;
        const t = c.getAttribute("t"), v = kid(c, "v")?.textContent ?? "", s = +(c.getAttribute("s") || 0);
        const text = t === "s" ? strings[+v] : t === "inlineStr" ? all(c, "t").map(q => q.textContent).join("") : t === "b" ? (v === "1" ? "TRUE" : "FALSE") : t === "str" || t === "e" ? v : show(v, s);
        if (text !== "" && text != null && ci < 200) (grid[ri] ||= [])[ci] = { text, bold: xf[s]?.bold, align: xf[s]?.align || (!t || t === "n" ? "right" : "") };
      }
    }
    const spans = {};
    for (const mc of all(root, "mergeCell")) { const [a, b] = mc.getAttribute("ref").split(":"); if (b) spans[`${+a.replace(/\D/g, "") - 1}:${col(a)}`] = [+b.replace(/\D/g, "") - a.replace(/\D/g, "") + 1, col(b) - col(a) + 1]; }
    out.push({ name: s.getAttribute("name"), grid, spans, chart: !!all(root, "drawing").length });
  }
  return out;
}

// Slides become boxes: {w, h, slides:[{bg, items:[{x,y,w,h, fill, line, html, valign, image}]}]}
export function readPptx(file) {
  const { z, xml, relsOf } = unpack(file, "pptx"), pres = "ppt/presentation.xml", rl = relsOf(pres), root = xml(pres);
  const sz = all(root, "sldSz")[0], PT = 12700, W = +sz.getAttribute("cx") / PT, H = +sz.getAttribute("cy") / PT, seen = { skipped: false };
  const theme = {}, th = Object.keys(z).find(n => /ppt\/theme\/theme1\.xml$/.test(n));
  if (th) for (const c of kids(all(xml(th), "clrScheme")[0])) { const v = kids(c)[0]; theme[local(c)] = "#" + (v.getAttribute("lastClr") || v.getAttribute("val")); }
  Object.assign(theme, { tx1: theme.dk1, bg1: theme.lt1, tx2: theme.dk2, bg2: theme.lt2 });
  const color = n => {
    const f = n && (local(n) === "solidFill" ? n : kid(n, "solidFill")); if (!f) return null;
    const c = kids(f)[0]; if (!c) return null;
    let v = local(c) === "srgbClr" ? "#" + c.getAttribute("val") : local(c) === "sysClr" ? "#" + c.getAttribute("lastClr") : theme[c.getAttribute("val")] || "#000000";
    let mod = +(kid(c, "lumMod")?.getAttribute("val") || 1e5) / 1e5, off = +(kid(c, "lumOff")?.getAttribute("val") || 0) / 1e5;
    if (mod !== 1 || off) v = "#" + [1, 3, 5].map(i => Math.max(0, Math.min(255, Math.round(parseInt(v.slice(i, i + 2), 16) * mod + 255 * off))).toString(16).padStart(2, "0")).join("");
    return v;
  };
  const ph = s => { const p = all(kids(s)[0] || s, "ph")[0]; return p && { type: p.getAttribute("type") || "body", idx: p.getAttribute("idx") }; };
  const find = (doc, p) => doc && p && all(doc, "sp").find(s => { const q = ph(s); return q && (p.idx ? q.idx === p.idx : q.type === p.type || (/title/i.test(q.type) && /title/i.test(p.type))); }) || doc && p && all(doc, "sp").find(s => { const q = ph(s); return q && (q.type === p.type || (/title/i.test(q.type) && /title/i.test(p.type))); });
  const readSlide = path => {
    const items = [], doc = xml(path), r0 = relsOf(path), up = (r, t) => Object.values(r).find(k => k.type === t)?.path;
    const lp = up(r0, "slideLayout"), mp = lp && up(relsOf(lp), "slideMaster"), layout = lp && xml(lp), master = mp && xml(mp);
    const bgOf = d => d && color(all(d, "bgPr")[0]) || (d && all(d, "bgRef")[0] && (() => { const c = kids(all(d, "bgRef")[0])[0]; return c && theme[c.getAttribute("val")]; })());
    const frame = (n, t) => { const f = n && (all(kid(n, "spPr") || kid(n, "grpSpPr") || n, "xfrm")[0] || kid(n, "xfrm")); if (!f) return null; const o = kid(f, "off"), e = kid(f, "ext"); if (!o || !e) return null; return { x: t[0] + +o.getAttribute("x") * t[2] / PT, y: t[1] + +o.getAttribute("y") * t[3] / PT, w: +e.getAttribute("cx") * t[2] / PT, h: +e.getAttribute("cy") * t[3] / PT, rot: +(f.getAttribute("rot") || 0) / 60000 }; };
    const textOf = (body, chain, p) => {
      const lists = [body, ...chain.map(s => s && kid(s, "txBody"))].map(b => b && kid(b, "lstStyle"));
      const title = p && /title/i.test(p.type), ms = master && all(master, title ? "titleStyle" : p ? "bodyStyle" : "otherStyle")[0]; if (ms) lists.push(ms);
      const nums = {};
      return kids(body, "p").map(par => {
        const pp = kid(par, "pPr"), lvl = +(pp?.getAttribute("lvl") || 0), defs = lists.map(l => l && kid(l, `lvl${lvl + 1}pPr`)).filter(Boolean);
        const pick = (at, el = pp) => el?.getAttribute(at) || defs.map(d => d.getAttribute(at)).find(Boolean);
        const rp = (r, f) => { for (const d of [kid(r, "rPr"), ...defs.map(q => kid(q, "defRPr"))]) { const v = d && f(d); if (v) return v; } };
        const scale = +(all(kid(body, "bodyPr") || body, "normAutofit")[0]?.getAttribute("fontScale") || 1e5) / 1e5;
        const runs = kids(par).filter(r => ["r", "br", "fld"].includes(local(r))).map(r => {
          if (local(r) === "br") return "<br/>";
          const s = (+(rp(r, d => d.getAttribute("sz")) || 1800) / 100 * scale).toFixed(1), c = rp(r, color) || theme.tx1 || "#000000", b = rp(r, d => d.getAttribute("b")) === "1", i = rp(r, d => d.getAttribute("i")) === "1";
          return `<span style="font-size:${s}pt;color:${c};${b ? "font-weight:bold;" : ""}${i ? "font-style:italic;" : ""}">${esc(kid(r, "t")?.textContent || "")}</span>`;
        }).join("");
        const buOf = [pp, ...defs].map(d => d && kids(d).find(k => /^bu(None|Char|AutoNum)$/.test(local(k)))).find(Boolean);
        let mark = "";
        if (buOf && runs && local(buOf) !== "buNone") { if (local(buOf) === "buAutoNum") { nums[lvl] = (nums[lvl] || 0) + 1; mark = nums[lvl] + ". "; } else mark = "• "; }
        const align = { ctr: "center", r: "right", just: "justify" }[pick("algn")] || "left", sz0 = rp(par, d => d.getAttribute("sz")) || 1800;
        return `<p style="text-align:${align};margin:0 0 ${(sz0 / 100 * .2).toFixed(1)}pt ${lvl * 18}pt">${mark ? `<span style="font-size:${sz0 / 100 * scale}pt;color:${rp(par, color) || theme.tx1 || "#000"}">${mark}</span>` : ""}${runs || `<span style="font-size:${sz0 / 100 * scale}pt">&#160;</span>`}</p>`;
      }).join("");
    };
    const walk = (tree, t, rels_, own) => {
      for (const n of kids(tree)) {
        const kind = local(n);
        if (kind === "grpSp") {
          const f = all(kid(n, "grpSpPr"), "xfrm")[0], o = kid(f, "off"), e = kid(f, "ext"), co = kid(f, "chOff"), ce = kid(f, "chExt"), g = (k, a) => +(k?.getAttribute(a) || 0);
          if (!ce) { walk(n, t, rels_, own); continue; }
          const sx = t[2] * g(e, "cx") / (g(ce, "cx") || 1), sy = t[3] * g(e, "cy") / (g(ce, "cy") || 1);
          walk(n, [t[0] + g(o, "x") * t[2] / PT - g(co, "x") * sx / PT, t[1] + g(o, "y") * t[3] / PT - g(co, "y") * sy / PT, sx, sy], rels_, own);
        } else if (kind === "sp" || kind === "cxnSp") {
          const p = ph(n); if (!own && p) continue;               // empty placeholders of the layout stay hidden
          const chain = own && p ? [find(layout, p), find(master, p)] : [], f = [n, ...chain].map(s => frame(s, t)).find(Boolean); if (!f) continue;
          const pr = kid(n, "spPr"), body = kid(n, "txBody"), html = body && all(body, "t").some(q => q.textContent) ? textOf(body, chain, p) : "";
          const geom = kid(pr, "prstGeom")?.getAttribute("prst") || "rect", ln = kid(pr, "ln"), bp = body && kid(body, "bodyPr");
          const anchor = bp?.getAttribute("anchor") || chain.map(s => s && kid(s, "txBody", "bodyPr")?.getAttribute("anchor")).find(Boolean) || "t";
          const styled = kid(n, "style", "fillRef"), sc = styled && +styled.getAttribute("idx") && kids(styled)[0] && theme[kids(styled)[0].getAttribute("val")];
          items.push({ ...f, html, geom: kind === "cxnSp" ? "line" : geom, fill: kid(pr, "noFill") || kind === "cxnSp" || geom === "line" ? null : color(pr) || sc || null, line: ln ? color(ln) : kind === "cxnSp" ? theme.accent1 : null, lw: +(ln?.getAttribute("w") || 9525) / PT, valign: anchor });
        } else if (kind === "pic") {
          const f = frame(n, t), id = all(n, "blip")[0]?.getAttribute("r:embed"), path = rels_[id]?.path;
          if (f && z[path] && /\.(png|jpe?g|gif|bmp)$/i.test(path)) items.push({ ...f, image: z[path], key: path }); else seen.skipped = true;
        } else if (kind === "graphicFrame") {
          const f = frame(n, t), tb = all(n, "tbl")[0];
          if (f && tb) items.push({ ...f, valign: "t", table: true, html: `<table>${kids(tb, "tr").map(r => `<tr>${kids(r, "tc").map(c => `<td>${textOf(kid(c, "txBody"), [], null)}</td>`).join("")}</tr>`).join("")}</table>` }); else seen.skipped = true;
        }
      }
    };
    const T = [0, 0, 1, 1];
    if (master) walk(all(master, "spTree")[0], T, relsOf(mp), false);
    if (layout) walk(all(layout, "spTree")[0], T, relsOf(lp), false);
    walk(all(doc, "spTree")[0], T, r0, true);
    return { bg: bgOf(doc) || bgOf(layout) || bgOf(master) || "#FFFFFF", items };
  };
  const slides = all(root, "sldId").map(s => rl[s.getAttribute("r:id")]?.path).filter(Boolean).filter(p => xml(p).documentElement.getAttribute("show") !== "0").map(readSlide);
  if (!slides.length) throw new Fail("empty", "This presentation has no slides", "Choose another file.");
  return { w: W, h: H, slides, skipped: seen.skipped };
}
