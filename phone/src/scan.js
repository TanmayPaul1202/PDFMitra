// Finds a sheet of paper in a photo, straightens it and cleans it up.
export function corners(img) {                              // ImageData, small. Returns 4 points 0..1, or null
  const { width: w, height: h, data } = img, g = new Uint8Array(w * h), hist = new Array(256).fill(0);
  for (let i = 0; i < g.length; i++) { const r = data[i * 4], gr = data[i * 4 + 1], b = data[i * 4 + 2]; g[i] = Math.min(r, gr, b) * .6 + (r + gr + b) / 3 * .4; }   // paper is bright and has little colour
  const s = new Uint8Array(g); for (let y = 1; y < h - 1; y++) for (let x = 1; x < w - 1; x++) { let t = 0; for (let a = -1; a < 2; a++) for (let b = -1; b < 2; b++) t += g[(y + a) * w + x + b]; s[y * w + x] = t / 9; }
  for (const v of s) hist[v]++;
  let sum = 0, sb = 0, wb = 0, best = 0, th = 128; hist.forEach((c, i) => sum += c * i);
  for (let i = 0; i < 256; i++) { wb += hist[i]; const wf = s.length - wb; if (!wb || !wf) continue; sb += i * hist[i]; const d = sb / wb - (sum - sb) / wf, v = wb * wf * d * d; if (v > best) { best = v; th = i; } }
  const mark = new Int32Array(w * h), st = []; let top = 0, topN = 0, id = 0;
  for (let i = 0; i < s.length; i++) if (s[i] > th && !mark[i]) { let n = 0; id++; st.push(i); mark[i] = id; while (st.length) { const p = st.pop(); n++; const x = p % w; for (const q of [x && p - 1, x < w - 1 && p + 1, p - w, p + w]) if (q !== false && q >= 0 && q < s.length && !mark[q] && s[q] > th) { mark[q] = id; st.push(q); } } if (n > topN) { topN = n; top = id; } }
  if (topN < w * h * .15) return null;
  const e = [[1e9], [-1e9], [-1e9], [1e9]], pt = [];
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (mark[y * w + x] === top) { const a = x + y, b = x - y; if (a < e[0][0]) { e[0][0] = a; pt[0] = [x, y]; } if (b > e[1][0]) { e[1][0] = b; pt[1] = [x, y]; } if (a > e[2][0]) { e[2][0] = a; pt[2] = [x, y]; } if (b < e[3][0]) { e[3][0] = b; pt[3] = [x, y]; } }
  const area = Math.abs(pt.reduce((t, p, i) => { const q = pt[(i + 1) % 4]; return t + p[0] * q[1] - q[0] * p[1]; }, 0)) / 2;
  if (area < w * h * .18 || topN / area < .72 || topN / area > 1.25) return null;
  return pt.map(([x, y]) => [Math.min(1, Math.max(0, (x + .5) / w)), Math.min(1, Math.max(0, (y + .5) / h))]);
}
export const WHOLE = [[0, 0], [1, 0], [1, 1], [0, 1]];

export function straighten(img, pts, limit = 1900) {
  const { width: w, height: h, data } = img, p = pts.map(([x, y]) => [x * (w - 1), y * (h - 1)]), d = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  let W = Math.max(d(p[0], p[1]), d(p[3], p[2])), H = Math.max(d(p[0], p[3]), d(p[1], p[2])); const k = Math.min(1, limit / Math.max(W, H)); W = Math.max(2, Math.round(W * k)); H = Math.max(2, Math.round(H * k));
  const [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] = p, dx1 = x1 - x2, dx2 = x3 - x2, sx = x0 - x1 + x2 - x3, dy1 = y1 - y2, dy2 = y3 - y2, sy = y0 - y1 + y2 - y3, q = dx1 * dy2 - dx2 * dy1;
  const G = (sx * dy2 - dx2 * sy) / q, I = (dx1 * sy - sx * dy1) / q, a = x1 - x0 + G * x1, b = x3 - x0 + I * x3, e = y1 - y0 + G * y1, f = y3 - y0 + I * y3, out = new ImageData(W, H), o = out.data;
  for (let y = 0, i = 0; y < H; y++) for (let x = 0; x < W; x++, i += 4) {
    const u = x / (W - 1), v = y / (H - 1), z = G * u + I * v + 1, X = Math.min(w - 1.001, Math.max(0, (a * u + b * v + x0) / z)), Y = Math.min(h - 1.001, Math.max(0, (e * u + f * v + y0) / z)), xi = X | 0, yi = Y | 0, fx = X - xi, fy = Y - yi, j = (yi * w + xi) * 4, r = j + w * 4;
    for (let c = 0; c < 3; c++) o[i + c] = (data[j + c] * (1 - fx) + data[j + 4 + c] * fx) * (1 - fy) + (data[r + c] * (1 - fx) + data[r + 4 + c] * fx) * fy;
    o[i + 3] = 255;
  }
  return out;
}

export function clean(img, look) {                          // even out the light, whiten the paper, darken the ink
  if (look === "photo") return img;
  const { width: w, height: h, data } = img, B = Math.max(8, Math.round(Math.max(w, h) / 60)), gw = Math.ceil(w / B), gh = Math.ceil(h / B), bg = new Float32Array(gw * gh * 3);
  for (let y = 0; y < gh; y++) for (let x = 0; x < gw; x++) for (let c = 0; c < 3; c++) { const v = []; for (let a = 0; a < 6; a++) for (let b = 0; b < 6; b++) v.push(data[(Math.min(h - 1, y * B + (a * B / 6 | 0)) * w + Math.min(w - 1, x * B + (b * B / 6 | 0))) * 4 + c]); v.sort((m, n) => m - n); bg[(y * gw + x) * 3 + c] = v[29]; }
  const big = new Float32Array(bg.length);                  // a dark patch borrows the paper colour around it
  for (let y = 0; y < gh; y++) for (let x = 0; x < gw; x++) for (let c = 0; c < 3; c++) { let t = 0; for (let a = -3; a < 4; a++) for (let b = -3; b < 4; b++) { const yy = y + a, xx = x + b; if (yy >= 0 && xx >= 0 && yy < gh && xx < gw) t = Math.max(t, bg[(yy * gw + xx) * 3 + c]); } big[(y * gw + x) * 3 + c] = t; }
  const sm = new Float32Array(bg.length);
  for (let y = 0; y < gh; y++) for (let x = 0; x < gw; x++) for (let c = 0; c < 3; c++) { let t = 0, n = 0; for (let a = -3; a < 4; a++) for (let b = -3; b < 4; b++) { const yy = y + a, xx = x + b; if (yy >= 0 && xx >= 0 && yy < gh && xx < gw) { t += big[(yy * gw + xx) * 3 + c]; n++; } } sm[(y * gw + x) * 3 + c] = t / n; }
  for (let y = 0, i = 0; y < h; y++) {
    const gy = Math.min(gh - 1.001, Math.max(0, y / B - .5)), y0 = gy | 0, fy = gh > 1 ? gy - y0 : 0, r1 = Math.min(gh - 1, y0 + 1);
    for (let x = 0; x < w; x++, i += 4) {
      const gx = Math.min(gw - 1.001, Math.max(0, x / B - .5)), xq = gx | 0, fx = gw > 1 ? gx - xq : 0, x1 = Math.min(gw - 1, xq + 1); let lum = 0;
      for (let c = 0; c < 3; c++) { const b = (sm[(y0 * gw + xq) * 3 + c] * (1 - fx) + sm[(y0 * gw + x1) * 3 + c] * fx) * (1 - fy) + (sm[(r1 * gw + xq) * 3 + c] * (1 - fx) + sm[(r1 * gw + x1) * 3 + c] * fx) * fy; let v = data[i + c] / Math.max(30, b); lum += v / 3; v = (v - .22) / .66; data[i + c] = 255 * Math.min(1, Math.max(0, v)); }
      if (look === "bw") { const v = Math.min(1, Math.max(0, (lum - .55) / .22)) * 255; data[i] = data[i + 1] = data[i + 2] = v; }
    }
  }
  return img;
}
