// Runs the Bergamot translation engine (the one in Firefox) with everything handed to it as bytes, so nothing is fetched.
// The same file is used by the phone app (in a worker) and by the laptop app (in V8).
var PMTranslate = (() => {
  const GEMM = { int8_prepare_a: "int8PrepareAFallback", int8_prepare_b: "int8PrepareBFallback", int8_prepare_b_from_transposed: "int8PrepareBFromTransposedFallback", int8_prepare_b_from_quantized_transposed: "int8PrepareBFromQuantizedTransposedFallback", int8_prepare_bias: "int8PrepareBiasFallback", int8_multiply_and_add_bias: "int8MultiplyAndAddBiasFallback", int8_select_columns_of_b: "int8SelectColumnsOfBFallback" };
  const CONFIG = "beam-size: 1\nnormalize: 1.0\nword-penalty: 0\ncpu-threads: 0\ngemm-precision: int8shiftAlphaAll\nskip-cost: true\nalignment: soft\nquiet: true\nquiet-translation: true\nmax-length-break: 128\nmini-batch-words: 1024\nworkspace: 128\nmax-length-factor: 2.0\n";
  let M = null, service = null; const models = {};
  function start(glue, wasm) {
    if (M) return;
    const mod = new WebAssembly.Module(wasm), g = globalThis; let ready = false;
    const Module = { wasmBinary: wasm, print() {}, printErr() {}, onRuntimeInitialized() { ready = true; },
      instantiateWasm(info, accept) { const i = new WebAssembly.Instance(mod, { ...info, wasm_gemm: Object.fromEntries(Object.entries(GEMM).map(([k, n]) => [k, (...a) => Module.asm[n](...a)])) }); accept(i); return {}; } };
    (new Function("Module", "globalThis", glue + "\n;return Module;"))(Module, g);
    if (!ready && !Module.BlockingService) throw new Error("engine not ready"); M = Module; service = new M.BlockingService({ cacheSize: 0 });
  }
  const mem = (b, align) => { const m = new M.AlignedMemory(b.byteLength, align); m.getByteArrayView().set(new Int8Array(b.buffer, b.byteOffset, b.byteLength)); return m; };
  function load(pair, model, lex, vocab) { if (models[pair]) return; const v = new M.AlignedMemoryList(); v.push_back(mem(vocab, 64)); models[pair] = new M.TranslationModel(CONFIG, mem(model, 256), mem(lex, 64), v, null); }
  function run(pairs, texts) {                                // one or two steps (Hindi to Gujarati goes through English)
    if (!texts.length) return []; const input = new M.VectorString(), opts = new M.VectorResponseOptions();
    for (const t of texts) { input.push_back(t); opts.push_back({ qualityScores: false, alignment: false, html: false }); }
    const r = pairs.length > 1 ? service.translateViaPivoting(models[pairs[0]], models[pairs[1]], input, opts) : service.translate(models[pairs[0]], input, opts), out = [];
    for (let i = 0; i < r.size(); i++) out.push(r.get(i).getTranslatedText()); input.delete(); opts.delete(); r.delete(); return out;
  }
  return { start, load, run };
})();
