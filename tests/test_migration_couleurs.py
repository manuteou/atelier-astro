"""Reprise des projets et presets d'avant l'étape Couleurs unique : les réglages des anciennes étapes P7BIS, P8B, P8
et P8F sont convertis en réglages de la nouvelle P8, qui devient « à refaire ». Lancer : python tests/test_migration_couleurs.py"""
import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from app.migration_couleurs import convertir, migrer_preset  # noqa: E402
from app.project import Project  # noqa: E402
from app.steps import ORDER, STEP_MAP  # noqa: E402

P8 = STEP_MAP["P8"]
assert not {"P7BIS", "P8B", "P8F"} & set(ORDER), ORDER

# 1. projet complet : étoiles colorées, couleurs par gaz, contraste local, réglage fin, fusion faite
root = Path(tempfile.mkdtemp()) / "X_combined"
root.mkdir()
state = {"name": root.name, "target": "X", "T": "X", "type": "nebuleuse", "sessions": [], "mode": "A", "files": {
    "bicolore": "X_bicolore.fit", "G_final": "X_G_final.fit", "G_fin": "X_G_fin.fit", "stars_couleur": "X_sc.fit",
    "naturel": "X_nat.fit"}, "facts": {}, "fiche": {}, "steps": {
    "P7T": {"status": "done", "params": {}},
    "P7BIS": {"status": "done", "params": {"K": 2.0, "vert": True}},
    "P8B": {"status": "done", "params": {"registre": "fidele", "oiii_gain": 2.2, "oiii_debruit": 0.3, "force": 0.9}},
    "P8": {"status": "done", "params": {"methode": "aucune", "contraste": True, "c_force": 0.5, "aplanir": True}},
    "P8F": {"status": "done", "params": {"temperature": 0.1, "clarte": 0.2, "noirs": 0.01, "proteger_fond": True}},
    "P9": {"status": "done", "params": {}}, "P12": {"status": "done", "params": {}}}}
(root / "project.json").write_text(json.dumps(state), encoding="utf-8")
p = Project.load(root)
st = p.state["steps"]
assert not {"P7BIS", "P8B", "P8F"} & set(st), st.keys()
n = st["P8"]
assert n["status"] == "stale" and "migration" in n and "P6N" in n["migration"], n
prm = n["params"]
assert prm["base"] == "gaz" and prm["oiii_gain"] == 2.2 and prm["force_gaz"] == 0.9 and prm["registre"] == "fidele", prm
assert prm["K"] == 2.0 and prm["vert"] is True and prm["temperature"] == 0.1 and abs(prm["clarte"] - 0.7) < 1e-9, prm
assert st["P9"]["status"] == "stale" and st["P12"]["status"] == "stale", (st["P9"], st["P12"])
assert not {"bicolore", "G_fin", "G_final", "stars_couleur"} & set(p.state["files"]) and "naturel" in p.state["files"]
assert P8.clean(prm)["oiii_gain"] == 2.2                          # réglages valides pour la nouvelle étape
assert P8.summary(p)[0].startswith("Projet repris"), P8.summary(p)
assert Project.load(root).state["steps"]["P8"]["params"] == prm   # enregistré, et pas reconverti au chargement suivant
print("  ok  projet repris : gaz, étoiles, contraste local et réglage fin convertis ; P8 et la suite à refaire")

# 2. fantaisies de l'ancienne P8
cas = [({"methode": "satu", "satu": 0.3}, {"base": "naturel", "saturation": 0.3}),
       ({"methode": "rose", "force": 0.5}, {"base": "degrade", "c1": "#b0306e", "force_degrade": 0.5}),
       ({"methode": "degrade", "c1": "#111111", "c2": "#eeeeee", "force": 0.7, "etendue": 0.4},
        {"base": "degrade", "c1": "#111111", "c2": "#eeeeee", "etendue": 0.4}),
       ({"methode": "dore", "force": 0.3, "lissage": 8}, {"base": "dore", "force_base": 0.3, "lissage": 8}),
       ({"methode": "hii", "force": 1.0, "seuil": 3.0}, {"base": "hii", "seuil": 3.0}),
       ({"methode": "cuivre_bleu", "force": 0.8}, {"base": "gaz", "registre": "fantaisie", "palette": "cuivre_bleu", "force_gaz": 0.8})]
for old, attendu in cas:
    got, _ = convertir(r8=old)
    assert all(got[k] == v for k, v in attendu.items()), (old, got)
    assert got["K"] == 1.0, got                                    # pas d'ancienne P7BIS : couleur d'origine
print("  ok  saturation, teintes, dégradé, bases calculées et palettes de l'ancienne P8 convertis")

# 3. projet où rien n'était validé : nouvelle P8 à faire, sans message
root2 = Path(tempfile.mkdtemp()) / "Y_combined"
root2.mkdir()
(root2 / "project.json").write_text(json.dumps({**state, "steps": {"P8B": {"status": "essai", "variants": [{"params": {}}]}}, "files": {}}))
st2 = Project.load(root2).state["steps"]
assert st2["P8"]["status"] == "todo" and "migration" not in st2["P8"] and "P8B" not in st2, st2

# 4. projet déjà à la nouvelle version : rien ne bouge
root3 = Path(tempfile.mkdtemp()) / "Z_combined"
root3.mkdir()
neuf = {**state, "steps": {"P8": {"status": "done", "params": {"base": "naturel", "K": 1.0}}}, "files": {"G_final": "a.fit"}}
(root3 / "project.json").write_text(json.dumps(neuf))
assert Project.load(root3).state == json.loads(json.dumps(neuf))

# 5. preset
d = migrer_preset({"steps": {"P7BIS": [{"K": 1.6}], "P8B": "passer", "P8": [{"methode": "froid", "force": 0.4}],
                             "P8F": [{"vibrance": 0.2}], "P9": [{}]}})
assert set(d["steps"]) == {"P8", "P9"} and d["steps"]["P8"][0]["base"] == "froid" and d["steps"]["P8"][0]["K"] == 1.6 \
    and d["steps"]["P8"][0]["vibrance"] == 0.2, d
print("  ok  projets sans validation ou déjà à jour laissés tels quels ; presets convertis")
print("OK")
