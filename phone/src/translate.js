// Offline translation with the engine and models Firefox uses. read(name) gives the bytes of a file in public/translate, unpacked.
export const NAMES = { en: "English", hi: "Hindi", gu: "Gujarati" };
export function language(text) {                              // seen from the letters; null when there is nothing to translate
  const n = r => (text.match(r) || []).length, c = { hi: n(/[\u0900-\u097f]/g), gu: n(/[\u0a80-\u0aff]/g), en: n(/[A-Za-z]/g) * .5 }, best = Object.keys(c).sort((a, b) => c[b] - c[a])[0];
  return c[best] >= 1 ? best : null;
}
export function translator(read) {
  let engine = null; const loaded = new Set(), words = b => new TextDecoder().decode(b);
  return async (texts, from, to, step = () => {}) => {
    const pairs = from === "en" || to === "en" ? [`${from}-${to}`] : [`${from}-en`, `en-${to}`];
    if (!engine) { const e = new Function(words(await read("bergamot.js")) + "\n;return PMTranslate;")(); e.start(words(await read("glue.js")), await read("engine.wasm.bin")); engine = e; }
    for (const p of pairs) if (!loaded.has(p)) { engine.load(p, await read(p + ".model.bin"), await read(p + ".lex.bin"), await read(p + ".vocab.bin")); loaded.add(p); }
    const parts = [], out = texts.map(() => []);
    texts.forEach((t, i) => { for (const s of from === "en" ? [t] : t.split(/(?<=[।?!])\s+/)) if (s.trim()) parts.push([i, s.trim()]); });
    for (let k = 0; k < parts.length; k += 8) { step(k / parts.length); const some = parts.slice(k, k + 8), got = engine.run(pairs, some.map(p => p[1])); some.forEach((p, j) => out[p[0]].push(got[j].trim())); }
    return out.map(p => p.join(" "));
  };
}
export async function unpack(name, bytes) {
  if (!name.endsWith(".bin")) return bytes;
  return new Uint8Array(await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
}
