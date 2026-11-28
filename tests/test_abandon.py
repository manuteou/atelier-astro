"""Abandonner un projet : traitement en cours annulé puis dossier de travail supprimé (et pas recréé), poses brutes et
autres projets intacts, refus hors des dossiers de projet ; nouveau projet de même nom : reprendre ou repartir de
zéro, choix obligatoire. Lancer : python tests/test_abandon.py"""
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
tmp = Path(tempfile.mkdtemp(prefix="abandon_"))
racine = tmp / "Astrophoto"
racine.mkdir()
os.environ["ATELIER_ROOT"] = str(racine)
os.environ["ATELIER_HISTORIQUE"] = str(tmp / "choix.jsonl")

from fastapi.testclient import TestClient  # noqa: E402

from app import abandon, jobs  # noqa: E402
from app.main import app  # noqa: E402
from app.project import Project  # noqa: E402

ses = racine / "NGC 7000_IRCUT_2026-09-12" / "lights"
ses.mkdir(parents=True)
(ses / "Light_001.fit").write_bytes(b"brut")
p = Project.create(racine, "NGC 7000", "nebuleuse", "Seestar S50", [{"path": str(ses.parent), "name": ses.parent.name}])
(p.root / "process" / "essai.fit").write_bytes(b"x" * 1000)
(p.root / "exports" / "NGC7000_FINAL.tif").write_bytes(b"x")
p.state["steps"]["S3"] = {"status": "done"}
p.save()
autre = Project.create(racine, "M 33", "galaxie", "", [])
c = TestClient(app)

# résumé pour la confirmation
r = c.get(f"/api/projects/{p.root.name}/abandon").json()
assert r["fichiers"] >= 3 and r["etapes_faites"] == 1 and r["exports"] == ["NGC7000_FINAL.tif"], r
assert r["sessions"] == ["NGC 7000_IRCUT_2026-09-12"] and r["traitements"] == []

# un traitement tourne et écrit dans le projet : il est annulé, le dossier supprimé et pas recréé
def travail(job):
    while True:
        job.checkpoint()
        (p.root / "process").mkdir(parents=True, exist_ok=True)
        (p.root / "process" / "en_cours.tmp").write_bytes(b"x")
        time.sleep(0.05)
j = jobs.submit("Empilement (test)", travail, key=p.root)
time.sleep(0.3)
assert j.status == "en cours"
assert c.get(f"/api/projects/{p.root.name}/abandon").json()["traitements"] == ["Empilement (test)"]
assert c.post(f"/api/projects/{p.root.name}/supprimer", json={}).status_code == 400, "confirmation obligatoire"
assert c.post(f"/api/projects/{p.root.name}/supprimer", json={"confirmer": p.root.name}).json() == {"supprime": "NGC7000_combined"}
assert j.status == "annulé" and not p.root.exists()
time.sleep(0.4)
assert not p.root.exists(), "le traitement annulé ne doit pas recréer le dossier"
assert (ses / "Light_001.fit").read_bytes() == b"brut", "poses brutes intactes"
assert (autre.root / "project.json").exists(), "autre projet intact"
assert [x["name"] for x in c.get("/api/projects").json()] == ["M33_combined"]

# garde-fous : poses brutes rangées dans le dossier du projet, nom hors de la racine
q = Project.create(racine, "IC 1396", "nebuleuse", "", [])
(q.root / "lights").mkdir()
q.state["sessions"] = [{"path": str(q.root), "name": "rangée dedans"}]
q.save()
assert c.post(f"/api/projects/{q.root.name}/supprimer", json={"confirmer": q.root.name}).status_code == 400
assert q.root.exists()
for n in ("..", "%2E%2E", "M33_combined%2F.."):
    assert c.post(f"/api/projects/{n}/supprimer", json={"confirmer": ".."}).status_code != 200
assert racine.exists() and (autre.root / "project.json").exists()

# nouveau projet de même nom : il faut choisir
ses_dir = str(ses.parent)
e = c.get("/api/projets/existant", params={"target": "M 33"}).json()["existant"]
assert e and e["name"] == "M33_combined"
assert c.get("/api/projets/existant", params={"target": "NGC 7000"}).json()["existant"] is None
from app import inventory  # noqa: E402
inventory.describe = lambda path: {"path": str(path), "name": Path(path).name}
r = c.post("/api/projects", json={"target": "M 33", "type": "galaxie", "sessions": [ses_dir]})
assert r.status_code == 400 and "existe déjà" in r.json()["detail"], r.json()
(autre.root / "process" / "vieux.fit").write_bytes(b"vieux")
autre.state["steps"]["S3"] = {"status": "done"}
autre.save()
r = c.post("/api/projects", json={"target": "M 33", "type": "galaxie", "sessions": [ses_dir], "existant": "reprendre"})
assert r.status_code == 200 and (autre.root / "process" / "vieux.fit").exists()
assert Project.load(autre.root).state["steps"]["S3"]["status"] == "stale", "nouvelle nuit : l'étape est à refaire"
r = c.post("/api/projects", json={"target": "M 33", "type": "galaxie", "sessions": [ses_dir], "existant": "repartir"})
assert r.status_code == 200 and not (autre.root / "process" / "vieux.fit").exists()
assert Project.load(autre.root).state["steps"] == {}, "repartir de zéro : aucune étape reprise"
# nom différent : aucune question
r = c.post("/api/projects", json={"target": "NGC 7000", "type": "nebuleuse", "sessions": [ses_dir]})
assert r.status_code == 200
print("OK")
