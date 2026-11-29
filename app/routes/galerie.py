"""Exploration des travaux terminés (lecture seule)."""
import os
import webbrowser

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from .. import config, galerie, jobs

router = APIRouter()


@router.get("/api/galerie")
def liste():
    return galerie.explorer()


def _sur(rel):
    try:
        return galerie.chemin_sur(rel)
    except (FileNotFoundError, ValueError):
        raise HTTPException(404)


@router.get("/galerie/fichier/{rel:path}")
def fichier(rel: str):
    return FileResponse(str(_sur(rel)))


@router.get("/galerie/vignette/{rel:path}")
def vignette(rel: str, l: int = 480):
    _sur(rel)
    try:
        return FileResponse(str(galerie.vignette(rel, l)), headers={"Cache-Control": "max-age=86400"})
    except OSError:
        raise HTTPException(415, "image illisible")


@router.get("/api/galerie/notes/{rel:path}")
def notes(rel: str):
    return {"texte": _sur(rel).read_text(encoding="utf-8", errors="replace")}


@router.post("/api/galerie/ouvrir")
def ouvrir(data: dict):
    d = (galerie.racine() / str(data.get("id") or "")).resolve()
    base = galerie.racine().resolve()
    if not (d == base or base in d.parents) or not d.is_dir():
        raise HTTPException(404)
    try:
        if os.name == "nt":
            os.startfile(str(d))  # noqa
        else:
            webbrowser.open(d.as_uri())
    except Exception as e:
        raise ValueError(str(e))
    return {"ok": True}


@router.get("/api/galerie/ranger")
def ranger_plan():
    from .. import ranger
    return ranger.plan()


@router.post("/api/galerie/ranger")
def ranger_appliquer(data: dict):
    """Range les dossiers à plat par objet (déplacements seulement, rien n'est supprimé ni écrasé)."""
    from .. import ranger
    if not data.get("confirme"):
        raise ValueError("confirmation manquante")
    return {"job": jobs.submit("Mes travaux · rangement par objet", lambda job: ranger.appliquer(log=job.write),
                               key=galerie.racine()).id}


@router.get("/api/galerie/site")
def site_infos():
    from .. import site
    cfg = config.load()
    return {"dossier": str(site.dossier()), "depot": cfg.get("site_depot") or "", "titre": cfg.get("site_titre") or ""}


@router.post("/api/galerie/site")
def site_fabriquer(data: dict):
    """Fabrique le site (et le publie si data.publier) : travail en arrière-plan."""
    from .. import site
    titre = str(data.get("titre") or "").strip()[:80]
    depot = site.normaliser_depot(data.get("depot"))
    publier = bool(data.get("publier"))
    config.set_value("site_titre", titre)
    if depot:
        config.set_value("site_depot", depot)
    dest = site.dossier()

    def work(job):
        if publier:
            return site.publier(depot, dest, titre, job.write)
        return site.construire(dest, titre, job.write)
    return {"job": jobs.submit("Mes travaux · " + ("publication du site" if publier else "fabrication du site"), work,
                               key=dest).id}


@router.post("/api/galerie/site/ouvrir")
def site_ouvrir():
    from .. import site
    f = site.dossier() / "index.html"
    if not f.exists():
        raise HTTPException(404, "site pas encore fabriqué")
    webbrowser.open(f.as_uri())
    return {"ok": True}


# ------------------------------------------------------------------ impression sur un support de taille fixe
@router.get("/galerie/apercu_impression/{rel:path}")
def impression_apercu(rel: str):
    from .. import impression
    _sur(rel)
    try:
        return FileResponse(str(impression.apercu(rel)), headers={"Cache-Control": "max-age=86400"})
    except OSError:
        raise HTTPException(415, "image illisible")


@router.get("/api/galerie/impression/{travail:path}")
def impression_infos(travail: str):
    from .. import impression
    try:
        return {"sources": impression.sources(travail), "formats": impression.formats(), "tailles": impression.tailles()}
    except FileNotFoundError:
        raise HTTPException(404)


def _args(data):
    try:
        fmt = {"nom": str(data.get("nom") or "")[:60], "largeur_mm": float(data["largeur_mm"]),
               "hauteur_mm": float(data["hauteur_mm"])}
        im = data.get("image_mm")
        im = [float(im[0]), float(im[1])] if im else None
        return dict(fmt=fmt, image_mm=im, orientation=str(data.get("orientation") or "auto"), cx=float(data.get("cx", 0.5)),
                    cy=float(data.get("cy", 0.5)), taille=float(data.get("taille", 1)),
                    fond_perdu=float(data.get("fond_perdu") or 0), sortie=str(data.get("sortie") or "natif"))
    except (KeyError, TypeError, ValueError):
        raise HTTPException(400, "réglages d'impression invalides")


@router.post("/api/galerie/impression/calcul")
def impression_calcul(data: dict):
    from .. import impression
    s = next((x for x in impression.sources(str(data.get("travail") or "")) if x["chemin"] == data.get("chemin")), None)
    if not s:
        raise HTTPException(404, "image introuvable")
    return impression.calcul(s, **_args(data))


@router.post("/api/galerie/impression")
def impression_fabriquer(data: dict):
    from .. import impression
    a = _args(data)
    travail, chemin = str(data.get("travail") or ""), str(data.get("chemin") or "")
    if data.get("retenir"):
        impression.retenir_format(a["fmt"]["nom"], a["fmt"]["largeur_mm"], a["fmt"]["hauteur_mm"])
    if data.get("retenir_taille") and a["image_mm"]:
        impression.retenir_taille(*a["image_mm"])
    return {"job": jobs.submit("Mes travaux · fichier d'impression",
                               lambda job: impression.fabriquer(travail, chemin, log=job.write, **a)).id}
