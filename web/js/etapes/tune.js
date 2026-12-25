// Formules de l'étape Couleurs (P8), copies exactes de app/color_ops.py (tune, gas_compose, gradient_apply, star_colors,
// compose), pour l'aperçu en direct.
// Aucune dépendance : testé hors navigateur contre la version Python (tests/test_tune_js.py).

export function hueMatrix(deg) {
  const a = deg * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), k = 1 / 3, q = Math.sqrt(k);
  return [c + (1 - c) * k, k * (1 - c) - q * s, k * (1 - c) + q * s,
          k * (1 - c) + q * s, c + k * (1 - c), k * (1 - c) - q * s,
          k * (1 - c) - q * s, k * (1 - c) + q * s, c + k * (1 - c)];
}

const TONE_SH = 0.25, TONE_HL = 0.20, CLARTE_SIGMA = 0.012;     // comme app/color_ops.py

export function toneCurve(L, om, hl) {
  L = L < 0 ? 0 : L > 1 ? 1 : L;
  const s1 = L * (1 - L) * (1 - L) * 6.75, s2 = L * L * L * (1 - L) * (256 / 27);
  const v = L + TONE_SH * om * s1 - TONE_HL * hl * s2;
  return v < 0 ? 0 : v > 1 ? 1 : v;
}

export function boxRadius(width) {
  const sig = CLARTE_SIGMA * width, w = Math.sqrt(12 * sig * sig / 3 + 1);
  return Math.max(1, Math.round((w - 1) / 2));
}

// trois passes de moyenne glissante horizontale puis verticale, bords répétés (= color_ops.box_blur3)
export function boxBlur3(src, w, h, r) {
  let a = Float32Array.from(src), b = new Float32Array(src.length);
  const n = 2 * r + 1;
  const pass = (inp, out, len, count, stride, step) => {
    for (let k = 0; k < count; k++) {
      const o = k * stride;
      let acc = 0;
      for (let j = -r; j <= r; j++) acc += inp[o + Math.min(Math.max(j, 0), len - 1) * step];
      for (let i = 0; i < len; i++) {
        out[o + i * step] = acc / n;
        acc += inp[o + Math.min(i + r + 1, len - 1) * step] - inp[o + Math.max(i - r, 0) * step];
      }
    }
  };
  for (let it = 0; it < 3; it++) {
    pass(a, b, w, h, w, 1); [a, b] = [b, a];
    pass(a, b, h, w, 1, w); [a, b] = [b, a];
  }
  return a;
}

// réglage fin (= color_ops.tune) sur une image en flottants 0-1, entrelacée RGB (3 valeurs par pixel)
export function tuneCore(prm, sky, X, width = 0) {
  const t = +prm.temperature || 0, m = +prm.teinte || 0, rot = +prm.rotation || 0;
  const sat = +prm.saturation || 0, vib = +prm.vibrance || 0, gam = Math.max(+prm.luminosite || 1, 0.05), nb = +prm.noirs || 0;
  const sr = +prm.sat_rouge || 0, sb = +prm.sat_bleu || 0, om = +prm.ombres || 0, hl = +prm.hautes_lumieres || 0, ct = +prm.clarte || 0;
  const prot = prm.proteger_fond !== false, M = rot ? hueMatrix(rot) : null;
  const N = 2048, lut = new Float32Array(N + 1);
  for (let i = 0; i <= N; i++) lut[i] = Math.pow(i / N, 1 / gam);
  const pw = (v) => { v = cl(v) * N; const i = v | 0; return i >= N ? lut[N] : lut[i] + (lut[i + 1] - lut[i]) * (v - i); };
  const n = X.length / 3;
  const Y = new Float32Array(n * 3), W = new Float32Array(n);
  for (let p = 0; p < n; p++) {
    const r0 = X[3 * p], g0 = X[3 * p + 1], b0 = X[3 * p + 2];
    let w = cl(((r0 + g0 + b0) / 3 - sky) / 0.25); W[p] = w * w * (3 - 2 * w);
    let r = r0 * (1 + 0.12 * t), g = g0 * (1 - 0.10 * m), b = b0 * (1 - 0.12 * t);
    if (M) { const R = M[0] * r + M[1] * g + M[2] * b, G = M[3] * r + M[4] * g + M[5] * b, B = M[6] * r + M[7] * g + M[8] * b; r = R; g = G; b = B; }
    const L = (r + g + b) / 3, mx = Math.max(r, g, b), mn = Math.min(r, g, b);
    const sn = cl((mx - mn) / Math.max(mx, 1e-6));
    let f = (1 + sat) * (1 + vib * (1 - sn));
    if (sr || sb) {
      const ch = Math.max(mx - mn, 1e-6);
      f *= Math.max(1 + sr * cl((r - (g + b) / 2) / ch) + sb * cl(((g + b) / 2 - r) / ch), 0);
    }
    r = pw(L + f * (r - L)); g = pw(L + f * (g - L)); b = pw(L + f * (b - L));
    if (nb) { r = cl((r - nb) / (1 - nb)); g = cl((g - nb) / (1 - nb)); b = cl((b - nb) / (1 - nb)); }
    Y[3 * p] = cl(r); Y[3 * p + 1] = cl(g); Y[3 * p + 2] = cl(b);
  }
  let det = null;
  if (ct) {                                   // contraste local : détail de la luminance, objet seul
    const w = width || Math.round(Math.sqrt(n * 1.5)), h = n / w;
    const L2 = new Float32Array(n);
    for (let p = 0; p < n; p++) L2[p] = (Y[3 * p] + Y[3 * p + 1] + Y[3 * p + 2]) / 3;
    const bl = boxBlur3(L2, w, h, boxRadius(w));
    det = new Float32Array(n);
    for (let p = 0; p < n; p++) det[p] = 1.5 * ct * (L2[p] - bl[p]) * W[p];
  }
  for (let p = 0; p < n; p++) {
    let r = Y[3 * p], g = Y[3 * p + 1], b = Y[3 * p + 2];
    if (det) { r = cl(r + det[p]); g = cl(g + det[p]); b = cl(b + det[p]); }
    if (prot) { const w = W[p]; r = X[3 * p] * (1 - w) + r * w; g = X[3 * p + 1] * (1 - w) + g * w; b = X[3 * p + 2] * (1 - w) + b * w; }
    if (om || hl) {                           // courbe comptée depuis le niveau du ciel (= color_ops.tune)
      const L1 = (r + g + b) / 3;
      if (L1 > sky) {
        const u = cl((L1 - sky) / Math.max(1 - sky, 1e-6)), k = (sky + toneCurve(u, om, hl) * (1 - sky)) / Math.max(L1, 1e-6);
        r = r * k; g = g * k; b = b * k;
      }
    }
    Y[3 * p] = cl(r); Y[3 * p + 1] = cl(g); Y[3 * p + 2] = cl(b);
  }
  return Y;
}

const cl = (v) => v < 0 ? 0 : v > 1 ? 1 : v;

// RGBA 8 bits -> flottants RGB entrelacés
export function toFloat(rgba) {
  const n = rgba.length / 4, X = new Float32Array(n * 3);
  for (let p = 0, i = 0; p < n; p++, i += 4) { X[3 * p] = rgba[i] / 255; X[3 * p + 1] = rgba[i + 1] / 255; X[3 * p + 2] = rgba[i + 2] / 255; }
  return X;
}

// ------------------------------------------------------------------ couleurs en direct (= color_ops.py)
export const FIDELE = [[1.0, 0.16, 0.12], [0.10, 0.82, 0.92]];
export const PALETTES = { hoo: [[1.0, 0.0, 0.15], [0.0, 1.0, 1.0]], cuivre_bleu: [[1.7, 0.75, 0.0], [0.0, 0.5, 1.4]] };

export function hexRgb(h) {
  h = String(h).replace("#", "");
  return [0, 2, 4].map(i => parseInt(h.slice(i, i + 2), 16) / 255);
}

export function gasColors(prm) {
  if ((prm.registre || "fidele") === "fidele") return FIDELE;
  if ((prm.palette || "perso") === "perso") {
    const nz = (c) => { const m = Math.max(...c, 1e-6); return c.map(v => v / m); };
    return [nz(hexRgb(prm.c_ha || "#ff5a2a")), nz(hexRgb(prm.c_oiii || "#26c4e8"))];
  }
  return PALETTES[prm.palette];
}

function gasSignal(x, fond, gain, lum) {
  const s = (x - fond) * gain;
  return s > 0 ? Math.pow(cl(s / Math.max(1 - fond, 1e-6)), 1 / Math.max(lum, 0.05)) * (1 - fond) : s;
}

// couleurs par gaz (= color_ops.gas_compose) : X calque sans étoiles, Ha / Oi gaz débruités (flottants 0-1)
export function gasCompose(X, Ha, Oi, g, prm, width) {
  const n = Ha.length, fh = g.fh, fo = g.fo, alpha = g.alpha, sh = g.sh;
  const pur = prm.oiii_pur ?? 1, hl = +(prm.ha_lum ?? 1), gain = +(prm.oiii_gain ?? 1.8), ol = +(prm.oiii_lum ?? 1);
  const c = +(prm.ha_contraste || 0), k = cl(+(prm.force_gaz ?? 1));
  let hs = new Float32Array(n);
  const os = new Float32Array(n);
  for (let p = 0; p < n; p++) {
    hs[p] = gasSignal(Ha[p], fh, 1.0, hl);
    os[p] = gasSignal(Oi[p] - pur * alpha * (Ha[p] - fh), fo, gain, ol);
  }
  if (c > 0) {
    const bl = boxBlur3(hs, width, n / width, boxRadius(width));
    for (let p = 0; p < n; p++) hs[p] = hs[p] + 1.5 * c * (hs[p] - bl[p]) * cl(hs[p] / Math.max(sh, 1e-6));
  }
  const [ca, co] = gasColors(prm), fond = (fh + fo) / 2, Y = new Float32Array(n * 3);
  for (let p = 0; p < n; p++)
    for (let j = 0; j < 3; j++) Y[3 * p + j] = X[3 * p + j] * (1 - k) + cl(fond + ca[j] * hs[p] + co[j] * os[p]) * k;
  return Y;
}

// dégradé de deux couleurs (= color_ops.gradient_apply) : ls luminance lissée, gs niveaux mesurés
export function gradientApply(X, ls, gs, c1, c2, force, etendue) {
  const n = ls.length, { bas, bruit, p60, hi } = gs;
  const lo = bas + (1 - cl(+etendue)) * Math.max(p60 - bas, 0);
  const rampe = Math.max(4 * bruit, 0.04 * (hi - lo), 1e-6), a = hexRgb(c1), b = hexRgb(c2);
  const f = Math.min(Math.max(+force, 0), 1.5), Y = new Float32Array(n * 3);
  for (let p = 0; p < n; p++) {
    let w = cl((ls[p] - lo) / rampe); w = w * w * (3 - 2 * w);
    const t = cl((ls[p] - lo) / Math.max(hi - lo, 1e-6));
    const c0 = a[0] * (1 - t) + b[0] * t, c1_ = a[1] * (1 - t) + b[1] * t, c2_ = a[2] * (1 - t) + b[2] * t;
    const m = Math.max((c0 + c1_ + c2_) / 3, 1e-6), L = (X[3 * p] + X[3 * p + 1] + X[3 * p + 2]) / 3, k = f * w, q = L / m;
    Y[3 * p] = cl(X[3 * p] * (1 - k) + cl(q * c0) * k);
    Y[3 * p + 1] = cl(X[3 * p + 1] * (1 - k) + cl(q * c1_) * k);
    Y[3 * p + 2] = cl(X[3 * p + 2] * (1 - k) + cl(q * c2_) * k);
  }
  return Y;
}

// couleur des étoiles (= color_ops.star_colors), sur un calque RGBA 8 bits ; renvoie des flottants RGB entrelacés
export function starColors(rgba, K, vert = 1) {
  const n = rgba.length / 4, S = new Float32Array(n * 3);
  for (let p = 0, i = 0; p < n; p++, i += 4) {
    const r = rgba[i] / 255, g = rgba[i + 1] / 255 * vert, b = rgba[i + 2] / 255, L = (r + g + b) / 3;
    const gain = 1 + (K - 1) * (1 - cl((L - 0.6) / 0.35));
    S[3 * p] = cl(L + gain * (r - L)); S[3 * p + 1] = cl(L + gain * (g - L)); S[3 * p + 2] = cl(L + gain * (b - L));
  }
  return S;
}

const BASE_KEYS = ["base", "registre", "palette", "c_ha", "c_oiii", "oiii_gain", "oiii_lum", "oiii_pur", "ha_lum", "ha_contraste",
  "force_gaz", "c1", "c2", "etendue", "force_degrade"];

// calque couleur complet (= color_ops.compose) puis étoiles fusionnées en écran ; écrit l'image RGBA dans out
export function composeLive(prm, src, out, original = false) {
  const X = src.X;
  let Y;
  // la base et les étoiles ne sont recalculées que si leurs propres réglages changent (déplacer un curseur du réglage
  // fin ne refait que le réglage fin)
  const memo = (slot, key, fn) => { const c = src[slot]; if (c && c.key === key) return c.v; const v = fn(); src[slot] = { key, v }; return v; };
  if (original) Y = X;
  else {
    const kb = JSON.stringify(BASE_KEYS.map(k => prm[k]));
    const B = memo("_base", kb, () => {
      if (prm.base === "gaz" && src.gaz) return gasCompose(X, src.gaz.ha, src.gaz.oiii, src.gaz, prm, src.w);
      if (prm.base === "degrade" && src.degrade)
        return gradientApply(X, src.degrade.ls, src.degrade, prm.c1, prm.c2, prm.force_degrade ?? 0.5, prm.etendue ?? 1);
      return X;
    });
    Y = tuneCore(prm, src.sky, B, src.w);
  }
  const K = original ? 1 : +(prm.K ?? 1), vf = !original && prm.vert ? (src.vert || 1) : 1;
  const S = src.stars ? memo("_stars", K + "|" + vf, () => starColors(src.stars, K, vf)) : null;
  const n = Y.length / 3;
  for (let p = 0, i = 0; p < n; p++, i += 4) {
    for (let j = 0; j < 3; j++) {
      let v = cl(Y[3 * p + j]);
      if (S) v = 1 - (1 - v) * (1 - S[3 * p + j]);
      out[i + j] = cl(v) * 255 + 0.5;
    }
    out[i + 3] = 255;
  }
}

// ancien point d'entrée (réglage fin seul sur une base 8 bits), gardé pour les tests
export function liveTune(prm, sky, base, stars, out, original, width = 0) {
  const X = toFloat(base), Y = original ? X : tuneCore(prm, sky, X, width);
  const n = Y.length / 3;
  for (let p = 0, i = 0; p < n; p++, i += 4) {
    let r = cl(Y[3 * p]), g = cl(Y[3 * p + 1]), b = cl(Y[3 * p + 2]);
    if (stars) {
      r = 1 - (1 - r) * (1 - stars[i] / 255); g = 1 - (1 - g) * (1 - stars[i + 1] / 255); b = 1 - (1 - b) * (1 - stars[i + 2] / 255);
    }
    out[i] = cl(r) * 255 + 0.5; out[i + 1] = cl(g) * 255 + 0.5; out[i + 2] = cl(b) * 255 + 0.5; out[i + 3] = 255;
  }
}
