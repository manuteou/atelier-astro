// Exploration des travaux terminés : une carte par cible, puis ses images finales, sa fiche PDF et ses notes.
// Lecture seule ; les dossiers viennent de « FINAUX TRAITES » (ou du dossier réglé dans Réglages).
import { $, h, api, toast, openDlg, closeDlg } from "./core.js";
import { waitJob } from "./travaux.js";

const enc = (rel) => rel.split("/").map(encodeURIComponent).join("/");
const vign = (rel, l = 480) => `/galerie/vignette/${enc(rel)}?l=${l}`;
const fich = (rel) => `/galerie/fichier/${enc(rel)}`;
const GENRE = { colorise: "colorisée", naturel: "naturelle", stack_brut: "stack brut", partage: "partage", autre: "" };
const TYPE = { nebuleuse: "nébuleuse", "nébuleuse": "nébuleuse", galaxie: "galaxie", amas: "amas" };

let data = null, filtre = "", lb = null;

export async function openExplorer() {
  let box = $("#explorer");
  if (!box) {
    box = h("section", { id: "explorer", class: "explorer" });
    document.body.append(box);
  }
  box.classList.remove("hidden");
  document.body.classList.add("explorer-open");
  box.innerHTML = "";
  box.append(h("div", { class: "muted", style: "padding:40px" }, "Lecture des travaux terminés…"));
  try {
    data = await api("GET", "/api/galerie");
  } catch (e) { toast(e.message, true); closeExplorer(); return; }
  grille();
}

export function closeExplorer() {
  $("#explorer")?.classList.add("hidden");
  document.body.classList.remove("explorer-open");
  fermerLb();
}

function barre(titre, retour) {
  return h("div", { class: "ex-bar" },
    retour ? h("button", { class: "ghost", onclick: retour }, "← Toutes les cibles") : null,
    h("h1", {}, titre),
    h("div", { class: "spacer" }),
    retour ? null : h("input", { type: "search", placeholder: "Chercher une cible, un lieu…", value: filtre,
      oninput: (e) => { filtre = e.target.value; remplir(); } }),
    retour ? null : h("button", { class: "ghost", title: "Un dossier par objet, un sous-dossier par travail (déplacements seulement)", onclick: dlgRanger }, "Ranger par objet…"),
    retour ? null : h("button", { class: "ghost", title: "Fabriquer un site web de ces travaux et le publier (GitHub Pages)", onclick: dlgSite }, "Publier le site…"),
    h("button", { class: "ghost", onclick: closeExplorer }, "Fermer ✕"));
}

function grille() {
  const box = $("#explorer");
  box.innerHTML = "";
  const n = data.cibles.reduce((a, c) => a + c.travaux.length, 0);
  box.append(barre("Mes travaux"),
    h("div", { class: "muted small ex-sous" }, data.erreur ? data.erreur :
      `${data.cibles.length} cible(s), ${n} travail(aux) — dossier ${data.racine}`),
    h("div", { class: "ex-grille", id: "exGrille" }));
  remplir();
}

function remplir() {
  const g = $("#exGrille");
  if (!g) return;
  g.innerHTML = "";
  const f = filtre.trim().toLowerCase();
  const liste = data.cibles.filter(c => !f || [c.cible, c.nom_usuel, c.type, ...c.travaux.map(t => `${t.lieu} ${t.date}`)]
    .join(" ").toLowerCase().includes(f));
  if (!liste.length) {
    g.append(h("div", { class: "muted" }, data.cibles.length ? "Aucune cible ne correspond." :
      "Aucun travail terminé trouvé ici. « Finaliser le travail » (P12 / P13) y range les images finales et la fiche."));
    return;
  }
  for (const c of liste) {
    const t0 = c.travaux[0];
    g.append(h("div", { class: "ex-carte", onclick: () => detail(c), title: "Voir les images et la fiche" },
      h("div", { class: "ex-img" }, c.couverture ? h("img", { src: vign(c.couverture), loading: "lazy", alt: c.cible }) :
        h("span", { class: "muted" }, "pas d'image")),
      h("div", { class: "ex-leg" },
        h("b", {}, c.cible),
        c.nom_usuel ? h("span", { class: "ex-usuel" }, c.nom_usuel) : null,
        h("span", { class: "muted small" }, [TYPE[c.type] || c.type, t0.lieu, t0.date || t0.modifie].filter(Boolean).join(" · ")),
        h("span", { class: "small" },
          c.travaux.length > 1 ? `${c.travaux.length} traitements` : "",
          c.travaux.some(t => t.fiches.length) ? h("span", { class: "chip small" }, "fiche PDF") : null))));
  }
}

function detail(c) {
  const box = $("#explorer");
  box.innerHTML = "";
  box.append(barre(c.nom_usuel ? `${c.cible} — ${c.nom_usuel}` : c.cible, grille));
  for (const t of c.travaux) {
    const f = t.faits || {};
    const infos = [t.lieu && `lieu : ${t.lieu}`, (t.date || t.modifie) && `nuit(s) : ${t.date || "—"}`,
      f.appareil, f.integration && `intégration ${f.integration}`, f.poses && `${f.poses} poses`, f.ciel && `ciel ${f.ciel}`]
      .filter(Boolean);
    const notesBox = h("pre", { class: "ex-notes hidden" });
    const pdfBox = h("div", { class: "ex-pdf hidden" });
    const sec = h("div", { class: "ex-travail" },
      h("div", { class: "ex-thead" },
        h("h2", {}, (t.lieu || t.date ? [t.lieu, t.date].filter(Boolean).join(" — ") : t.id) + (t.version > 1 ? ` · traitement ${t.version}` : "")),
        h("span", { class: "muted small" }, `traité le ${t.modifie}`),
        h("div", { class: "spacer" }),
        ...t.fiches.map(p => h("button", { class: "small", onclick: () => basculerPdf(pdfBox, p) }, `Fiche PDF${t.fiches.length > 1 ? " · " + p.nom : ""}`)),
        t.notes ? h("button", { class: "ghost small", onclick: () => basculerNotes(notesBox, t.notes) }, "Notes") : null,
        h("button", { class: "ghost small", title: "Découper l'image au format d'un support (plaque UV…) en pleine résolution", onclick: () => dlgImpression(t, c) }, "Imprimer…"),
        h("button", { class: "ghost small", onclick: () => api("POST", "/api/galerie/ouvrir", { id: t.id }).catch(e => toast(e.message, true)) }, "Dossier")),
      infos.length ? h("div", { class: "muted small ex-infos" }, infos.join(" · ")) : null,
      h("div", { class: "ex-images" }, t.images.map((im, i) =>
        h("figure", { onclick: () => ouvrirLb(t.images, i, c.cible) },
          h("img", { src: vign(im.chemin, 360), loading: "lazy", alt: im.nom }),
          h("figcaption", { class: "small" }, [GENRE[im.genre], im.version > 1 ? `v${im.version}` : ""].filter(Boolean).join(" ") || im.nom)))),
      pdfBox, notesBox);
    box.append(sec);
  }
  box.scrollTop = 0;
}

function basculerPdf(el, p) {
  const on = el.classList.toggle("hidden");
  if (!on && !el.firstChild) {
    el.append(h("div", { class: "ex-pdf-bar" }, h("span", { class: "small muted" }, p.nom), h("div", { class: "spacer" }),
      h("a", { href: fich(p.chemin), target: "_blank", class: "small" }, "ouvrir dans un onglet ↗")),
      h("iframe", { src: fich(p.chemin), title: p.nom }));
  }
}

async function basculerNotes(el, rel) {
  const on = el.classList.toggle("hidden");
  if (!on && !el.textContent) {
    try { el.textContent = (await api("GET", `/api/galerie/notes/${enc(rel)}`)).texte; }
    catch (e) { el.textContent = e.message; }
  }
}

// ------------------------------------------------------------------ visionneuse plein écran
function ouvrirLb(images, i, titre) {
  fermerLb();
  const img = h("img", { alt: "" });
  const leg = h("span", { class: "small" });
  const voir = (k) => {
    i = (k + images.length) % images.length;
    const im = images[i];
    img.src = vign(im.chemin, 1600);            // rapide d'abord, pleine résolution ensuite
    const full = new Image();
    full.onload = () => { if (images[i] === im) img.src = full.src; };
    full.src = fich(im.chemin);
    leg.textContent = `${titre} — ${im.nom} (${i + 1}/${images.length})`;
  };
  lb = h("div", { class: "modal ex-lb", onclick: (e) => { if (e.target === lb || e.target === img.parentNode) fermerLb(); } },
    h("div", { class: "viewer-bar" }, leg, h("div", { class: "spacer" }),
      h("a", { class: "small", target: "_blank", onclick: (e) => { e.currentTarget.href = fich(images[i].chemin); } , href: "#" }, "pleine taille ↗"),
      h("button", { class: "ghost", onclick: () => voir(i - 1) }, "←"), h("button", { class: "ghost", onclick: () => voir(i + 1) }, "→"),
      h("button", { class: "ghost", onclick: fermerLb }, "Fermer ✕")),
    h("div", { class: "ex-lb-body" }, img));
  lb._key = (e) => { if (e.key === "ArrowLeft") voir(i - 1); else if (e.key === "ArrowRight") voir(i + 1); else if (e.key === "Escape") fermerLb(); };
  document.addEventListener("keydown", lb._key);
  document.body.append(lb);
  voir(i);
}

function fermerLb() {
  if (!lb) return;
  document.removeEventListener("keydown", lb._key);
  lb.remove();
  lb = null;
}

// ------------------------------------------------------------------ rangement par objet
async function dlgRanger() {
  let pl;
  try { pl = await api("GET", "/api/galerie/ranger"); } catch (e) { toast(e.message, true); return; }
  const etat = h("div", { class: "small muted", style: "margin-top:8px;white-space:pre-wrap" });
  const liste = pl.deplacements.length ? h("ul", { class: "fin-list" }, pl.deplacements.map(m => h("li", {},
      h("span", { class: "mono" }, m.src.split(/[\\/]/).pop()), " → ", h("b", { class: "mono" }, `${m.objet}/${m.travail}`),
      m.lieu_avant ? h("div", { class: "hint" }, `lieu « ${m.lieu_avant} » remplacé : mêmes nuits que le premier travail de cet objet`) : null)))
    : h("p", {}, "Tout est déjà rangé par objet.");
  const ign = pl.ignores.length ? h("details", { class: "small" }, h("summary", {}, `${pl.ignores.length} dossier(s) laissé(s) tel(s) quel(s)`),
    h("ul", {}, pl.ignores.map(i => h("li", {}, h("span", { class: "mono" }, i.nom), " — ", i.raison)))) : null;
  const go = h("button", { disabled: !pl.deplacements.length, onclick: async () => {
    go.disabled = true; etat.textContent = "Rangement…";
    try {
      const j = await waitJob((await api("POST", "/api/galerie/ranger", { confirme: true })).job);
      if (j.status !== "terminé") { etat.textContent = "Arrêté : " + (j.error || "voir le journal"); return; }
      etat.textContent = `${j.result.deplacements.length} dossier(s) rangé(s).` + (j.result.journal ? ` Liste des déplacements : ${j.result.journal}` : "");
      data = await api("GET", "/api/galerie");
      grille();
    } catch (e) { etat.textContent = "Échec : " + e.message; }
  } }, "Ranger");
  openDlg("Ranger par objet", h("div", {},
    h("p", { class: "small" }, "Un dossier par objet, un sous-dossier par travail ; un nouveau traitement des mêmes nuits devient « v2 ». ",
      "Les dossiers sont déplacés tels quels dans ", h("span", { class: "mono" }, pl.racine), " : rien n'est copié, supprimé ni écrasé."),
    liste, ign,
    h("div", { style: "display:flex;gap:8px;margin-top:14px" }, go, h("div", { class: "spacer" }), h("button", { class: "ghost", onclick: closeDlg }, "Fermer")),
    etat));
}

// ------------------------------------------------------------------ site web à publier
async function dlgSite() {
  let inf;
  try { inf = await api("GET", "/api/galerie/site"); } catch (e) { toast(e.message, true); return; }
  const titre = h("input", { type: "text", value: inf.titre || "Mes astrophotographies", style: "width:100%" });
  const depot = h("input", { type: "text", value: inf.depot, placeholder: "https://github.com/ton-compte/astro.git", style: "width:100%" });
  const etat = h("div", { class: "small muted", style: "margin-top:8px;white-space:pre-wrap" });
  const go = async (publier) => {
    if (publier && !depot.value.trim()) { toast("indique l'adresse du dépôt GitHub", true); return; }
    etat.textContent = publier ? "Fabrication puis envoi du site…" : "Fabrication du site…";
    try {
      const r = await api("POST", "/api/galerie/site", { titre: titre.value, depot: depot.value, publier });
      const j = await waitJob(r.job);
      if (j.status !== "terminé") { etat.textContent = "Échec : " + (j.error || "voir le journal"); return; }
      const x = j.result;
      etat.textContent = `${x.cibles} cible(s), ${x.travaux} travail(aux), ${x.taille_mo} Mo — dossier ${x.dossier}` +
        (x.publie === "envoyé" ? "\nEnvoyé : GitHub Pages met le site à jour en une minute environ." :
         x.publie === "inchangé" ? "\nRien de nouveau depuis la dernière publication." : "");
      if (!publier) api("POST", "/api/galerie/site/ouvrir").catch(() => {});
    } catch (e) { etat.textContent = "Échec : " + e.message; }
  };
  openDlg("Publier « Mes travaux » sur le web", h("div", {},
    h("p", { class: "small" }, "L'appli fabrique un site de fichiers (pages, images redimensionnées pour le web, fiches PDF ; jamais les FIT, TIFF ni NOTES). ",
      "Il se publie gratuitement sur GitHub Pages : ton PC peut rester éteint, personne n'a accès à l'appli."),
    h("label", { class: "small" }, "Titre du site"), titre,
    h("label", { class: "small", style: "display:block;margin-top:10px" }, "Dépôt GitHub qui recevra le site"), depot,
    h("details", { class: "small", style: "margin-top:8px" }, h("summary", {}, "Préparer le dépôt (une seule fois)"),
      h("ol", {},
        h("li", {}, "Sur github.com : « New repository », nom par exemple « astro », public, sans README."),
        h("li", {}, "Copie son adresse (https://github.com/ton-compte/astro.git) dans le champ ci-dessus."),
        h("li", {}, "Clique « Publier sur GitHub » ; la première fois, Git peut ouvrir la fenêtre de connexion à GitHub."),
        h("li", {}, "Sur le dépôt : Settings → Pages → Source « Deploy from a branch », branche « main », dossier « / (root) »."),
        h("li", {}, "Le site est à l'adresse https://ton-compte.github.io/astro/ (une minute après chaque publication)."))),
    h("div", { style: "display:flex;gap:8px;margin-top:14px" },
      h("button", { class: "ghost", onclick: () => go(false) }, "Fabriquer et voir en local"),
      h("button", { onclick: () => go(true) }, "Publier sur GitHub"),
      h("div", { class: "spacer" }),
      h("button", { class: "ghost", onclick: closeDlg }, "Fermer")),
    etat));
}

// ------------------------------------------------------------------ impression sur un support de taille fixe
const fr = (v) => String(Math.round(v * 10) / 10).replace(".", ",");
const cm = (mm) => fr(mm / 10);

async function dlgImpression(t, c) {
  let inf;
  try { inf = await api("GET", `/api/galerie/impression/${enc(t.id)}`); } catch (e) { toast(e.message, true); return; }
  if (!inf.sources.length) { toast("aucune image imprimable dans ce travail (TIFF ou JPEG HD)", true); return; }
  const st = { src: inf.sources[0], cx: 0.5, cy: 0.5, taille: 1, orientation: "auto", fond_perdu: 0, sortie: "natif",
               fmt: { ...inf.formats[0] }, image_mm: null };
  const selSrc = h("select", { onchange: () => { st.src = inf.sources[+selSrc.value]; st.cx = st.cy = 0.5; img.src = apercu(); maj(); } },
    inf.sources.map((s, i) => h("option", { value: i }, s.libelle)));
  const selFmt = h("select", { onchange: () => {
      const v = selFmt.value;
      autre.classList.toggle("hidden", v !== "autre");
      if (v !== "autre") { st.fmt = { ...inf.formats[+v] }; lmm.value = st.fmt.largeur_mm; hmm.value = st.fmt.hauteur_mm; }
      maj(); } },
    inf.formats.map((f, i) => h("option", { value: i }, f.nom)),
    h("option", { value: "autre" }, "Autre format…"));
  const lmm = h("input", { type: "number", min: 20, max: 3000, step: 1, value: st.fmt.largeur_mm, style: "width:80px", oninput: () => { st.fmt.largeur_mm = +lmm.value; st.fmt.nom = ""; maj(); } });
  const hmm = h("input", { type: "number", min: 20, max: 3000, step: 1, value: st.fmt.hauteur_mm, style: "width:80px", oninput: () => { st.fmt.hauteur_mm = +hmm.value; st.fmt.nom = ""; maj(); } });
  const retenir = h("input", { type: "checkbox" });
  const autre = h("div", { class: "small hidden", style: "margin-top:6px" }, lmm, " × ", hmm, " mm ",
    h("label", { style: "margin-left:10px" }, retenir, " retenir ce format"));
  // taille imprimée : toute la plaque, une taille enregistrée ou une taille saisie (centrée sur la plaque)
  const ilmm = h("input", { type: "number", min: 1, max: 300, step: 0.5, value: 30, style: "width:80px", oninput: () => { st.image_mm = [+ilmm.value * 10, +ihmm.value * 10]; maj(); } });
  const ihmm = h("input", { type: "number", min: 1, max: 300, step: 0.5, value: 20, style: "width:80px", oninput: () => { st.image_mm = [+ilmm.value * 10, +ihmm.value * 10]; maj(); } });
  const retenirTaille = h("input", { type: "checkbox" });
  const autreTaille = h("div", { class: "small hidden", style: "margin-top:6px" }, ilmm, " × ", ihmm, " cm ",
    h("label", { style: "margin-left:10px" }, retenirTaille, " retenir cette taille"));
  const selTaille = h("select", { onchange: () => {
      const v = selTaille.value;
      autreTaille.classList.toggle("hidden", v !== "autre");
      st.image_mm = v === "plaque" ? null : v === "autre" ? [+ilmm.value * 10, +ihmm.value * 10]
        : [inf.tailles[+v].largeur_mm, inf.tailles[+v].hauteur_mm];
      maj(); } },
    h("option", { value: "plaque" }, "toute la plaque (sélection libre du cadre)"),
    inf.tailles.map((t, i) => h("option", { value: i }, t.nom)),
    h("option", { value: "autre" }, "autre taille…"));
  const selOr = h("select", { onchange: () => { st.orientation = selOr.value; maj(); } },
    h("option", { value: "auto" }, "sens : le meilleur pour l'image"), h("option", { value: "portrait" }, "portrait"), h("option", { value: "paysage" }, "paysage"));
  const taille = h("input", { type: "range", min: 20, max: 100, value: 100, oninput: () => { st.taille = taille.value / 100; maj(); } });
  const fp = h("input", { type: "number", min: 0, max: 20, step: 0.5, value: 0, style: "width:60px", oninput: () => { st.fond_perdu = +fp.value || 0; maj(); } });
  const selSortie = h("select", { onchange: () => { st.sortie = selSortie.value; maj(); } },
    h("option", { value: "natif" }, "pleine résolution (aucun rééchantillonnage)"),
    h("option", { value: "300" }, "agrandi à 300 ppp (Lanczos)"), h("option", { value: "360" }, "agrandi à 360 ppp (Lanczos)"));
  const apercu = () => `/galerie/apercu_impression/${enc(st.src.chemin)}`;
  const img = h("img", { src: apercu(), alt: "", draggable: false });
  const bord = h("div", { class: "impr-bord" });
  const cadreEl = h("div", { class: "impr-cadre", title: "Glisse pour placer le cadre ; molette pour sa taille" }, bord);
  const scene = h("div", { class: "impr-scene" }, img, cadreEl);
  const info = h("div", { class: "small", style: "margin-top:8px;min-height:3em" });
  const etat = h("div", { class: "small muted", style: "white-space:pre-wrap" });
  let dernier = null, n = 0;
  const dessiner = (r) => {
    const W = st.src.largeur, H = st.src.hauteur, [x, y, w, hh] = r.rect;
    Object.assign(cadreEl.style, { left: `${100 * x / W}%`, top: `${100 * y / H}%`, width: `${100 * w / W}%`, height: `${100 * hh / H}%` });
    const [tl, th] = r.imprime_mm, b = r.fond_perdu;
    Object.assign(bord.style, { left: `${100 * b / tl}%`, right: `${100 * b / tl}%`, top: `${100 * b / th}%`, bottom: `${100 * b / th}%` });
    bord.style.display = b > 0 ? "block" : "none";
  };
  const maj = async () => {
    const k = ++n;
    try {
      const r = await api("POST", "/api/galerie/impression/calcul", corps());
      if (k !== n) return;
      dernier = r;
      st.cx = (r.rect[0] + r.rect[2] / 2) / st.src.largeur; st.cy = (r.rect[1] + r.rect[3] / 2) / st.src.hauteur;
      dessiner(r);
      const [gl, gh] = r.image_mm;
      info.replaceChildren(...[
        h("div", {}, h("b", {}, `${r.orientation} · image ${cm(gl)} × ${cm(gh)} cm`), r.fond_perdu ? ` + ${fr(r.fond_perdu)} mm de fond perdu par côté` : "",
          ` · découpe ${r.rect[2]} × ${r.rect[3]} px (${r.garde_pct} % de l'image)`),
        r.partiel ? h("div", {}, `Sur la plaque ${cm(r.support_mm[0])} × ${cm(r.support_mm[1])} cm posée en ${r.orientation} : centrée, ${fr(r.marges_mm[0])} mm de marge à gauche et à droite, ${fr(r.marges_mm[1])} mm en haut et en bas.`) : null,
        h("div", {}, `Résolution réelle : ${fr(r.ppp_natif)} ppp — ${r.verdict}`),
        h("div", { class: "muted" }, r.agrandi ? `Fichier agrandi à ${fr(r.ppp)} ppp (${r.pixels[0]} × ${r.pixels[1]} px) : plus doux, sans détail ajouté.`
          : `Fichier : ${r.pixels[0]} × ${r.pixels[1]} px à ${fr(r.ppp)} ppp, imprimé exactement à ${cm(r.imprime_mm[0])} × ${cm(r.imprime_mm[1])} cm.`)].filter(Boolean));
    } catch (e) { if (k === n) info.textContent = e.message; }
  };
  const corps = () => ({ travail: t.id, chemin: st.src.chemin, nom: st.fmt.nom, largeur_mm: st.fmt.largeur_mm, hauteur_mm: st.fmt.hauteur_mm,
    image_mm: st.image_mm, orientation: st.orientation, cx: st.cx, cy: st.cy, taille: st.taille, fond_perdu: st.fond_perdu, sortie: st.sortie });
  // déplacement du cadre à la souris (ou au doigt)
  cadreEl.addEventListener("pointerdown", (e) => {
    if (!dernier) return;
    e.preventDefault();
    cadreEl.setPointerCapture(e.pointerId);
    const R = scene.getBoundingClientRect(), x0 = e.clientX, y0 = e.clientY, cx0 = st.cx, cy0 = st.cy;
    const W = st.src.largeur, H = st.src.hauteur, [, , w, hh] = dernier.rect;
    const bouge = (ev) => {
      st.cx = Math.min(1 - w / W / 2, Math.max(w / W / 2, cx0 + (ev.clientX - x0) / R.width));
      st.cy = Math.min(1 - hh / H / 2, Math.max(hh / H / 2, cy0 + (ev.clientY - y0) / R.height));
      dessiner({ ...dernier, rect: [Math.round(st.cx * W - w / 2), Math.round(st.cy * H - hh / 2), w, hh] });
    };
    const fin = () => { cadreEl.removeEventListener("pointermove", bouge); cadreEl.removeEventListener("pointerup", fin); maj(); };
    cadreEl.addEventListener("pointermove", bouge);
    cadreEl.addEventListener("pointerup", fin);
  });
  scene.addEventListener("wheel", (e) => {
    e.preventDefault();
    taille.value = Math.min(100, Math.max(20, +taille.value + (e.deltaY < 0 ? -3 : 3)));
    st.taille = taille.value / 100; maj();
  }, { passive: false });
  const go = async () => {
    etat.textContent = "Découpe et écriture des fichiers…";
    try {
      const r = await api("POST", "/api/galerie/impression", { ...corps(), retenir: selFmt.value === "autre" && retenir.checked,
        retenir_taille: selTaille.value === "autre" && retenirTaille.checked });
      const j = await waitJob(r.job);
      if (j.status !== "terminé") { etat.textContent = "Échec : " + (j.error || "voir le journal"); return; }
      const x = j.result;
      etat.textContent = `Écrit dans ${x.dossier} :\n${x.fichiers.map(f => "  " + f.split("/").pop()).join("\n")}\n`
        + `Dans le logiciel de l'imprimante, règle la taille à ${cm(x.imprime_mm[0])} × ${cm(x.imprime_mm[1])} cm (le fichier l'indique déjà)`
        + (x.partiel ? `, centrée sur la plaque (marges ${fr(x.marges_mm[0])} mm et ${fr(x.marges_mm[1])} mm)` : "") + `. TIFF 16 bits si le logiciel l'accepte, sinon le JPEG.`;
    } catch (e) { etat.textContent = "Échec : " + e.message; }
  };
  openDlg(`Imprimer — ${c.cible}${t.lieu ? " · " + t.lieu : ""}`, h("div", { class: "impr" }, h("div", { class: "impr-gauche" },
    h("div", { class: "impr-reglages" },
      h("label", { class: "small" }, "Image"), selSrc,
      h("label", { class: "small" }, "Support"), h("div", {}, selFmt, autre),
      h("label", { class: "small" }, "Taille imprimée"), h("div", {}, selTaille, autreTaille),
      h("label", { class: "small" }, "Sens"), selOr,
      h("label", { class: "small" }, "Taille du cadre"), taille,
      h("label", { class: "small" }, "Fond perdu (mm par côté)"), h("div", {}, fp, h("span", { class: "small muted" }, " image en plus au-delà du bord de la plaque, si elle est posée un peu de travers")),
      h("label", { class: "small" }, "Fichier"), selSortie),
    info,
    h("div", { style: "display:flex;gap:8px;margin-top:10px" },
      h("button", { onclick: go }, "Créer le fichier d'impression"), h("div", { class: "spacer" }),
      h("button", { class: "ghost", onclick: closeDlg }, "Fermer")),
    etat), h("div", { class: "impr-droite" }, scene,
      h("div", { class: "small muted" }, "Glisse le cadre pour le placer ; molette (ou « Taille du cadre ») pour l'agrandir ou le réduire."))));
  maj();
}
