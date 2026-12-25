"""Étapes : lancer, valider, passer, rejouer ; aperçus en direct (couleurs P8, retouches P11) ; rapport et avis."""
import time

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import FileResponse

from .. import config, jobs, pipeline
from ..steps import STEP_MAP
from .commun import proj

router = APIRouter()


@router.post("/api/projects/{name}/steps/{sid}/run")
def run_step(name: str, sid: str, data: dict = Body(...)):
    if sid not in STEP_MAP:
        raise HTTPException(404, "étape inconnue")
    variants = data.get("variants") or [{}]
    if len(variants) > 6:
        raise ValueError("6 variantes au maximum")
    p = proj(name)
    if jobs.busy(p.root):
        raise ValueError("un traitement de ce projet est déjà en cours : attendre qu'il se termine")
    job = jobs.submit(f"{p.state['target']} · {STEP_MAP[sid].title}",
                      lambda j: pipeline.run_variants(j, proj(name), sid, variants), key=p.root)
    return {"job": job.id}


def _prm_couleurs(data):
    from ..steps import STEP_MAP as SM
    return SM["P8"].clean(data.get("params") or {})


@router.post("/api/projects/{name}/couleurs/live")
def couleurs_live(name: str, data: dict = Body(default={})):
    """Calques réduits pour l'aperçu en direct des couleurs (P8), pour ces réglages ; {"manque": [...]} si un calcul
    lent (séparation des gaz, base calculée) doit d'abord être fait (couleurs/prepare)."""
    from ..steps.couleurs import live_sources
    cfg = config.load()
    return live_sources(proj(name), cfg, _prm_couleurs(data), int(cfg.get("live_width", 1400)))


@router.post("/api/projects/{name}/couleurs/prepare")
def couleurs_prepare(name: str, data: dict = Body(default={})):
    """Lance (en travail suivi) les calculs lents qui manquent pour ces réglages de couleurs."""
    from ..steps.base import Ctx
    from ..steps.couleurs import manque, prepare
    p = proj(name)
    prm = _prm_couleurs(data)
    todo = manque(p, config.load(), prm)
    if not todo:
        return {"pret": True}
    if jobs.busy(p.root):
        raise ValueError("un traitement de ce projet est déjà en cours : attendre qu'il se termine")
    noms = {"gaz": "séparation et débruitage des gaz", "base": "base calculée"}
    job = jobs.submit(f"{p.state['target']} · couleurs : " + ", ".join(noms[t] for t in todo),
                      lambda j: prepare(Ctx(proj(name), config.load(), j, "P8", 0), prm), key=p.root)
    return {"job": job.id, "manque": todo}


@router.post("/api/projects/{name}/couleurs/suggest")
def couleurs_suggest(name: str, data: dict = Body(default={})):
    """Réglages fins proposés d'après des mesures de la base choisie (avant réglage fin)."""
    from ..steps.couleurs import manque, suggest
    p, cfg, prm = proj(name), config.load(), _prm_couleurs(data)
    if manque(p, cfg, prm):
        raise ValueError("la base n'est pas encore prête : attendre la fin de sa préparation")
    reglages, lignes = suggest(p, cfg, prm)
    return {"reglages": reglages, "lignes": lignes}


@router.get("/api/projects/{name}/retouch")
def retouch(name: str):
    """Images pleine résolution pour l'éditeur de retouches (P11)."""
    from ..steps.retouches import retouch_sources
    return retouch_sources(proj(name))


@router.post("/api/projects/{name}/steps/{sid}/validate")
def validate(name: str, sid: str, data: dict = Body(...)):
    p = proj(name)
    pipeline.validate(p, sid, int(data.get("variant", 0)), trace=not data.get("auto"))
    return {"ok": True}


@router.post("/api/projects/{name}/replay")
def replay(name: str, data: dict = Body(default={})):
    p = proj(name)
    if jobs.busy(p.root):
        raise ValueError("un traitement de ce projet est déjà en cours")
    todo = pipeline.stale_steps(p)
    if not todo:
        raise ValueError("aucune étape à refaire")
    until = data.get("until")
    job = jobs.submit(f"{p.state['target']} · étapes refaites avec leurs réglages",
                      lambda j: pipeline.replay(j, lambda: proj(name), until), key=p.root)
    return {"job": job.id, "etapes": todo}


@router.post("/api/projects/{name}/steps/{sid}/skip")
def skip(name: str, sid: str):
    pipeline.skip(proj(name), sid)
    return {"ok": True}


@router.post("/api/projects/{name}/steps/{sid}/reopen")
def reopen(name: str, sid: str):
    proj(name).reopen(sid)
    return {"ok": True}


@router.get("/api/projects/{name}/steps/{sid}/report")
def step_report(name: str, sid: str):
    from .. import report
    return {"text": report.build(proj(name), sid)}


@router.post("/api/projects/{name}/steps/{sid}/advice")
def step_advice(name: str, sid: str, data: dict = Body(default={})):
    from .. import report
    if jobs.busy(proj(name).root):
        raise ValueError("un traitement de ce projet est en cours : l'avis attendra qu'il soit fini")
    cfg = config.load()
    model = data.get("model") or cfg.get("ollama_model") or (report.ollama_models(cfg["ollama_url"]) or [""])[0]
    if not model:
        raise ValueError("aucun modèle Ollama installé (ex. : ollama pull qwen2.5:7b)")
    from ..intentions import AVIS_UTILE
    if sid not in AVIS_UTILE:
        raise ValueError("l'avis du modèle local n'est pas proposé pour cette étape")
    from .. import historique
    p0 = proj(name)
    text = report.build(p0, sid, pour_modele=True)
    ex = historique.bloc_exemples(p0, sid, cfg)
    if ex:
        text += "\n\n" + ex

    def work(job):
        job.write(f"Avis demandé à {model} (Ollama) sur {sid} : {len(text)} caractères de rapport")
        ans = report.ollama_advice(cfg["ollama_url"], model, text, sid=sid)
        if not ans:
            raise RuntimeError(f"{model} a renvoyé une réponse vide : réessayer, ou choisir un autre modèle dans Réglages")
        job.write("Avis reçu ; modèle déchargé de la carte graphique.")
        job.write("— Avis —")
        for line in ans.splitlines():
            job.write("  " + line)
        p = proj(name)                       # gardé dans le projet : visible aussi après rechargement
        p.step(sid)["advice"] = {"text": ans, "model": model, "date": time.strftime("%Y-%m-%d %H:%M")}
        p.save()
        return {"advice": ans, "model": model, "step": sid}
    return {"job": jobs.submit(f"Avis Ollama · {sid}", work, key=proj(name).root).id}


@router.get("/api/projects/{name}/fullres")
def fullres(name: str, src: str, linear: int = 0):
    """JPEG pleine résolution d'un FITS du projet (comparaison des variantes), mis en cache dans apercus/."""
    import hashlib
    from .. import fitsio
    p = proj(name)
    f = (p.root / src).resolve()
    if p.root.resolve() not in f.parents or not f.exists():
        raise HTTPException(404, "image introuvable")
    key = hashlib.md5(f"{f}|{f.stat().st_mtime}|{linear}".encode()).hexdigest()[:12]
    out = p.root / "apercus" / f"plein_{key}.jpg"
    if not out.exists():
        fitsio.preview(f, out, bool(linear), width=100000, quality=92)
    return {"image": p.rel(out)}


@router.get("/api/projects/{name}/pose")
def pose_thumb(name: str, fichier: int, dev: str = ""):
    """Vignette d'une pose (débayérisée vite, étirée comme les autres aperçus), mise en cache."""
    from .. import fitsio, inventory
    from ..steps.sessions import proc_dir
    p = proj(name)
    src = proc_dir(p, dev) / f"combined_{int(fichier):05d}.fit" if dev else p.root / "process" / f"combined_{int(fichier):05d}.fit"
    if not src.exists():
        for ext in (".fits", ".fts"):
            if src.with_suffix(ext).exists():
                src = src.with_suffix(ext)
                break
        else:
            raise HTTPException(404, "pose introuvable (conversion S2 effacée ?)")
    out = p.root / "apercus" / "poses" / f"{dev or 'p'}_{int(fichier):05d}.jpg"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        rgb, hdr = inventory.quick_rgb(src)
        c0, m = fitsio.autostretch_params(rgb)
        fitsio.save_jpeg(fitsio.display(fitsio.apply_stretch(rgb, c0, m), hdr), out, quality=82, width=480)
    return FileResponse(str(out), headers={"Cache-Control": "no-store"})


@router.post("/api/projects/{name}/steps/{sid}/intention")
def intention(name: str, sid: str, data: dict = Body(...)):
    """Objectif cliqué -> meilleurs réglages proposés par Ollama d'après les mesures de l'étape. Pas de texte libre :
    la demande est écrite par l'appli à partir d'une liste fermée ; le résultat est contrôlé (réglages connus,
    affichés, dans leurs bornes ; en S3, poses choisies parmi celles que le tri a signalées)."""
    from .. import intentions, report
    if sid not in STEP_MAP:
        raise HTTPException(404, "étape inconnue")
    objectif = intentions.objectif_texte(sid, str(data.get("objectif") or ""))
    cfg = config.load()
    model = intentions.choose_model(cfg, report.ollama_models(cfg["ollama_url"]))
    if not model:
        raise ValueError("Ollama n'est pas disponible : utilise les réglages rapides, ou lance Ollama")
    p = proj(name)
    step = STEP_MAP[sid]
    if sid == "S3":
        groupes = step.poses(p) if hasattr(step, "poses") else []
        parts, expl, refus = [], [], []
        for g in groupes:
            r = intentions.poses_a_ecarter(cfg["ollama_url"], model, g.get("poses") or [], g.get("key") or "index_seq_1")
            parts.append((g.get("dev") or "", r.get("choix", [])))
            if r.get("explication"):
                expl.append((f"{g['dev']} : " if g.get("dev") else "") + r["explication"])
            refus += r.get("refuses", [])
        if len(parts) == 1 and not parts[0][0]:
            excl = ",".join(str(n) for n in parts[0][1])
        else:
            excl = " ; ".join(f"{d}: " + ",".join(str(n) for n in lst) for d, lst in parts)
        _proposition(p, sid, objectif, {"exclure": excl}, model)
        return {"reglages": {"exclure": excl}, "explication": " ".join(expl), "refuses": refus, "modele": model,
                "objectif": objectif}
    vals = {**step.defaults(), **{k: v for k, v in (data.get("vals") or {}).items() if k in step.defaults()}}
    rapport = report.build(p, sid, pour_modele=True) if (p.state["steps"].get(sid) or {}).get("variants") else ""
    from .. import historique
    exemples = historique.bloc_exemples(p, sid, cfg)
    out = intentions.traduire(cfg["ollama_url"], model, step, vals, objectif, rapport, exemples=exemples)
    out["modele"], out["objectif"] = model, objectif
    out["exemples"] = sum(1 for l in exemples.splitlines() if l.startswith("- "))
    _proposition(proj(name), sid, objectif, out["reglages"], model)
    return out


def _proposition(p, sid, objectif, reglages, model):
    """Garde ce qu'Ollama a proposé : l'historique notera à la validation si le conseil a été suivi."""
    lst = p.step(sid).setdefault("ollama_propositions", [])
    lst.append({"objectif": objectif, "reglages": reglages, "modele": model, "date": time.strftime("%Y-%m-%d %H:%M")})
    del lst[:-5]
    p.save()


@router.get("/api/historique")
def historique_resume():
    from .. import historique
    return historique.resume()


@router.post("/api/historique/importer")
def historique_importer():
    from .. import historique
    return {"ajoutes": historique.importer(), **historique.resume()}


@router.post("/api/historique/exporter")
def historique_exporter():
    """Jeu de données d'entraînement (pour plus tard), écrit à côté de l'historique."""
    from .. import historique
    dest = historique.chemin().with_name("atelier_entrainement.jsonl")
    return {"exemples": historique.exporter(dest), "fichier": str(dest)}
