// Talks to Android when the page runs inside the app, and to the browser when it doesn't.
const N = window.Native;
const toB64 = u => { let s = ""; for (let i = 0; i < u.length; i += 32766) s += btoa(String.fromCharCode(...u.subarray(i, i + 32766))); return s; };
const from64 = t => Uint8Array.from(atob(t), c => c.charCodeAt(0));
export const inApp = !!N;
export async function keep(f, folder) {                      // saves to Downloads/PDFMitra. Returns a handle for open and share
  if (!N) return { url: URL.createObjectURL(new Blob([f.data], { type: f.mime })), f };
  if (!N.begin(f.name, f.mime, folder || "")) throw new Error("save");
  for (let i = 0; i < f.data.length; i += 786432) { if (!N.chunk(toB64(f.data.subarray(i, i + 786432)))) throw new Error("save"); await new Promise(r => setTimeout(r)); }
  const uri = N.end(); if (!uri) throw new Error("save");
  return { uri, f };
}
export const openFile = h => N ? N.open(h.uri, h.f.mime) : (window.open(h.url), true);
export function share(hs) {
  if (N) return N.share(hs.map(h => h.uri).join("\n"), hs[0].f.mime);
  const files = hs.map(h => new File([h.f.data], h.f.name, { type: h.f.mime }));
  if (navigator.canShare?.({ files })) navigator.share({ files }).catch(() => {}); else hs.forEach(download);
}
export function download(h) { const a = document.createElement("a"); a.href = h.url; a.download = h.f.name; a.click(); }
export const decode = data => { const r = N?.decode(toB64(data)); return r ? from64(r) : null; };
export async function incoming() {                           // files sent here from other apps
  if (!N) return [];
  const out = []; for (const f of JSON.parse(N.incoming())) { try { out.push({ name: f.name, type: f.type, data: new Uint8Array(await (await fetch(f.path)).arrayBuffer()) }); } catch {} }
  return out;
}
