"""Impression d'un travail terminé sur un support de taille fixe (ex. plaque pour impression UV de 35,5 × 28 cm).

Le cadre a exactement les proportions du support ; on choisit sa place et sa taille sur l'image, et l'appli découpe
l'image d'origine pixel pour pixel (TIFF 16 bits de préférence) :
- « pleine résolution » : aucun rééchantillonnage ; la résolution d'impression (ppp) inscrite dans le fichier est
  calculée pour que l'image fasse exactement la taille du support ;
- « agrandi à N ppp » : agrandissement Lanczos à la résolution demandée par le logiciel de l'imprimante ; il n'ajoute
  aucun détail mais évite les pixels en escalier si le logiciel agrandit lui-même au plus proche voisin.
Fond perdu : quelques millimètres d'image en plus de chaque côté, pour ne pas laisser de liseré blanc si la plaque
est posée un peu de travers. Les fichiers vont dans le sous-dossier « impression » du travail ; rien d'autre n'est
modifié."""
import re
from pathlib import Path

import numpy as np

from . import config, fitsio, galerie

FORMAT_DEFAUT = {"nom": "Plaque UV 35,5 × 28 cm", "largeur_mm": 355.0, "hauteur_mm": 280.0}
EXT = {".tif", ".tiff", ".jpg", ".jpeg", ".png"}


def formats():
    lst = config.load().get("formats_impression") or []
    ok = []
    for f in lst:
        try:
            ok.append({"nom": str(f.get("nom") or "")[:60], "largeur_mm": float(f["largeur_mm"]),
                       "hauteur_mm": float(f["hauteur_mm"])})
        except (KeyError, TypeError, ValueError):
            continue
    return ok or [dict(FORMAT_DEFAUT)]


TAILLES_DEFAUT = [{"nom": "30 × 20 cm", "largeur_mm": 300.0, "hauteur_mm": 200.0},
                  {"nom": "28 × 28 cm (carré)", "largeur_mm": 280.0, "hauteur_mm": 280.0},
                  {"nom": "20 × 20 cm (carré)", "largeur_mm": 200.0, "hauteur_mm": 200.0}]


def tailles():
    """Tailles d'image enregistrées (plus petites que le support : l'image n'occupe qu'une partie de la plaque)."""
    lst = config.load().get("tailles_impression")
    if lst is None:
        return [dict(t) for t in TAILLES_DEFAUT]
    ok = []
    for f in lst:
        try:
            ok.append({"nom": str(f.get("nom") or "")[:60], "largeur_mm": float(f["largeur_mm"]),
                       "hauteur_mm": float(f["hauteur_mm"])})
        except (KeyError, TypeError, ValueError):
            continue
    return ok


def retenir_taille(l, h):
    ts = tailles()
    if not any(abs(t["largeur_mm"] - l) < 0.05 and abs(t["hauteur_mm"] - h) < 0.05 for t in ts):
        ts.append({"nom": f"{l / 10:g} × {h / 10:g} cm", "largeur_mm": l, "hauteur_mm": h})
        config.set_value("tailles_impression", ts)
    return ts


def retenir_format(nom, l, h):
    """Ajoute un format aux Réglages s'il n'y est pas déjà (même dimensions)."""
    fs = formats()
    if not any(abs(f["largeur_mm"] - l) < 0.05 and abs(f["hauteur_mm"] - h) < 0.05 for f in fs):
        fs.append({"nom": (nom or f"{l:g} × {h:g} mm")[:60], "largeur_mm": l, "hauteur_mm": h})
        config.set_value("formats_impression", fs)
    return fs


def _taille(f):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    if f.suffix.lower() in (".tif", ".tiff"):
        import tifffile
        with tifffile.TiffFile(str(f)) as t:
            s = t.pages[0].shape
            bits = t.pages[0].bitspersample
        return int(s[1]), int(s[0]), int(bits)
    with Image.open(f) as im:
        return im.size[0], im.size[1], 8


def _libelle(nom):
    n = nom.lower()
    g = "naturelle" if "naturel" in n else "stack brut" if "brut" in n else "partage" if "partage" in n else "colorisée"
    return g


def sources(travail):
    """Images d'un travail utilisables pour l'impression, la meilleure d'abord (TIFF 16 bits, puis JPEG HD)."""
    d = (galerie.racine() / str(travail or "")).resolve()
    base = galerie.racine().resolve()
    if base not in d.parents or not d.is_dir():
        raise FileNotFoundError(travail)
    out = []
    for f in sorted(d.iterdir()):
        if not f.is_file() or f.suffix.lower() not in EXT or "partage" in f.name.lower():
            continue                               # le JPEG de partage est réduit : jamais pour imprimer
        try:
            w, h, bits = _taille(f)
        except Exception:
            continue
        tif = f.suffix.lower() in (".tif", ".tiff")
        out.append({"chemin": f.relative_to(base).as_posix(), "nom": f.name, "largeur": w, "hauteur": h, "bits": bits,
                    "libelle": f"{_libelle(f.name)} — {'TIFF ' + str(bits) + ' bits' if tif else 'JPEG'} {w} × {h}",
                    "rang": (0 if tif and bits >= 16 else 1 if tif else 2) + (0 if "naturel" not in f.name.lower() else 3)
                    + (6 if "brut" in f.name.lower() else 0)})
    out.sort(key=lambda s: (s["rang"], -s["largeur"] * s["hauteur"], s["nom"]))
    return out


def cadre(W, H, l_mm, h_mm, orientation="auto"):
    """Plus grand cadre aux proportions du support : (orientation retenue, largeur px, hauteur px).
    Le support peut se poser dans les deux sens : « auto » garde le sens qui conserve le plus de pixels."""
    def plus_grand(rl, rh):
        r = rl / rh
        w = min(W, H * r)
        return w, w / r
    cand = {"paysage": plus_grand(max(l_mm, h_mm), min(l_mm, h_mm)),
            "portrait": plus_grand(min(l_mm, h_mm), max(l_mm, h_mm))}
    if orientation not in cand:
        orientation = max(cand, key=lambda k: cand[k][0] * cand[k][1])
    w, h = cand[orientation]
    return orientation, w, h


def verdict(ppp):
    if ppp >= 240:
        return "excellent : aucun pixel visible, même le nez dessus"
    if ppp >= 150:
        return "très bon : net à distance de lecture"
    if ppp >= 100:
        return "correct : fin vu à 50 cm et plus, pixels devinables de très près"
    return "faible : pixels visibles de près ; à regarder à un mètre ou plus (ou cadre plus grand)"


def calcul(src, fmt, orientation="auto", cx=0.5, cy=0.5, taille=1.0, fond_perdu=0.0, sortie="natif", image_mm=None):
    """Rectangle de découpe (pixels de l'image) et résolution obtenue, sans rien écrire.
    image_mm : (largeur, hauteur) de l'image imprimée si elle n'occupe qu'une partie du support (sinon tout le
    support) ; elle doit y tenir, dans un sens ou dans l'autre. Le sens (portrait / paysage) vaut pour l'image."""
    W, H = int(src["largeur"]), int(src["hauteur"])
    L_mm, H_mm = float(fmt["largeur_mm"]), float(fmt["hauteur_mm"])
    if not (20 <= L_mm <= 3000 and 20 <= H_mm <= 3000):
        raise ValueError("dimensions du support hors limites (20 à 3000 mm)")
    if image_mm:
        l_mm, h_mm = float(image_mm[0]), float(image_mm[1])
        if not (10 <= l_mm and 10 <= h_mm):
            raise ValueError("taille d'image trop petite (1 cm au moins)")
        if max(l_mm, h_mm) > max(L_mm, H_mm) + 0.05 or min(l_mm, h_mm) > min(L_mm, H_mm) + 0.05:
            raise ValueError(f"{l_mm / 10:g} × {h_mm / 10:g} cm ne tient pas sur le support "
                             f"({L_mm / 10:g} × {H_mm / 10:g} cm)")
    else:
        l_mm, h_mm = L_mm, H_mm
    b = max(0.0, min(20.0, float(fond_perdu or 0)))
    orient, _, _ = cadre(W, H, l_mm, h_mm, orientation)
    gl, gh = (max(l_mm, h_mm), min(l_mm, h_mm)) if orient == "paysage" else (min(l_mm, h_mm), max(l_mm, h_mm))
    sl, sh = (max(L_mm, H_mm), min(L_mm, H_mm)) if orient == "paysage" else (min(L_mm, H_mm), max(L_mm, H_mm))
    marges = [round((sl - gl) / 2, 1), round((sh - gh) / 2, 1)]       # image centrée sur le support posé dans ce sens
    tl, th = gl + 2 * b, gh + 2 * b                              # taille imprimée, fond perdu compris
    r = tl / th
    wmax = min(W, H * r)
    taille = max(0.2, min(1.0, float(taille)))
    w = wmax * taille
    h = w / r
    x = float(cx) * W - w / 2
    y = float(cy) * H - h / 2
    x, y = max(0.0, min(W - w, x)), max(0.0, min(H - h, y))
    x0, y0, x1, y1 = int(round(x)), int(round(y)), int(round(x + w)), int(round(y + h))
    x1, y1 = min(W, max(x1, x0 + 1)), min(H, max(y1, y0 + 1))
    natif = (x1 - x0) / (tl / 25.4)
    try:
        cible = float(sortie)
    except (TypeError, ValueError):
        cible = None
    if cible:
        cible = max(72.0, min(1200.0, cible))
    ppp = cible or natif
    px = (int(round(tl / 25.4 * ppp)), int(round(th / 25.4 * ppp))) if cible else (x1 - x0, y1 - y0)
    return {"orientation": orient, "rect": [x0, y0, x1 - x0, y1 - y0], "support_mm": [sl, sh], "image_mm": [gl, gh],
            "marges_mm": marges, "partiel": bool(image_mm) and (marges[0] > 0.05 or marges[1] > 0.05), "imprime_mm": [tl, th],
            "fond_perdu": b, "ppp_natif": round(natif, 1), "ppp": round(ppp, 1), "pixels": list(px),
            "agrandi": bool(cible) and cible > natif * 1.01, "verdict": verdict(natif),
            "garde_pct": round(100 * (x1 - x0) * (y1 - y0) / (W * H))}


def _lire(f):
    """(H, W, 3) en flottants 0-1 et nombre de bits de l'original."""
    if f.suffix.lower() in (".tif", ".tiff"):
        import tifffile
        a = tifffile.imread(str(f))
        if a.ndim == 3 and a.shape[0] in (3, 4) and a.shape[-1] not in (3, 4):
            a = np.transpose(a, (1, 2, 0))
        if a.ndim == 2:
            a = np.repeat(a[..., None], 3, 2)
        a = a[..., :3]
        mx = 65535.0 if a.dtype == np.uint16 else 255.0 if a.dtype == np.uint8 else 1.0
        return a.astype(np.float32) / mx, 16 if a.dtype != np.uint8 else 8
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    with Image.open(f) as im:
        return np.asarray(im.convert("RGB"), dtype=np.float32) / 255.0, 8


def _nom(s):
    return re.sub(r"[^\w.-]+", "_", s).strip("_")


def fabriquer(travail, chemin, fmt, orientation="auto", cx=0.5, cy=0.5, taille=1.0, fond_perdu=0.0, sortie="natif",
              image_mm=None, log=print):
    src_f = galerie.chemin_sur(chemin)
    if src_f.parent.resolve() != (galerie.racine() / travail).resolve():
        raise ValueError("cette image n'appartient pas à ce travail")
    s = next((x for x in sources(travail) if x["chemin"] == chemin), None)
    if s is None:
        raise ValueError("image non imprimable (le JPEG de partage est réduit)")
    c = calcul(s, fmt, orientation, cx, cy, taille, fond_perdu, sortie, image_mm)
    img, bits = _lire(src_f)
    x, y, w, h = c["rect"]
    dec = np.ascontiguousarray(img[y:y + h, x:x + w])
    if c["pixels"] != [w, h]:
        import cv2
        log(f"agrandissement Lanczos {w}×{h} → {c['pixels'][0]}×{c['pixels'][1]}")
        dec = np.clip(cv2.resize(dec, tuple(c["pixels"]), interpolation=cv2.INTER_LANCZOS4), 0, 1)
    ppp = c["ppp"]
    tl, th = c["imprime_mm"]
    dest = src_f.parent / "impression"
    dest.mkdir(exist_ok=True)
    base = _nom(f"{src_f.stem}_impression_{tl:g}x{th:g}mm" + ("" if sortie in (None, "", "natif") else f"_{ppp:g}ppp"))
    from .steps.export import unique
    f_tif = unique(dest / f"{base}.tif")
    import tifffile
    arr = (dec * 65535 + 0.5).astype(np.uint16)
    tifffile.imwrite(str(f_tif), arr, photometric="rgb", resolution=(ppp, ppp), resolutionunit="INCH",
                     extratags=[(34675, 7, None, fitsio.srgb_icc(), True)])
    f_jpg = unique(dest / f"{base}.jpg")
    from PIL import Image
    Image.fromarray(fitsio.to_uint8(dec)).save(str(f_jpg), "JPEG", quality=100, subsampling=0, dpi=(ppp, ppp),
                                               icc_profile=fitsio.srgb_icc())
    log(f"écrit {f_tif.name} et {f_jpg.name}")
    r = galerie.racine().resolve()
    return {**c, "source": s["nom"], "bits_source": bits,
            "fichiers": [f_tif.resolve().relative_to(r).as_posix(), f_jpg.resolve().relative_to(r).as_posix()],
            "dossier": str(dest)}


def apercu(chemin, largeur=1200):
    """Aperçu JPEG en cache d'une image imprimable (le navigateur n'affiche pas les TIFF 16 bits)."""
    import hashlib
    from PIL import Image
    f = galerie.chemin_sur(chemin)
    st = f.stat()
    k = hashlib.sha1(f"impr|{f}|{st.st_mtime_ns}|{st.st_size}|{largeur}".encode()).hexdigest()[:20]
    out = galerie.VIGNETTES / f"{k}.jpg"
    if not out.exists():
        galerie.VIGNETTES.mkdir(parents=True, exist_ok=True)
        img, _ = _lire(f)
        im = Image.fromarray(fitsio.to_uint8(img))
        im.thumbnail((largeur, largeur))
        im.save(out, "JPEG", quality=85)
    return out
