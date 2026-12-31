// Runs in a worker so the screen never freezes.
import { createWorker } from "tesseract.js";
import { useFonts, Fail } from "./pdf.js";
import { translator, unpack } from "./translate.js";
import * as jobs from "./jobs.js";
import { corners, straighten, clean, WHOLE } from "./scan.js";
const base = new URL("..", self.location.href).href;         // the worker file sits in assets/
const font = async n => new Uint8Array(await (await fetch(`${base}fonts/${n}.ttf`)).arrayBuffer());
const ready = Promise.all([font("Mukta-Regular"), font("MuktaVaani-Regular")]).then(([deva, gujr]) => useFonts({ deva, gujr }));

const asks = new Map(); let askId = 0;
const askPage = (what, data) => new Promise(ok => { asks.set(++askId, ok); postMessage({ ask: askId, what, data }); });
async function bitmap(f) {
  try { return await createImageBitmap(new Blob([f.data]), { imageOrientation: "from-image" }); } catch {}
  const jpg = await askPage("decode", f.data);              // iPhone photos: let Android open them
  if (jpg) return createImageBitmap(new Blob([jpg]));
  throw new Fail("damaged", "This photo can't be opened", `Save “${f.name}” as JPG or take a screenshot of it, then try again.`);
}
function draw(b, max) { const k = Math.min(1, max / Math.max(b.width, b.height)), w = Math.max(1, Math.round(b.width * k)), h = Math.max(1, Math.round(b.height * k)), c = new OffscreenCanvas(w, h), x = c.getContext("2d", { willReadFrequently: true }); return { c, x, w, h, paint(bg) { if (bg) { x.fillStyle = bg; x.fillRect(0, 0, w, h); } x.drawImage(b, 0, 0, w, h); return this; } }; }
const bytes = async (c, type = "image/jpeg", quality = .88) => new Uint8Array(await (await c.convertToBlob({ type, quality })).arrayBuffer());
async function edges(f) { const b = await bitmap(f), d = draw(b, 260).paint("#fff"); return corners(d.x.getImageData(0, 0, d.w, d.h)); }

let reader = null, readerLang = "", tell = () => {};
async function ocr(png, lang, step) {
  tell = step;
  const want = lang === "eng" ? "eng" : lang.includes("+") ? lang : lang + "+eng";
  if (!reader) reader = await createWorker(want, 1, { workerPath: base + "ocr/worker.min.js", corePath: base + "ocr/tesseract-core-simd-lstm.wasm.js", langPath: base + "lang", gzip: false, cacheMethod: "none", workerBlobURL: false, logger: m => m.status === "recognizing text" && tell(m.progress) });
  else if (readerLang !== want) await reader.reinitialize(want);
  readerLang = want;
  const r = await reader.recognize(new Blob([png], { type: "image/png" }), { pdfTextOnly: true }, { pdf: true, text: true });
  return { text: r.data.text, pdf: Uint8Array.from(r.data.pdf) };
}
const translate = translator(async n => unpack(n, new Uint8Array(await (await fetch(`${base}translate/${n}`)).arrayBuffer())));
const hooks = { translate,
  progress(v, text) { postMessage({ progress: v, text }); }, ocr,
  async image(f, max, alpha) { const b = await bitmap(f), d = draw(b, max).paint(alpha ? null : "#fff"); return { data: await bytes(d.c, alpha ? "image/png" : "image/jpeg"), w: d.w, h: d.h }; },
  async scan(f, pts, look) { const b = await bitmap(f), d = draw(b, 3000).paint("#fff"), r = clean(straighten(d.x.getImageData(0, 0, d.w, d.h), pts || await edges(f) || WHOLE), look), c = new OffscreenCanvas(r.width, r.height); c.getContext("2d").putImageData(r, 0, 0); return { data: await bytes(c, "image/jpeg", .82), w: r.width, h: r.height }; },
};
const ops = {
  run: a => jobs.run(a.id, a.files, a.opts, hooks), pages: f => jobs.pageCount(f), view: a => jobs.view(a.file, a.page, a.px, a.max), fields: a => jobs.fields(a.file, a.page), edges,
  async photo(a) { const b = await bitmap(a.file), d = draw(b, a.px).paint("#fff"); return { w: d.w, h: d.h, jpg: await bytes(d.c, "image/jpeg", .8) }; },
};
let line = Promise.resolve();
onmessage = ({ data: q }) => {
  if (q.answer) { asks.get(q.answer)?.(q.data); asks.delete(q.answer); return; }
  line = line.then(async () => {
    try { await ready; postMessage({ id: q.id, ok: await ops[q.op](q.arg) }); }
    catch (e) { if (!(e instanceof Fail)) console.error(e); postMessage({ id: q.id, fail: e instanceof Fail ? { code: e.code, title: e.title, help: e.help } : { code: "error", title: "Something went wrong with this file", help: /memory|alloc/i.test(e.message) ? "The file is too big for this phone. Try fewer pages, or the laptop app." : "Try again. If it fails again, use “Repair PDF” on the file first.", detail: String(e.message) } }); }
  });
};
