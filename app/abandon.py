"""Abandonner un projet en cours : annuler ses traitements et supprimer son dossier de travail (<CIBLE>_combined).

Seul le dossier de travail de l'atelier est supprimé (empilements, essais, aperçus, exports non finalisés, fiche).
Les poses brutes (dossiers de sessions), les travaux finalisés (FINAUX TRAITES) et l'historique des choix ne sont pas
touchés. Garde-fous : le dossier doit être un dossier de projet de l'atelier, directement dans la racine des
sessions ; s'il contient des poses brutes d'une session (cas d'un rangement inhabituel), on refuse."""
import os
import shutil
import stat
import time
from pathlib import Path

from . import config, jobs
from .project import Project, slug


def _taille(root):
    n, octets = 0, 0
    for dp, _, fs in os.walk(root):
        for f in fs:
            try:
                octets += (Path(dp) / f).stat().st_size
                n += 1
            except OSError:
                pass
    return n, octets


def _dedans(chemin, root):
    try:
        Path(chemin).resolve().relative_to(Path(root).resolve())
        return True
    except (ValueError, OSError):
        return False


def _jobs(root):
    """Traitements en cours ou en attente qui travaillent dans ce dossier (pas ceux de toute la racine)."""
    r = str(Path(root))
    return [j for j in list(jobs.JOBS.values()) if j.status in ("en cours", "en attente") and j.key
            and (str(j.key) == r or _dedans(j.key, r))]


def _verifier(p):
    base = Path(config.load()["astro_root"]).resolve()
    root = p.root.resolve()
    if root.parent != base or not (root / "project.json").is_file() or root == base:
        raise ValueError("ce dossier n'est pas un dossier de projet de l'atelier : suppression refusée")
    bruts = [s.get("name") or s.get("path") for s in p.state.get("sessions") or []
             if not s.get("stack_importe") and s.get("path") and _dedans(s["path"], root)]
    if bruts:
        raise ValueError("des poses brutes sont rangées dans ce dossier de projet (" + ", ".join(map(str, bruts)) +
                         ") : déplace-les d'abord, suppression refusée pour ne pas les perdre")
    return root


def resume(p):
    """Ce que la suppression ferait disparaître, pour la confirmation."""
    root = _verifier(p)
    n, octets = _taille(root)
    exports = sorted(f.name for f in (root / "exports").glob("*") if f.is_file()) if (root / "exports").is_dir() else []
    fiche = sorted(f.name for f in (root / "fiche").glob("*.pdf")) if (root / "fiche").is_dir() else []
    faites = sum(1 for s in (p.state.get("steps") or {}).values() if s.get("status") == "done")
    return {"name": p.root.name, "cible": p.state.get("target"), "dossier": str(root), "fichiers": n, "octets": octets,
            "etapes_faites": faites, "exports": exports, "fiches": fiche,
            "sessions": [s.get("name") or Path(str(s.get("path", ""))).name for s in p.state.get("sessions") or []],
            "traitements": [j.title for j in _jobs(root)]}


def _effacer(root, essais=6):
    def forcer(fn, chemin, _exc):
        try:
            os.chmod(chemin, stat.S_IWRITE)               # Windows : fichiers en lecture seule
            fn(chemin)
        except OSError:
            pass
    for i in range(essais):
        shutil.rmtree(root, onerror=forcer)
        if not root.exists():
            return
        time.sleep(0.5 * (i + 1))                         # un aperçu ou Siril qui relâche un fichier
    reste = [str(x.relative_to(root)) for x in list(root.rglob("*"))[:5]]
    raise OSError("suppression incomplète, des fichiers sont encore ouverts (fenêtre de l'Explorateur, visionneuse, "
                  "Siril ?) : " + ", ".join(reste) + (" …" if reste else "") + " — ferme-les et recommence")


def supprimer(p, attente=60):
    """Annule les traitements du projet, attend qu'ils s'arrêtent, puis supprime le dossier de travail."""
    root = _verifier(p)
    for j in _jobs(root):
        j.request_cancel()
    fin = time.time() + attente
    while _jobs(root) and time.time() < fin:
        time.sleep(0.3)
    if _jobs(root):
        raise ValueError("un traitement de ce projet ne s'arrête pas : réessaie dans un instant")
    _effacer(root)
    return {"supprime": p.root.name}


def existant(astro_root, target):
    """Le projet qui porte déjà ce nom de cible (même dossier <CIBLE>_combined), ou None."""
    root = Path(astro_root) / f"{slug(str(target or '').strip())}_combined"
    if not (root / "project.json").is_file():
        return None
    p = Project.load(root)
    faites = sum(1 for s in (p.state.get("steps") or {}).values() if s.get("status") == "done")
    return {"name": root.name, "cible": p.state.get("target"), "etapes_faites": faites,
            "source": p.state.get("source") or "poses", "cree": p.state.get("created"),
            "sessions": [s.get("name") or Path(str(s.get("path", ""))).name for s in p.state.get("sessions") or []]}


def repartir(astro_root, target):
    """« Repartir de zéro » : supprime le projet existant de même nom avant d'en créer un nouveau."""
    e = existant(astro_root, target)
    if e:
        supprimer(Project.load(Path(astro_root) / e["name"]))
