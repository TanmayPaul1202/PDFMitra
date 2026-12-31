export function h(tag, props, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) { if (v == null) continue; if (k.startsWith("on")) e[k] = v; else if (["hidden", "checked", "disabled", "selected", "value", "multiple"].includes(k)) e[k] = v; else e.setAttribute(k, v); }
  e.append(...kids.flat(9).filter(k => k != null && k !== false)); return e;
}
export const put = (e, ...kids) => e.replaceChildren(...kids.flat(9).filter(k => k != null && k !== false));
export function svg(d) { const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS("http://www.w3.org/2000/svg", "path"); s.setAttribute("viewBox", "0 0 24 24"); p.setAttribute("d", d); s.append(p); return s; }
let veil = null;
export function sheet(...kids) { closeSheet(); sheet.closed = null; const back = document.activeElement; veil = h("div", { class: "veil" }, h("div", { class: "sheet", role: "dialog", "aria-modal": "true" }, kids)); veil.back = back; veil.onpointerdown = e => { if (e.target === veil) { const c = sheet.closed; closeSheet(); c?.(); } }; document.body.append(veil); return veil; }
export function closeSheet() { veil?.remove(); veil?.back?.focus?.({ preventScroll: true }); veil = null; }
export const sheetOpen = () => !!veil;
export function ask(title, text) { sheet(h("h2", {}, title), h("p", {}, text), h("button", { class: "go", onclick: closeSheet }, "OK")); }
export const COLORS = ["#1D2547", "#D32F2F", "#2340B8", "#12835A", "#8A3FC7", "#FFE14D"];
export function pickColor(value, set) { const w = h("div", { class: "dots", role: "group", "aria-label": "Colour" }), paint = () => put(w, COLORS.map((c, i) => h("button", { style: `background:${c}`, "aria-label": ["Dark blue", "Red", "Blue", "Green", "Purple", "Yellow"][i], "aria-pressed": c === value, onclick() { value = c; set(c); paint(); } }))); paint(); return w; }
