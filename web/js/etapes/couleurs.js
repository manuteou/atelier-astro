// P8 : toutes les couleurs en direct. composeLive (tune.js) reproduit exactement app/color_ops.py:compose et
// star_colors ; l'application en pleine résolution passe par Python. Les calculs lents (séparation des gaz, base
// calculée) sont faits par le serveur, en travail suivi, quand un de leurs réglages change.
import { h, S, api, toast, fileUrl } from "../core.js";
import { initEditor, defaultsOf, visible } from "../editeur.js";
import { watchJob } from "../travaux.js";
import { composeLive, toFloat } from "./tune.js";
export { hueMatrix, liveTune, toneCurve, boxRadius, boxBlur3 } from "./tune.js";

export function loadImg(url) {
  return new Promise((ok, ko) => { const im = new Image(); im.onload = () => ok(im); im.onerror = () => ko(new Error("aperçu introuvable : " + url)); im.src = url; });
}

export function pixels(im, w, h) {
  const c = document.createElement("canvas"); c.width = w; c.height = h;
  const x = c.getContext("2d"); x.drawImage(im, 0, 0, w, h);
  return x.getImageData(0, 0, w, h).data;
}

async function u16(rel) {
  const r = await fetch(fileUrl(rel));
  if (!r.ok) throw new Error("calque introuvable : " + rel);
  const a = new Uint16Array(await r.arrayBuffer()), f = new Float32Array(a.length);
  for (let i = 0; i < a.length; i++) f[i] = a[i] / 65535;
  return f;
}

const MEMO_KEY = () => `atelier-couleurs-${S.project}`;
function memosLus() { try { return JSON.parse(localStorage.getItem(MEMO_KEY()) || "{}"); } catch { return {}; } }
function memosEcrits(m) { try { localStorage.setItem(MEMO_KEY(), JSON.stringify(m)); } catch { /* stockage indisponible : mémos de la séance */ } }

/** Clé des calculs lents dont dépend l'aperçu : base et, selon la base, débruitages ou force de la base calculée. */
function cleSources(step, v) {
  const lents = v.base === "gaz" ? step.lents.gaz : ["objet", "dore", "froid", "hii"].includes(v.base) ? step.lents.base : [];
  return JSON.stringify([v.base, ...lents.map(k => v[k])]);
}

export function liveTuner(step) {
  const first = !S.edit[step.id];
  const vals = initEditor(step)[0];
  if (first && !step.state.variants?.length && step.state.params) Object.assign(vals, step.state.params);   // projet repris
  const canvas = h("canvas", { class: "live-canvas" });
  const status = h("span", { class: "muted" }, "chargement de l'aperçu…");
  const wrap = h("div", { class: "live" });
  let src = null, srcKey = null, showOrig = false, pending = false, loading = null;
  const memos = memosLus();

  const draw = () => {
    if (!src || pending) return;
    pending = true;
    requestAnimationFrame(() => {
      pending = false;
      const ctx = canvas.getContext("2d");
      const img = ctx.createImageData(src.w, src.h);
      composeLive(vals, src, img.data, showOrig);
      ctx.putImageData(img, 0, 0);
    });
  };

  async function charger() {
    const key = cleSources(step, vals);
    if (key === srcKey && src) { draw(); return; }
    const mine = Symbol(); loading = mine;
    try {
      let L = await api("POST", `/api/projects/${S.project}/couleurs/live`, { params: vals });
      if (L.manque) {
        const noms = { gaz: "séparation et débruitage des gaz", base: "base calculée" };
        status.textContent = "préparation : " + L.manque.map(m => noms[m]).join(", ") + "… (quelques secondes)";
        const r = await api("POST", `/api/projects/${S.project}/couleurs/prepare`, { params: vals });
        if (r.job) {
          const j = await watchJob(r.job);
          if (j.status !== "terminé") { status.textContent = "préparation interrompue : " + (j.error || j.status); return; }
        }
        if (loading !== mine) return;
        L = await api("POST", `/api/projects/${S.project}/couleurs/live`, { params: vals });
        if (L.manque) throw new Error("préparation incomplète : " + L.manque.join(", "));
      }
      if (loading !== mine) return;
      const bi = await loadImg(fileUrl(L.base));
      const w = L.lw, hh = L.lh;
      const si = L.stars ? await loadImg(fileUrl(L.stars)) : null;
      const s2 = { w, h: hh, sky: L.sky, X: toFloat(pixels(bi, w, hh)), stars: si ? pixels(si, w, hh) : null, vert: L.vert || 1 };
      if (L.gaz) s2.gaz = { ...L.gaz, ha: await u16(L.gaz.ha), oiii: await u16(L.gaz.oiii) };
      if (L.degrade) s2.degrade = { ...L.degrade, ls: await u16(L.degrade.ls) };
      if (loading !== mine) return;
      src = s2; srcKey = key;
      canvas.width = w; canvas.height = hh;
      status.textContent = `aperçu ${w}×${hh} (image ${L.w}×${L.h})` + (L.stars ? ", étoiles comprises" : ", sans calque d'étoiles") +
        ` · ciel mesuré ${L.sky.toFixed(3)}. Aperçu réduit : le rendu pleine résolution peut différer très légèrement.`;
      draw();
      renderMemos();
    } catch (e) { status.textContent = e.message; toast(e.message, true); }
  }

  // ---------------------------------------------------------------- champs, par sections
  const sliders = h("div", { class: "live-sliders" });
  const byName = Object.fromEntries(step.params.map(p => [p.name, p]));
  const ouvertes = new Set(["Base", "Couleurs par gaz", "Dégradé", "Réglage fin", "Étoiles"]);
  const onChange = (name) => {
    if (name === "teinte_pretes" && vals.teinte_pretes !== "perso" && step.teintes?.[vals.teinte_pretes])
      [vals.c1, vals.c2] = step.teintes[vals.teinte_pretes];
    if (byName[name].type === "choice" || byName[name].type === "bool" && name !== "proteger_fond" && name !== "vert" || name === "teinte_pretes") build();
    if (cleSources(step, vals) !== srcKey) { clearTimeout(onChange.t); status.textContent = "recalcul de l'aperçu…"; onChange.t = setTimeout(charger, 600); }
    else draw();
  };
  const field = (p) => {
    if (!visible(p, vals)) return null;
    if (p.type === "bool")
      return h("label", { class: "live-check" }, h("input", { type: "checkbox", checked: !!vals[p.name], onchange: e => { vals[p.name] = e.target.checked; onChange(p.name); } }), p.label);
    if (p.type === "choice") {
      const sel = h("select", { onchange: e => { vals[p.name] = e.target.value; onChange(p.name); } },
        p.choices.map(([v, l]) => h("option", { value: v, selected: String(vals[p.name]) === String(v),
          disabled: p.name === "base" && v === "gaz" && step.gaz_possible === false }, l + (p.name === "base" && v === "gaz" && step.gaz_possible === false ? " — indisponible" : ""))));
      return h("div", { class: "live-row" }, h("label", {}, p.label), sel);
    }
    if (p.type === "color")
      return h("div", { class: "live-row" }, h("label", {}, p.label), h("input", { type: "color", value: vals[p.name] || p.default,
        oninput: e => { vals[p.name] = e.target.value; if (vals.teinte_pretes && vals.teinte_pretes !== "perso") { vals.teinte_pretes = "perso"; build(); } onChange(p.name); } }));
    const out = h("span", { class: "mono live-val" }, String(vals[p.name] ?? p.default));
    const rng = h("input", { type: "range", min: p.min, max: p.max, step: p.step, value: vals[p.name] ?? p.default,
      oninput: e => { vals[p.name] = parseFloat(e.target.value); out.textContent = e.target.value; onChange(p.name); },
      ondblclick: () => { vals[p.name] = defaultsOf(step)[p.name]; build(); onChange(p.name); }, title: (p.help ? p.help + " — " : "") + "double-clic : valeur par défaut" });
    return h("div", { class: "live-row" }, h("label", { title: p.help || "" }, p.label), rng, out);
  };
  const build = () => {
    sliders.innerHTML = "";
    for (const [titre, noms] of step.sections) {
      const champs = noms.map(n => byName[n]).filter(Boolean).map(field).filter(Boolean);
      if (!champs.length) continue;
      const det = h("details", { class: "live-section", open: ouvertes.has(titre),
        ontoggle: e => { e.target.open ? ouvertes.add(titre) : ouvertes.delete(titre); } }, h("summary", {}, titre), ...champs);
      if (titre === "Base" && vals.base === "gaz" && step.gaz_possible === false) det.append(h("div", { class: "hint" }, step.gaz_why));
      sliders.append(det);
    }
  };
  build();

  // ---------------------------------------------------------------- mémos A / B / C
  const memoBox = h("div", { class: "live-memos" });
  const strip = h("div", { class: "live-strip" });
  const renderMemos = () => {
    memoBox.innerHTML = "";
    for (const k of ["A", "B", "C"]) {
      const m = memos[k];
      memoBox.append(h("span", { class: "memo" },
        h("button", { class: "ghost small", title: "Garder l'état actuel des curseurs dans " + k, onclick: () => { memos[k] = { ...vals }; memosEcrits(memos); renderMemos(); } }, "Mémoriser " + k),
        m ? h("button", { class: "small", title: "Remettre les curseurs comme en " + k, onclick: () => { Object.assign(vals, memos[k]); build(); charger(); } }, "Rappeler " + k) : null));
    }
    const pleins = ["A", "B", "C"].filter(k => memos[k]);
    if (pleins.length >= 2) memoBox.append(h("button", { class: "ghost small", title: "Les mémos côte à côte (ceux qui partagent la base affichée)", onclick: cote }, "Côte à côte"));
  };
  function cote() {
    strip.innerHTML = "";
    for (const k of ["A", "B", "C"]) {
      const m = memos[k];
      if (!m || !src) continue;
      if (cleSources(step, m) !== srcKey) { strip.append(h("div", { class: "memo-card muted" }, `${k} : autre base ou autre préparation — « Rappeler ${k} » pour la voir`)); continue; }
      const c = h("canvas", { class: "memo-canvas" }); c.width = src.w; c.height = src.h;
      const x = c.getContext("2d"), img = x.createImageData(src.w, src.h);
      composeLive(m, src, img.data, false); x.putImageData(img, 0, 0);
      strip.append(h("div", { class: "memo-card" }, h("b", {}, k), c));
    }
    strip.append(h("button", { class: "ghost small", onclick: () => { strip.innerHTML = ""; } }, "Fermer"));
  }

  // ---------------------------------------------------------------- boutons
  const orig = h("button", { class: "ghost small", title: "Maintenir pour voir la base sans aucun réglage (couleurs naturelles, étoiles d'origine)",
    onmousedown: () => { showOrig = true; draw(); }, onmouseup: () => { showOrig = false; draw(); }, onmouseleave: () => { if (showOrig) { showOrig = false; draw(); } },
    ontouchstart: () => { showOrig = true; draw(); }, ontouchend: () => { showOrig = false; draw(); } }, "Maintenir : avant");
  const reset = h("button", { class: "ghost small", onclick: () => { Object.assign(vals, defaultsOf(step)); build(); charger(); } }, "Tout remettre par défaut");
  const why = h("div", { class: "hint suggest-why" });
  const propose = h("button", { class: "small", title: "Place les curseurs du réglage fin d'après des mesures de la base (fond, dominante, saturation) ; tu ajustes ensuite",
    onclick: async () => {
      try {
        const r = await api("POST", `/api/projects/${S.project}/couleurs/suggest`, { params: vals });
        Object.assign(vals, r.reglages); build(); draw();
        why.innerHTML = ""; why.append(h("b", {}, "Proposé d'après les mesures :"), ...r.lignes.map(l => h("div", {}, "· " + l)));
      } catch (e) { toast(e.message, true); }
    } }, "Proposer des réglages");
  wrap.append(h("div", { class: "live-view" }, canvas),
    h("div", { class: "live-panel" }, h("div", { class: "row" }, propose, orig, reset), memoBox, why, sliders, status));
  renderMemos();
  charger();
  return h("div", {}, wrap, strip);
}
