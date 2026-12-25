"""Phase 3 (1/3) : toutes les couleurs en une étape, réglée en direct (P8).

Remplace les anciennes étapes P7BIS (couleur des étoiles), P8B (couleurs par gaz), P8 (compléments et fantaisies) et
P8F (réglage fin) : une base (naturel, couleurs par gaz Hα / OIII, dégradé de deux couleurs, ou une base calculée :
galaxie « objet entier », doré / lave, bleu froid, régions HII du LP), le réglage fin et la couleur des étoiles, dans un
seul panneau de curseurs. L'aperçu se calcule dans le navigateur (web/js/etapes/couleurs.js avec les formules de
web/js/etapes/tune.js, copies de app/color_ops.py:compose et star_colors) ; « Appliquer en pleine résolution » refait
le même calcul ici, sur les images entières.

Ce qui est lent n'est calculé qu'une fois et gardé en cache dans essais/ : la séparation Hα / OIII avec son débruitage
(recalculée si l'on change un débruitage) et les bases calculées par script (recalculées si l'on change leur force).
La fusion (P9), le débruitage final (P10) et les retouches (P11) sont dans leurs modules.
"""
import hashlib
import json

import numpy as np

from .. import checks, color_ops, fitsio, outils
from .base import P, Step
from .etoiles import layers
from .lineaire import tool

BASES_CALCULEES = ("objet", "dore", "froid", "hii")
GAZ_LENTS = ("ha_debruit", "oiii_debruit")                   # changer ces réglages refait la séparation des gaz
BASE_LENTS = ("base", "force_base", "lissage", "seuil")      # ... et ceux-ci la base calculée
TEINTES = {"rose": ("#b0306e", "#ffc4e4"), "rouge": ("#a01c1c", "#ff9a78"), "emeraude": ("#0f7a6a", "#a8f5e2")}


# ------------------------------------------------------------------ calques en cours
def galaxy_layer(p):
    """Calque sans étoiles en cours (ou image entière si les étoiles n'ont pas été séparées)."""
    return layers(p)[0]


def couleurs_valides(p):
    return p.state["steps"].get("P8", {}).get("status") in ("done", "stale")


def stars_final(p):
    """Calque d'étoiles à fusionner : celui de l'étape Couleurs (couleur réglée) s'il existe, sinon celui de P7."""
    st = layers(p)[1]
    if st is None:
        return None
    return (p.file("stars_couleur") if couleurs_valides(p) else None) or st


def calque_couleur(p):
    """Calque couleur à fusionner : celui de l'étape Couleurs si elle est validée, le calque sans étoiles si elle a été
    passée, None si elle reste à faire."""
    st = p.state["steps"].get("P8", {}).get("status")
    if st in ("done", "stale") and p.file("G_final"):
        return p.file("G_final")
    if st == "skipped":
        return galaxy_layer(p)
    return None


def fused_preview(ctx, g_path, tag, name="apercu", stars=None):
    g, h = fitsio.read(g_path)
    s = stars if stars is not None else stars_final(ctx.p)
    if s:
        st, _ = fitsio.read(s)
        g = fitsio.screen(g, st)
    out = ctx.out(tag, name)
    fitsio.write(out, g, h)
    return out


def sky_of(d):
    """Niveau du ciel (luminance) : médiane de la moitié la plus sombre ; sert à protéger le fond au réglage fin."""
    L = d[:3].mean(0)
    return float(np.median(L[fitsio.sky_mask(d)]))


def clipped_pct(d):
    return float((d[:3].max(0) >= 0.995).mean() * 100)


def a_du_lp(p):
    """(utilisable, avertissement) : il faut des poses au filtre bi-bande dans le stack utilisé."""
    filtres = {str(s.get("filter", "")).upper() for s in p.state.get("sessions", [])}
    if "LP" not in filtres:
        return False, "pas de poses au filtre bi-bande (LP) : l'Hα et l'OIII ne sont pas séparables"
    if p.mode == "C" and p.state.get("filtre_c") != "LP":
        return False, "mode C avec le filtre large bande : l'Hα et l'OIII ne sont pas séparables"
    if p.mode == "A" and "IRCUT" in filtres:
        return True, ("INFO : poses LP et large bande empilées ensemble (mode A) : la séparation Hα / OIII est moins "
                      "nette (le large bande mêle toutes les couleurs) ; le mode B, ou C avec le LP, donne des calques plus purs.")
    return True, ""


# ------------------------------------------------------------------ séparation des gaz (lente, en cache)
def _fond(x, mask):
    return float(np.median(x[mask])) if mask.any() else float(np.percentile(x, 20))


def part_ha(Ha, O, fh, fo):
    """Part d'Hα mêlée au calque OIII : rapport OIII / Hα (lissés) le plus bas observé là où l'Hα est fort (5e centile
    sur les 10 % de pixels à l'Hα le plus fort) : on suppose qu'une partie de ces zones n'a presque pas d'OIII."""
    import cv2
    hs = cv2.GaussianBlur(Ha - fh, (0, 0), 3)
    os_ = cv2.GaussianBlur(O - fo, (0, 0), 3)
    fort = hs > np.percentile(hs, 90)
    if fort.sum() < 100 or float(np.median(hs[fort])) <= 1e-4:
        return 0.0
    return float(np.clip(np.percentile(os_[fort] / np.maximum(hs[fort], 1e-6), 5), 0, 0.9))


def _debruite(ctx, x, h, force, nom, info):
    """Débruitage d'un calque mono : outil de Réglages > Outils, sinon lissage interne des zones faibles."""
    if force <= 0:
        return x
    if outils.actif(ctx.cfg, "debruitage"):
        src, dst = ctx.out("", f"{nom}_avant_debruitage"), ctx.out("", f"{nom}_debruite")
        fitsio.write(src, x[None], h)
        try:
            tool(ctx, src, dst, outils.commandes(ctx.cfg, "debruitage", round(float(force), 2)), f"couleurs_debruitage_{nom}")
            y, _ = fitsio.read(dst)
            y = y[0] if y.ndim == 3 else y
            if y.shape == x.shape and np.isfinite(y).all():
                return y.astype(np.float32)
            info.append(f"ATTENTION : débruitage {nom} : sortie inattendue de l'outil, lissage interne utilisé")
        except Exception as e:                           # outil absent ou en échec : on continue, et on le dit
            from ..jobs import Cancelled
            if isinstance(e, Cancelled):
                raise
            info.append(f"ATTENTION : débruitage {nom} par {outils.nom(ctx.cfg, 'debruitage')} impossible ({str(e)[:80]}) : "
                        "lissage interne utilisé")
    import cv2
    fl = cv2.GaussianBlur(x, (0, 0), 1.2 + 1.8 * force)
    sig = cv2.GaussianBlur(x, (0, 0), 6)
    lo, hi = np.percentile(sig, 50), np.percentile(sig, 99)
    faible = 1 - np.clip((sig - lo) / max(hi - lo, 1e-6), 0, 1)      # les zones faibles sont lissées davantage
    k = float(np.clip(force, 0, 1)) * (0.4 + 0.6 * faible)
    return (x * (1 - k) + fl * k).astype(np.float32)


def _cle(*parts):
    return hashlib.md5("|".join(str(x) for x in parts).encode()).hexdigest()[:10]


def _stamp(f):
    return f"{f.name}:{int(f.stat().st_mtime)}" if f else "-"


def gaz_cache(p, cfg, prm):
    """Fichiers de la séparation des gaz pour ces débruitages : (FITS Hα + OIII, JSON des mesures)."""
    src = galaxy_layer(p)
    k = _cle(_stamp(src), round(float(prm.get("ha_debruit", 0)), 2), round(float(prm.get("oiii_debruit", 0)), 2),
             outils.nom(cfg, "debruitage") if outils.actif(cfg, "debruitage") else "interne")
    d = p.root / "essais"
    return d / f"{p.T}_P8_gaz_{k}.fit", d / f"{p.T}_P8_gaz_{k}.json"


def base_cache(p, prm):
    src, lp = galaxy_layer(p), p.file("lp_starless")
    b = prm.get("base")
    k = _cle(_stamp(src), b, round(float(prm.get("force_base", 0.5)), 2), round(float(prm.get("lissage", 6)), 1),
             round(float(prm.get("seuil", 2.5)), 1) if b == "hii" else "", _stamp(lp) if b == "hii" else "")
    return p.root / "essais" / f"{p.T}_P8_base_{b}_{k}.fit"


def manque(p, cfg, prm):
    """Calculs lents à faire avant l'aperçu en direct ou l'application, pour ces réglages."""
    out = []
    if prm.get("base") == "gaz" and not all(f.exists() for f in gaz_cache(p, cfg, prm)):
        out.append("gaz")
    if prm.get("base") in BASES_CALCULEES and not base_cache(p, prm).exists():
        out.append("base")
    return out


def prepare_gaz(ctx, prm, info=None):
    """Sépare Hα (canal rouge) et OIII (moyenne vert + bleu), mesure fonds et part d'Hα mêlée à l'OIII, débruite chaque
    gaz (avant tout gain : on ne grossit pas le bruit). Résultat en cache ; renvoie (Hd, Od, mesures, en-tête)."""
    p = ctx.p
    fit, js = gaz_cache(p, ctx.cfg, prm)
    if fit.exists() and js.exists():
        d, h = fitsio.read(fit)
        return d[0], d[1], json.loads(js.read_text(encoding="utf-8")), h
    info = [] if info is None else info
    src = galaxy_layer(p)
    d, h = fitsio.read(src)
    if d.shape[0] < 3:
        raise ValueError("le calque sans étoiles n'est pas en couleur : pas d'Hα / OIII à séparer")
    mask = fitsio.sky_mask(d)
    Ha, O = d[0].astype(np.float32), ((d[1] + d[2]) / 2).astype(np.float32)
    fh, fo = _fond(Ha, mask), _fond(O, mask)
    alpha = part_ha(Ha, O, fh, fo)
    ctx.log(f"Séparation des gaz : part d'Hα mêlée à l'OIII mesurée {alpha:.2f}")
    Hd = _debruite(ctx, Ha, h, float(prm.get("ha_debruit", 0)), "Ha", info)
    Od = _debruite(ctx, O, h, float(prm.get("oiii_debruit", 0)), "OIII", info)
    g = {"fh": fh, "fo": fo, "alpha": alpha, "sh": float(np.percentile(Ha, 99) - fh),
         "so": float(np.percentile(Od - alpha * (Hd - fh), 99) - fo),
         "bruit_oiii_avant": float(1.4826 * np.median(np.abs(O[mask] - fo))),
         "bruit_oiii_apres": float(1.4826 * np.median(np.abs(Od[mask] - np.median(Od[mask])))),
         "info": [l for l in info if l.startswith("ATTENTION")]}
    fitsio.write(fit, np.stack([np.clip(Hd, 0, 1), np.clip(Od, 0, 1)]), h)
    js.write_text(json.dumps(g), encoding="utf-8")
    return Hd, Od, g, h


def prepare_base(ctx, prm):
    """Base calculée par script sur le calque sans étoiles (objet entier, doré / lave, bleu froid, régions HII)."""
    p = ctx.p
    out = base_cache(p, prm)
    if out.exists():
        return out, []
    src, b = galaxy_layer(p), prm["base"]
    f, lis = float(prm.get("force_base", 0.5)), float(prm.get("lissage", 6))
    if b == "objet":
        txt = ctx.py("coloration_galaxie.py", [src, out, f, lis])
    elif b in ("dore", "froid"):
        txt = ctx.py("palette_doree_froide.py", [src, out, b, f, lis])
    else:
        lp = p.file("lp_starless")
        if not lp:
            raise ValueError("pas de calque LP (piste secondaire du mode B galaxie) : base « régions HII » impossible")
        txt = ctx.py("combiner_filtres.py", [src, lp, out, f, float(prm.get("seuil", 2.5))])
    return out, [l for l in txt.strip().splitlines() if l.strip() and not l.startswith("OK")][-3:]


def prepare(ctx, prm):
    """Fait les calculs lents qui manquent (travail lancé depuis l'aperçu en direct)."""
    info = []
    todo = manque(ctx.p, ctx.cfg, prm)
    if "gaz" in todo:
        prepare_gaz(ctx, prm, info)
    if "base" in todo:
        info += prepare_base(ctx, prm)[1]
    return {"faits": todo, "info": info}


def base_layer(ctx_or_p, prm, cfg=None):
    """Fichier d'entrée de la composition : base calculée si choisie (et prête), sinon le calque sans étoiles."""
    p = getattr(ctx_or_p, "p", ctx_or_p)
    if prm.get("base") in BASES_CALCULEES:
        f = base_cache(p, prm)
        if f.exists():
            return f
    return galaxy_layer(p)


# ------------------------------------------------------------------ aperçu en direct
def _reduit(img2d_or_rgb, w, h):
    import cv2
    return cv2.resize(img2d_or_rgb, (w, h), interpolation=cv2.INTER_AREA)


def _u16(path, a):
    np.ascontiguousarray(np.clip(a, 0, 1) * 65535 + 0.5, dtype=np.float32).astype("<u2").tofile(str(path))


def live_sources(p, cfg, prm, width=1400):
    """Calques réduits (sens affiché) pour l'aperçu en direct, et les mesures dont les formules ont besoin.
    Base et étoiles en JPEG ; gaz et luminance lissée du dégradé en entiers 16 bits bruts (le gain de l'OIII ferait
    apparaître des paliers en 8 bits)."""
    if calque_couleur_source(p) is None:
        raise ValueError("valider d'abord l'image naturelle (P7T)")
    todo = manque(p, cfg, prm)
    if todo:
        return {"manque": todo}
    src = base_layer(p, prm)
    d, hdr = fitsio.read(src)
    H, W = d.shape[1:]
    w = min(int(width), W)
    hh = max(1, round(H * w / W))
    folder = p.root / "apercus" / "couleurs"
    folder.mkdir(parents=True, exist_ok=True)
    out = {"w": int(W), "h": int(H), "lw": w, "lh": hh, "sky": sky_of(d)}

    def rgb(path_fit, key):
        f = folder / f"{p.T}_{key}_{_cle(_stamp(path_fit), w)}.jpg"
        if not f.exists():
            for old in folder.glob(f"{p.T}_{key}_*.jpg"):
                old.unlink(missing_ok=True)
            x, hx = fitsio.read(path_fit)
            fitsio.save_jpeg(_reduit(fitsio.display(x, hx)[..., :3], w, hh), f, quality=95)
        return p.rel(f)

    out["base"] = rgb(src, "base")
    s = layers(p)[1]
    if s:
        out["stars"] = rgb(s, "etoiles")
        sd, _ = fitsio.read(s)
        out["vert"] = color_ops.green_factor(sd)
    if prm.get("base") == "gaz":
        fit, js = gaz_cache(p, cfg, prm)
        g = json.loads(js.read_text(encoding="utf-8"))
        f = folder / f"{p.T}_gaz_{fit.stem.rsplit('_', 1)[-1]}_{w}"
        if not f.with_suffix(".ha").exists():
            x, hx = fitsio.read(fit)
            for i, ext in ((0, ".ha"), (1, ".oiii")):
                _u16(f.with_suffix(ext), _reduit(fitsio.display(x[i:i + 1], hx)[..., 0], w, hh))
        out["gaz"] = {"ha": p.rel(f.with_suffix(".ha")), "oiii": p.rel(f.with_suffix(".oiii")),
                      **{k: g[k] for k in ("fh", "fo", "alpha", "sh")}}
    ls, gs = color_ops.gradient_stats(d)
    f = folder / f"{p.T}_degrade_{_cle(_stamp(src), w)}.ls"
    if not f.exists():
        for old in folder.glob(f"{p.T}_degrade_*.ls"):
            old.unlink(missing_ok=True)
        _u16(f, _reduit(fitsio.display(ls[None], hdr)[..., 0], w, hh))
    out["degrade"] = {"ls": p.rel(f), **gs}
    return out


def calque_couleur_source(p):
    return galaxy_layer(p) if p.file("naturel") is not None else None


def suggest(p, cfg, prm):
    """Réglages fins proposés d'après des mesures de la base composée (avant réglage fin), en réduit."""
    x, g, gr = _composants(p, cfg, prm, reduit=4)
    y = color_ops.compose(x, {**prm, **{k: v for k, v in NEUTRE.items()}}, sky_of(x), g, gr)
    return color_ops.suggest(y, p.type)


NEUTRE = {"temperature": 0.0, "teinte": 0.0, "rotation": 0.0, "saturation": 0.0, "sat_rouge": 0.0, "sat_bleu": 0.0,
          "vibrance": 0.0, "luminosite": 1.0, "ombres": 0.0, "hautes_lumieres": 0.0, "clarte": 0.0, "noirs": 0.0}


def _composants(p, cfg, prm, reduit=1):
    """(calque d'entrée, gaz ou None, dégradé ou None), en pleine résolution ou réduits d'un facteur entier."""
    d, _ = fitsio.read(base_layer(p, prm))
    d = d[:3, ::reduit, ::reduit]
    g = gr = None
    if prm.get("base") == "gaz":
        fit, js = gaz_cache(p, cfg, prm)
        x, _ = fitsio.read(fit)
        g = (x[0, ::reduit, ::reduit], x[1, ::reduit, ::reduit], json.loads(js.read_text(encoding="utf-8")))
    elif prm.get("base") == "degrade":
        gr = color_ops.gradient_stats(d)
    return d, g, gr


# ------------------------------------------------------------------ l'étape
def _choix_teintes():
    return [["perso", "Deux couleurs au choix"], ["rose", "Rose / magenta"], ["rouge", "Rouge Hα"],
            ["emeraude", "Émeraude / turquoise"]]


class Couleurs(Step):
    id, phase, kind, optional, single = "P8", "3 · Couleurs et export", "creatif", True, True
    title = "Couleurs (en direct)"
    help = ("Toutes les couleurs en un seul endroit, réglées en direct : chaque curseur change l'aperçu tout de suite "
            "(aperçu réduit, étoiles comprises). Choisis d'abord la BASE : naturelle (les couleurs mesurées), par gaz "
            "(filtre LP : la couleur suit l'hydrogène et l'oxygène), dégradé de deux couleurs (fantaisie qui suit la "
            "luminosité), ou une base calculée (galaxie « objet entier », doré / lave, bleu froid, régions HII du LP) "
            "qui prend quelques secondes à préparer. Puis ajuste : réglage fin (température, saturation, tons…) et "
            "couleur des étoiles. « Mémoriser » garde l'état des curseurs dans les cases A, B, C pour comparer. Seuls "
            "les débruitages des gaz et la force d'une base calculée ne sont pas instantanés : l'aperçu se recalcule "
            "en quelques secondes. Quand ça te plaît : « Appliquer en pleine résolution », puis valide.")
    params = [
        # --- base
        P("base", "Base", "choice", "naturel",
          choices=[["naturel", "Naturelle (couleurs mesurées)"], ["gaz", "Par gaz Hα / OIII (filtre LP)"],
                   ["degrade", "Dégradé de deux couleurs (fantaisie)"], ["objet", "Galaxie « objet entier » (calculée)"],
                   ["dore", "Doré / lave (calculée)"], ["froid", "Bleu froid (calculée)"],
                   ["hii", "Régions HII du LP, mode B galaxie (calculée)"]]),
        P("force_base", "Force de la base calculée", "float", 0.5, 0.1, 1.5, 0.05,
          show_if={"base": list(BASES_CALCULEES)}, help="objet 0.5/0.8/1.2 · doré 0.25–0.5 · froid 0.35–0.6 · HII 0.5/1.0/1.5"),
        P("lissage", "Lissage couleur (px)", "float", 6, 1, 15, 1, show_if={"base": ["objet", "dore", "froid"]}),
        P("seuil", "Seuil HII (sigma)", "float", 2.5, 1, 6, 0.5, show_if={"base": ["hii"]}),
        # --- gaz
        P("registre", "Rendu des gaz", "choice", "fidele", show_if={"base": ["gaz"]},
          choices=[["fidele", "Fidèle : hydrogène rouge, oxygène bleu-vert"], ["fantaisie", "Fantaisie : couleurs au choix ou palettes"]]),
        P("palette", "Couleurs des gaz", "choice", "perso", show_if={"base": ["gaz"], "registre": ["fantaisie"]},
          choices=[["perso", "Deux couleurs au choix"], ["hoo", "Palette HOO (rouge / turquoise)"], ["cuivre_bleu", "Palette cuivre-bleu"]]),
        P("c_ha", "Couleur de l'Hα", "color", "#ff5a2a", show_if={"base": ["gaz"], "registre": ["fantaisie"], "palette": ["perso"]}),
        P("c_oiii", "Couleur de l'OIII", "color", "#26c4e8", show_if={"base": ["gaz"], "registre": ["fantaisie"], "palette": ["perso"]}),
        P("oiii_gain", "OIII : gain (à quel point l'oxygène ressort)", "float", 1.8, 0.5, 4.0, 0.1, show_if={"base": ["gaz"]},
          help="1,2 = à peine révélé · 1,8 = visible · 2,6 = bien visible ; le bruit de l'OIII monte avec le gain"),
        P("oiii_lum", "OIII : luminosité", "float", 1.0, 0.6, 1.8, 0.05, show_if={"base": ["gaz"]}),
        P("oiii_pur", "OIII : retirer l'Hα qui s'y mêle", "float", 1.0, 0, 1, 0.05, show_if={"base": ["gaz"]},
          help="sans ce retrait, l'OIII se superpose partout à l'Hα et les deux couleurs tirent vers le gris ; 1 = retirée"),
        P("ha_lum", "Hα : luminosité", "float", 1.0, 0.6, 1.8, 0.05, show_if={"base": ["gaz"]}),
        P("ha_contraste", "Hα : contraste local (relief)", "float", 0.0, 0, 1, 0.05, show_if={"base": ["gaz"]}),
        P("force_gaz", "Force des couleurs par gaz", "float", 1.0, 0.1, 1.0, 0.05, show_if={"base": ["gaz"]},
          help="1 = couleurs par gaz pures ; plus bas, mélange avec les couleurs d'origine"),
        P("oiii_debruit", "OIII : débruitage (recalcul de quelques secondes)", "float", 0.4, 0, 1, 0.05, show_if={"base": ["gaz"]},
          help="avant le gain ; proposé d'après la force retenue en P4 : plus P4 était fort, plus celui-ci est léger"),
        P("ha_debruit", "Hα : débruitage (recalcul)", "float", 0.0, 0, 1, 0.05, show_if={"base": ["gaz"]},
          help="en général inutile : le débruitage de P4 suffit pour l'Hα"),
        # --- dégradé
        P("teinte_pretes", "Teinte", "choice", "perso", show_if={"base": ["degrade"]}, choices=_choix_teintes()),
        P("c1", "Couleur des zones faibles", "color", "#3a5fd0", show_if={"base": ["degrade"]}),
        P("c2", "Couleur des zones lumineuses", "color", "#ffb070", show_if={"base": ["degrade"]}),
        P("etendue", "Jusqu'aux franges faibles", "float", 1.0, 0, 1, 0.05, show_if={"base": ["degrade"]},
          help="1 = toute la nébuleuse, franges faibles comprises (seul le ciel garde sa couleur) ; 0 = zones lumineuses seules"),
        P("force_degrade", "Force du dégradé", "float", 0.5, 0.1, 1.5, 0.05, show_if={"base": ["degrade"]}),
        # --- réglage fin (formule color_ops.tune)
        P("temperature", "Température (froid <-> chaud)", "float", 0.0, -1, 1, 0.02),
        P("teinte", "Teinte (vert <-> magenta)", "float", 0.0, -1, 1, 0.02),
        P("rotation", "Rotation des couleurs (°)", "float", 0.0, -40, 40, 1),
        P("saturation", "Saturation", "float", 0.0, -0.6, 1.0, 0.02),
        P("sat_rouge", "Saturation des rouges (Hα)", "float", 0.0, -0.6, 1.0, 0.02),
        P("sat_bleu", "Saturation des bleus-turquoise (OIII)", "float", 0.0, -0.6, 1.0, 0.02),
        P("vibrance", "Vibrance (couleurs ternes)", "float", 0.0, 0, 1.0, 0.02),
        P("luminosite", "Luminosité des tons moyens", "float", 1.0, 0.6, 1.6, 0.01),
        P("ombres", "Ombres de la nébuleuse (éclaircir)", "float", 0.0, 0, 1.0, 0.02),
        P("hautes_lumieres", "Hautes lumières (retenir le cœur)", "float", 0.0, 0, 1.0, 0.02),
        P("clarte", "Contraste local (relief)", "float", 0.0, 0, 1.0, 0.02),
        P("noirs", "Noirs (assombrir le fond)", "float", 0.0, 0, 0.15, 0.005),
        P("proteger_fond", "Protéger le fond du ciel", "bool", True),
        # --- étoiles
        P("K", "Étoiles : renfort de couleur", "float", 1.0, 1.0, 3.0, 0.1,
          help="1 = couleur d'origine · 1,8 = le réglage que tu retenais · vers 3, rouge vif et bruité ; les plus brillantes sont ménagées"),
        P("vert", "Étoiles : retirer l'excès de vert", "bool", True),
    ]
    SECTIONS = [("Base", ["base", "force_base", "lissage", "seuil"]),
                ("Couleurs par gaz", ["registre", "palette", "c_ha", "c_oiii", "oiii_gain", "oiii_lum", "oiii_pur",
                                      "ha_lum", "ha_contraste", "force_gaz", "oiii_debruit", "ha_debruit"]),
                ("Dégradé", ["teinte_pretes", "c1", "c2", "etendue", "force_degrade"]),
                ("Réglage fin", list(NEUTRE) + ["proteger_fond"]),
                ("Étoiles", ["K", "vert"])]
    default_variants = [{}]
    preview_key = "G_final"
    linear = False
    interaction = "live"
    reference_step = "P7T"
    canonical = {"G_final": "{T}_G_final.fit", "stars_couleur": "{T}_stars_couleur.fit"}
    produces = ("G_final", "stars_couleur")

    def ready(self, p):
        return (p.file("naturel") is not None, "valider d'abord l'image naturelle (P7T)")

    def meta(self, p):
        m = super().meta(p)
        m["sections"] = self.SECTIONS
        m["lents"] = {"gaz": list(GAZ_LENTS), "base": list(BASE_LENTS)}
        m["teintes"] = TEINTES
        lp, why = a_du_lp(p)
        m["gaz_possible"], m["gaz_why"] = lp, why
        return m

    def dyn_defaults(self, p):
        out = {}
        st = p.state["steps"].get("P4", {})
        dn = (st.get("params") or {}).get("dn") if st.get("status") in ("done", "stale") else None
        out["oiii_debruit"] = 0.5 if dn is None else (0.2 if float(dn) >= 0.8 else (0.35 if float(dn) >= 0.6 else 0.5))
        if a_du_lp(p)[0]:
            out["base"] = "gaz"                     # filtre LP : couleurs fidèles au gaz proposées d'office
        return out

    def summary(self, p):
        m = p.state["steps"].get("P8", {}).get("migration")
        return [m] if m else None

    def compose_preview(self, ctx, outputs, tag=""):
        return fused_preview(ctx, ctx.p.abs(outputs["G_final"]), tag,
                             stars=ctx.p.abs(outputs["stars_couleur"]) if outputs.get("stars_couleur") else None)

    def run(self, ctx, prm, tag):
        p = ctx.p
        info = []
        b = prm["base"]
        if b == "gaz":
            ok, avert = a_du_lp(p)
            if not ok:
                raise ValueError(avert)
            if avert:
                info.append(avert)
        g_info = []
        if b == "gaz":
            Hd, Od, g, _ = prepare_gaz(ctx, prm, g_info)
            info += g.get("info", [])
        elif b in BASES_CALCULEES:
            _, lignes = prepare_base(ctx, prm)
            info += lignes
        d, h = fitsio.read(base_layer(ctx, prm))
        src0 = galaxy_layer(p)
        sky = sky_of(d)
        gas = (Hd, Od, g) if b == "gaz" else None
        grad = color_ops.gradient_stats(d) if b == "degrade" else None
        y = color_ops.compose(d, prm, sky, gas, grad)
        o = ctx.out(tag, "G_final")
        fitsio.write(o, y, h)
        outputs = {"G_final": ctx.rel(o)}
        # --- lignes d'information et contrôles
        noms = {"naturel": "naturelle", "gaz": "par gaz Hα / OIII", "degrade": "dégradé de deux couleurs",
                "objet": "galaxie « objet entier »", "dore": "doré / lave", "froid": "bleu froid", "hii": "régions HII du LP"}
        info.insert(0, f"Base : {noms.get(b, b)}" + (f" (force {prm['force_base']:g})" if b in BASES_CALCULEES else ""))
        if b == "gaz":
            info.append(f"Gaz : part d'Hα mêlée à l'OIII {g['alpha']:.2f}, retirée à {100 * prm['oiii_pur']:.0f} % ; OIII "
                        f"{100 * g['so'] / max(g['sh'], 1e-6):.0f} % de l'Hα (signal fort) ; gain OIII x{prm['oiii_gain']:g}")
            if prm["oiii_debruit"] > 0 and g["bruit_oiii_avant"] > 0:
                baisse = 100 * (1 - g["bruit_oiii_apres"] / g["bruit_oiii_avant"])
                info.append(f"Débruitage de l'OIII ({prm['oiii_debruit']:g}) : grain de l'OIII {-baisse:+.0f} %")
            st4 = p.state["steps"].get("P4", {})
            dn4 = float((st4.get("params") or {}).get("dn") or 0) if st4.get("status") in ("done", "stale") else 0.0
            if dn4 + prm["oiii_debruit"] > 1.3:
                info.append(f"ATTENTION : débruitage cumulé fort sur l'OIII (P4 {dn4:g} + ici {prm['oiii_debruit']:g}) : "
                            "risque d'aspect lissé « plastique » ; regarde la bulle OIII au zoom, ou baisse l'un des deux.")
            # aperçus noir et blanc des deux gaz traités
            _, hs, os_ = color_ops.gas_compose(d, Hd, Od, g, prm)
            imgs = []
            for nom, sig, f0 in (("Ha", hs, g["fh"]), ("OIII", os_, g["fo"])):
                j = ctx.out(tag, f"gaz_{nom}", ".jpg", folder="apercus")
                mono = np.clip(f0 + sig, 0, 1)
                fitsio.save_jpeg(fitsio.display(np.stack([mono] * 3), h), j, quality=90, width=900)
                imgs.append(ctx.rel(j))
        s = layers(p)[1]
        if s:
            sd, sh = fitsio.read(s)
            vf = color_ops.green_factor(sd) if prm["vert"] else 1.0
            if prm["K"] != 1.0 or vf != 1.0:
                so_ = ctx.out(tag, "stars_couleur")
                fitsio.write(so_, color_ops.star_colors(sd, prm["K"], vf), sh)
                outputs["stars_couleur"] = ctx.rel(so_)
                info.append(f"Étoiles : renfort de couleur K {prm['K']:g}" + (f", vert x{vf:.3f}" if vf != 1.0 else ""))
        fs = fitsio.stats(y)
        info.append(f"Médianes R/V/B : {fs['medianes']} · niveau du ciel mesuré {sky:.3f}")
        c0, c1 = clipped_pct(d), clipped_pct(y)
        if c1 > c0 + 0.3:
            info.append(f"ATTENTION : zones saturées après les couleurs : {c1:.1f} % des pixels au maximum (avant : {c0:.1f} %)")
        if prm.get("noirs", 0) > 0 and not prm.get("proteger_fond", True):
            z = float((y.mean(0) <= 0.002).mean() * 100)
            if z > 2:
                info.append(f"ATTENTION : noir écrasé après les couleurs : {z:.1f} % des pixels à zéro")
        info += checks.noise_change(src0, o, "après couleurs")
        res = {"outputs": outputs, "info": info}
        if b == "gaz":
            res["images"] = imgs
        return res

    def notes(self, p, st):
        x = st.get("params", {})
        b = x.get("base", "naturel")
        if b == "gaz":
            pal = ("fidèle (Hα rouge, OIII bleu-vert)" if x.get("registre") == "fidele" else
                   f"Hα {x.get('c_ha')} / OIII {x.get('c_oiii')}" if x.get("palette") == "perso" else
                   {"hoo": "palette HOO", "cuivre_bleu": "palette cuivre-bleu"}.get(x.get("palette"), x.get("palette")))
            base = (f"couleurs par gaz {pal}, force {x.get('force_gaz')} ; OIII gain {x.get('oiii_gain')}, luminosité "
                    f"{x.get('oiii_lum')}, débruitage {x.get('oiii_debruit')}, Hα retiré {x.get('oiii_pur')} ; Hα luminosité "
                    f"{x.get('ha_lum')}, contraste {x.get('ha_contraste')}, débruitage {x.get('ha_debruit')}")
        elif b == "degrade":
            base = f"dégradé {x.get('c1')} -> {x.get('c2')}, force {x.get('force_degrade')}, étendue {x.get('etendue')}"
        elif b in BASES_CALCULEES:
            base = ({"objet": "galaxie objet entier", "dore": "doré/lave", "froid": "bleu froid", "hii": "régions HII du LP"}[b]
                    + f" {x.get('force_base')}")
        else:
            base = "base naturelle"
        fin = [f"{k} {x[k]}" for k, v in NEUTRE.items() if k in x and float(x[k]) != v]
        s = f"Couleurs : {base} ; réglage fin : " + (", ".join(fin) if fin else "aucun")
        s += " (fond protégé)" if x.get("proteger_fond", True) else ""
        k = float(x.get("K", 1.0) or 1.0)
        if k != 1.0 or x.get("vert"):
            s += f" ; étoiles : " + (f"renfort K {k:g}" if k != 1.0 else "couleur d'origine") + (", vert retiré" if x.get("vert") else "")
        return s


STEPS = [Couleurs()]
