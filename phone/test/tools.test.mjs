// Runs every tool in Node on real sample files. node --test test/
import test from "node:test"; import assert from "node:assert/strict"; import fs from "node:fs";
import { createWorker } from "tesseract.js";
import * as pdf from "../src/pdf.js"; import { run, fields, view } from "../src/jobs.js"; import { translator, unpack } from "../src/translate.js"; import { readXlsx } from "../src/office.js";
const S = process.env.SAMPLES || new URL("./samples/", import.meta.url).pathname, OUT = process.env.OUT || "/tmp/mo"; fs.mkdirSync(OUT, { recursive: true });
const rd = p => new Uint8Array(fs.readFileSync(p)), F = n => ({ id: n, name: n, data: rd(S + "/" + n) }), root = new URL("..", import.meta.url).pathname;
pdf.useFonts({ deva: rd(root + "public/fonts/Mukta-Regular.ttf"), gujr: rd(root + "public/fonts/MuktaVaani-Regular.ttf") });
const photo = f => { const i = new pdf.m.Image(f.data); return { data: f.data, w: i.getWidth(), h: i.getHeight() }; }; let tw;
const hooks = { translate: translator(async n => unpack(n, rd(root + "public/translate/" + n))), image: async f => photo(f), scan: async f => photo(f), progress() {},
  async ocr(png, lang) { tw ||= await createWorker("eng", 1, { langPath: root + "public/lang", gzip: false, cacheMethod: "none" }); const r = await tw.recognize(Buffer.from(png), { pdfTextOnly: true }, { pdf: true, text: true }); return { text: r.data.text, pdf: Uint8Array.from(r.data.pdf) }; } };
test.after(() => tw?.terminate());
const go = async (id, files, o = {}) => { const r = await run(id, files.map(f => typeof f === "string" ? F(f) : f), o, hooks); r.files.forEach((f, i) => { if (i < 3) fs.writeFileSync(`${OUT}/${id}${i || ""}.${f.name.split(".").pop()}`, f.data); }); return r; };
const doc = r => pdf.open({ name: "r", data: (r.files ? r.files[0] : r).data }), text = d => [...Array(d.countPages()).keys()].map(i => d.loadPage(i).toStructuredText("").asText()).join("\n");
const n = doc_ => doc_.countPages(), P = "sample.pdf", N = pdf.open(F(P)).countPages(), T = text(pdf.open(F(P)));
const fails = (p, code) => assert.rejects(p, e => e.code === code);

test("to pdf", async t => {
  for (const [id, f, want] of [["word", "sample.docx"], ["slides", "sample.pptx"], ["sheet", "sample.xlsx"], ["html", "page.html"], ["photos", "photo.jpg"], ["scan", "photo.jpg"]]) await t.test(id, async () => { const d = doc(await go(id, [f], { size: "a4", look: "colour" })); assert.ok(n(d) >= 1); if (!/photo/.test(f)) assert.ok(text(d).trim().length > 5); });
  await t.test("hindi and gujarati", async () => { const d = doc(await go("html", [{ name: "h.html", data: new TextEncoder().encode("<h1>नमस्ते दुनिया</h1><p><b>प्रश्न क्षेत्र</b> કેમ છો મિત્ર</p>") }])); assert.match(text(d), /नम/); fs.copyFileSync(`${OUT}/html.pdf`, `${OUT}/indic.pdf`); });
});
test("from pdf", async t => {
  for (const [id, o] of [["to_word", { read: false }], ["to_slides"], ["to_excel"], ["to_md"], ["to_jpg", { what: "pages", dpi: "150" }]]) await t.test(id, async () => assert.ok((await go(id, [P], o)).files[0].data.length > 100));
  await t.test("table round trip", async () => { const a = await go("sheet", ["sample.xlsx"]), x = await run("to_excel", [{ name: "a.pdf", data: a.files[0].data }], {}, hooks), g = q => q[0].grid.map(r => Array.from(r || [], c => c?.text ?? "").filter(Boolean).join("|")).slice(0, 5); assert.deepEqual(g(readXlsx(x.files[0])), g(readXlsx(F("sample.xlsx")))); });
  await t.test("scan without text", () => fails(go("to_md", ["scan.pdf"]), "scan"));
});
test("pages", async () => {
  assert.equal(n(doc(await go("merge", [P, "sample2.pdf"]))), N + n(pdf.open(F("sample2.pdf"))));
  assert.equal((await go("split", [P], { how: "each" })).files.length, N);
  assert.equal(n(doc(await go("remove", [P], { picked: [0] }))), N - 1);
  assert.equal(n(doc(await go("extract", [P], { picked: [0] }))), 1);
  const o = doc(await go("organise", [P], { order: [{ page: 1, turn: 90 }, { page: 0, turn: 0 }] })); assert.equal(n(o), 2); const [w, h] = pdf.size(o.loadPage(0)); assert.ok(w > h);
  await go("rotate", [P], { turns: { 0: 90 } });
  const c = doc(await go("crop", [{ name: "r.pdf", data: rd(`${OUT}/rotate.pdf`) }], { all: false, items: [{ page: 0, rect: [0, 0, 400, 300] }] })); assert.deepEqual(pdf.size(c.loadPage(0)).map(Math.round), [400, 300]);
  await fails(go("remove", [P], { picked: [...Array(N).keys()] }), "pages"); await fails(go("split", [P], { how: "ranges", pages: "1-99" }), "pages");
});
test("compress and repair", async () => {
  const s = F("scan.pdf"), r = await go("compress", ["scan.pdf"], { level: "strong" }); assert.ok(r.files[0].data.length < s.data.length); assert.equal(n(doc(r)), n(pdf.open(s)));
  const bad = F(P); const cut = bad.data.slice(0, bad.data.length - 300); assert.match((await go("repair", [{ name: "b.pdf", data: cut }])).notes[0], /Recovered/);
  await fails(go("repair", [{ name: "x.pdf", data: new Uint8Array(500) }]), "damaged");
});
const items = [{ type: "text", page: 0, rect: [60, 300, 260, 340], text: "My note\nप्रश्न", size: 18, color: "#C02020", bold: true }, { type: "box", page: 0, rect: [50, 400, 200, 460], color: "#2340B8", width: 3 }, { type: "oval", page: 0, rect: [220, 400, 370, 460], color: "#12835A", width: 3 }, { type: "highlight", page: 0, rect: [50, 60, 300, 90], color: "#FFE14D" }, { type: "line", page: 0, points: [[50, 500], [300, 520]], color: "#000000", width: 2 }, { type: "draw", page: 0, points: [[50, 540], [80, 560], [120, 540], [160, 570]], color: "#8A3FC7", width: 4 }, { type: "image", page: 0, rect: [320, 480, 480, 600], data: rd(S + "/photo.jpg") }];
test("editing", async () => {
  assert.match(text(doc(await go("edit", [P], { items }))), /My note/);
  const rot = { name: "r.pdf", data: rd(`${OUT}/rotate.pdf`) }; await go("sign", [rot], { items });
  const first = T.split(/\s+/).find(w => w.length > 5), r = doc(await go("redact", [P], { items: [], find: first })); assert.ok(!text(r).includes(first)); const near = text(doc(await go("redact", [P], { items: [], find: "animal" }))); assert.ok(!/animal/i.test(near) && /Green plants use sunlight to make food/.test(near), "keeps the line above"); 
  await go("watermark", [P], { kind: "text", text: "Draft मसौदा", color: "#8A1F1F", place: "middle", angle: "45", strength: 30 }); await run("watermark", [F(P)], { kind: "image", image: F("photo.jpg"), place: "tile", angle: "45", strength: 30 }, hooks).then(q => fs.writeFileSync(OUT + "/watermark1.pdf", q.files[0].data));
  assert.match(text(doc(await go("numbers", [P], { style: "of", place: "bottom right", start: 1, size: 11 }))), new RegExp(`Page 1 of ${N}`));
});
test("passwords", async () => {
  const r = await go("protect", [P], { new: "abcd1", again: "abcd1" }), f = { name: "l.pdf", data: r.files[0].data }; await fails(run("unlock", [f], {}, hooks), "password"); await fails(run("unlock", [{ ...f, password: "no" }], {}, hooks), "password");
  assert.equal(n(doc(await go("unlock", [{ ...f, password: "abcd1" }]))), N); await fails(go("unlock", [P]), "none");
});
test("reading", async () => {
  const r = await go("ocr", ["scan.pdf"], { lang: "eng" }); assert.ok(text(doc(r)).trim().length > 10, "ocr text"); await fails(go("ocr", [P], { lang: "eng" }), "none");
  await go("compare", [P, "sample2.pdf"]); await go("to_word", ["scan.pdf"], { read: true, lang: "eng" });
  const long = (await run("html", [{ name: "l.html", data: new TextEncoder().encode("<p>" + ["Photosynthesis is how green plants make food from light and water.", "The leaf holds chlorophyll which catches the light for photosynthesis.", "Many animals eat plants, so photosynthesis feeds almost all life on land.", "Rain in the city was heavy again on the last day of that week."].join(" ") + "</p>") }], {}, hooks)).files[0];
  assert.equal((await go("points", [long], { count: "5" })).text.length >= 3, true);
  assert.match((await go("workflow", [P], { steps: [{ id: "numbers", opts: { style: "p", place: "top left", start: 5, size: 12 } }, { id: "protect", opts: { new: "12345", again: "12345" } }] })).files[0].name, /finished\.pdf/);
});
test("forms", async () => {
  if (!fs.existsSync(S + "/form.pdf")) return assert.fail("no form sample");
  const f = F("form.pdf"), w = fields(f, 0); assert.ok(w.length >= 3); const it = w.map(k => ({ type: "fill", page: 0, index: k.index, value: k.kind === "text" ? "Asha" : k.kind === "check" ? true : k.options[1] }));
  await go("forms", [f], { items: it }); const g = fields({ ...F("form.pdf"), id: "g", data: rd(OUT + "/forms.pdf") }, 0); assert.equal(g.find(k => k.kind === "text").value, "Asha"); assert.notEqual(g.find(k => k.kind === "check").value, "Off"); assert.ok(view(f, 0, 300).jpg.length > 500);
});
test("translate", async t => {
  const n = F("notes.pdf"); for (const [to, r] of [["hi", /[\u0900-\u097f]/g], ["gu", /[\u0a80-\u0aff]/g]]) await t.test(to, async () => { const x = await go("translate", [n], { to, read: true }), s = text(doc(x)); assert.ok(s.match(r).length > 120 && !/Green plants|Leaves take/.test(s) && /example\.com/.test(s)); assert.ok(x.files[0].data.length < 900000, "size " + x.files[0].data.length); assert.match(x.files[0].name, to === "hi" ? /Hindi/ : /Gujarati/); fs.writeFileSync(`${OUT}/tr-${to}.png`, pdf.render(doc(x).loadPage(0), 1.2).asPNG()); });
  await t.test("scan", async () => { const x = await go("translate", ["scan.pdf"], { to: "hi", read: true, lang: "eng" }); assert.match(text(doc(x)), /[\u0900-\u097f]/); assert.doesNotMatch(text(doc(x)), /ओओ/); fs.writeFileSync(`${OUT}/tr-scan.png`, pdf.render(doc(x).loadPage(0), 1.2).asPNG()); });
  await fails(go("translate", [n], { to: "en" }), "none");
});
