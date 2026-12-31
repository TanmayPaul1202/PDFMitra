import { scene, SECONDS } from "./scenes.js";
const still = matchMedia("(prefers-reduced-motion: reduce)"), all = (s, e = document) => [...e.querySelectorAll(s)];
// ---- moving pictures: only the ones someone is looking at
const playing = new Map(); let ticking = false;
function tick(now) {
  for (const [svg, p] of playing) { if (now - p.last < 30) continue; p.last = now; const v = (now - p.t0) / SECONDS / 1000; svg.innerHTML = scene(svg.dataset.film, v % 1); if (v >= 1 && p.end) { p.t0 = now; p.end(); } }
  ticking = playing.size > 0 && !document.hidden; if (ticking) requestAnimationFrame(tick);
}
function play(svg, end) { if (still.matches || playing.has(svg)) return; playing.set(svg, { t0: performance.now(), last: 0, end }); if (!ticking) { ticking = true; requestAnimationFrame(tick); } }
function stop(svg) { if (playing.delete(svg)) svg.innerHTML = scene(svg.dataset.film, .8); }
document.addEventListener("visibilitychange", () => { if (!document.hidden && playing.size && !ticking) { ticking = true; requestAnimationFrame(tick); } });

const main = document.querySelector(".paper svg"), demos = all("[data-demo]"); let chosen = false;
function show(b) { demos.forEach(x => x.setAttribute("aria-pressed", x === b)); main.dataset.film = b.dataset.demo; main.innerHTML = scene(main.dataset.film, still.matches ? .8 : 0); if (playing.has(main)) playing.get(main).t0 = performance.now(); }
demos.forEach(b => b.onclick = () => { chosen = true; show(b); });
const next = () => { if (!chosen) show(demos[(demos.findIndex(b => b.getAttribute("aria-pressed") === "true") + 1) % demos.length]); };
new IntersectionObserver(([e]) => e.isIntersecting ? play(main, next) : playing.delete(main)).observe(main);

const cards = all(".tools li");
if (matchMedia("(hover: hover)").matches) cards.forEach(c => { const s = c.querySelector("svg"); c.onmouseenter = () => play(s); c.onmouseleave = () => stop(s); });
else {                                                       // on a phone, the row in the middle of the screen moves
  const io = new IntersectionObserver(es => es.forEach(e => { const s = e.target.querySelector("svg"); e.isIntersecting ? play(s) : stop(s); }), { rootMargin: "-42% 0px -42% 0px" }); cards.forEach(c => io.observe(c));
}
// ---- language of the example page
all("[data-lang]").forEach(b => b.onclick = () => { all("[data-lang]").forEach(x => x.setAttribute("aria-pressed", x === b)); all(".sheet [lang]").forEach(p => { p.hidden = p.lang !== b.dataset.lang; }); });

// ---- downloads: put the right one first, and say so when it isn't there yet
const ua = navigator.userAgent, state = document.getElementById("state"), android = /Android/i.test(ua), apple = /iPhone|iPad|Macintosh/i.test(ua);
if (android) { const [w, a] = all(".get a"); w.before(a); a.classList.remove("two"); w.classList.add("two"); }
if (apple) state.textContent = "PDFMitra is for Windows laptops and Android phones. There is no iPhone or Mac version yet.";
fetch("https://api.github.com/repos/TanmayPaul1202/PDFMitra/releases/latest").then(async r => {
  if (r.status === 404) { all("[data-get]").forEach(a => { a.removeAttribute("href"); a.setAttribute("aria-disabled", "true"); a.textContent = a.dataset.get === "win" ? "Windows: coming soon" : "Android: coming soon"; }); state.textContent = "The downloads will be here soon."; return; }
  if (!r.ok) return; const v = await r.json();
  for (const [k, end] of [["win", ".exe"], ["apk", ".apk"]]) { const f = v.assets.find(x => x.name.endsWith(end)); if (!f) continue; all(`[data-get=${k}]`).forEach(a => { a.href = f.browser_download_url; }); document.querySelector(`[data-size=${k}]`).textContent = `${Math.round(f.size / 1e6)} MB${k === "apk" ? ", for Android 8 or newer" : ""}`; }
}).catch(() => {});                                          // the plain links keep working
