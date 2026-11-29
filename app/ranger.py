"""« Ranger par objet » : passe les travaux finis de l'ancien rangement à plat (« NGC 6960 - Buc - 2026-09-16 au
2026-09-21 ») au rangement par objet (« NGC 6960/2026-09-16 au 2026-09-21 - Buc »), un dossier par objet et un
sous-dossier par travail.

Garde-fous : on ne fait que déplacer des dossiers entiers à l'intérieur du dossier des travaux finis ; rien n'est
copié, supprimé ni écrasé ; les anciens dossiers du pipeline (CIBLE_combined/keep) ne sont pas touchés. Deux travaux
des mêmes nuits deviennent « … » et « … - v2 » (le plus ancien traitement d'abord, d'après NOTES.md ou le FIT final).
Un journal « _rangement_<date>.txt » garde la liste des déplacements pour revenir en arrière à la main.

En ligne de commande (depuis le dossier de l'appli) :
    python -m app.ranger              # montre ce qui serait fait, sans rien toucher
    python -m app.ranger --appliquer  # le fait
"""
import os
import sys
from datetime import datetime
from pathlib import Path

from . import galerie
from .finalize import _clean_name


def plan(base=None):
    """Déplacements prévus : {"racine", "deplacements": [{src, dest, objet, travail}], "ignores": [nom, raison]}."""
    base = Path(base or galerie.racine())
    if not base.is_dir():
        raise ValueError(f"dossier introuvable : {base}")
    plats, ignores = [], []
    for d in sorted(base.iterdir()):
        if not d.is_dir() or d.name.startswith((".", "_")):
            continue
        if galerie._ancien(d):
            ignores.append({"nom": d.name, "raison": "ancien dossier du pipeline (_combined/keep) : pas touché"})
            continue
        if galerie.est_dossier_objet(d):
            continue                                            # déjà rangé
        cible, lieu, date = galerie.decouper(d.name)
        if not date:
            ignores.append({"nom": d.name, "raison": "nom sans date (« Cible - Lieu - date » attendu) : pas touché"})
            continue
        fichiers = [f for f in d.iterdir() if f.is_file()]
        plats.append({"dossier": d, "cible": cible, "lieu": lieu, "date": date,
                      "quand": galerie.date_traitement(fichiers) if fichiers else 0})
    # objets : dossier existant (même clé), sinon le nom écrit dans le plus ancien travail
    objets, pris, out = {}, {}, []                   # pris[obj] : {nom en minuscules: (date, lieu)}
    for t in sorted(plats, key=lambda t: t["quand"]):
        k = galerie._cle(t["cible"])
        if k not in objets:
            objets[k] = galerie.dossier_objet(t["cible"], base) or base / _clean_name(t["cible"])
        obj = objets[k]
        if obj not in pris:
            pris[obj] = {}
            for s in (obj.iterdir() if obj.is_dir() else []):
                if s.is_dir():
                    lieu_s, date_s, _ = galerie.decouper_travail(s.name)
                    pris[obj][s.name.lower()] = (date_s, lieu_s)
        deja = pris[obj]
        # mêmes nuits = mêmes poses = même lieu : on reprend celui du premier travail (le géocodage d'internet peut
        # répondre « Buc » une fois et « Le Chesnay-Rocquencourt » la suivante pour le même jardin)
        lieu = next((l for d, l in deja.values() if d == t["date"] and l), "") or t["lieu"]
        v = 1 + sum(1 for d, _ in deja.values() if d == t["date"])
        while galerie.nom_travail(t["date"], lieu, v).lower() in deja:
            v += 1
        nom = _clean_name(galerie.nom_travail(t["date"], lieu, v))
        deja[nom.lower()] = (t["date"], lieu)
        out.append({"src": str(t["dossier"]), "dest": str(obj / nom), "objet": obj.name, "travail": nom,
                    "lieu_avant": t["lieu"] if lieu != t["lieu"] else None})
    return {"racine": str(base), "deplacements": out, "ignores": ignores}


def appliquer(base=None, log=print):
    pl = plan(base)
    base = Path(pl["racine"]).resolve()
    faits = []
    journal = base / f"_rangement_{datetime.now():%Y-%m-%d_%H%M%S}.txt"
    for m in pl["deplacements"]:
        src, dest = Path(m["src"]).resolve(), Path(m["dest"])
        if src.parent != base or base not in dest.resolve().parents:
            raise RuntimeError(f"déplacement hors du dossier des travaux : {src} -> {dest} (arrêté)")
        if dest.exists():
            raise RuntimeError(f"« {dest} » existe déjà : rien d'écrasé (arrêté)")
        dest.parent.mkdir(parents=True, exist_ok=True)
        os.rename(src, dest)                                    # même disque : instantané, rien n'est copié
        faits.append(m)
        with journal.open("a", encoding="utf-8") as j:
            j.write(f"{src.name}  ->  {m['objet']}/{m['travail']}\n")
        log(f"Rangé : {src.name}  ->  {m['objet']}/{m['travail']}")
    if not faits:
        log("Rien à ranger : tout est déjà rangé par objet.")
    return {"racine": str(base), "deplacements": faits, "ignores": pl["ignores"],
            "journal": journal.name if faits else None}


def _main(argv):
    base = next((a for a in argv if not a.startswith("--")), None)
    if "--appliquer" in argv:
        r = appliquer(base)
        print(f"{len(r['deplacements'])} dossier(s) rangé(s)." + (f" Journal : {r['journal']}" if r["journal"] else ""))
        return
    r = plan(base)
    print(f"Dossier : {r['racine']}\n")
    for m in r["deplacements"]:
        print(f"  {Path(m['src']).name}\n    -> {m['objet']}/{m['travail']}"
              + (f"   (lieu « {m['lieu_avant']} » remplacé : mêmes nuits que le premier travail)" if m["lieu_avant"] else ""))
    for i in r["ignores"]:
        print(f"  (laissé tel quel) {i['nom']} : {i['raison']}")
    print("\nRien n'a été modifié. Pour le faire : python -m app.ranger --appliquer")


if __name__ == "__main__":
    _main(sys.argv[1:])
