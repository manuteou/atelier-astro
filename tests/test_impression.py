"""Impression sur un support de taille fixe (plaque UV 35,5 × 28 cm) : cadre aux bonnes proportions, sens choisi
pour garder le plus de pixels, découpe pixel pour pixel en pleine résolution (ppp inscrits pour la taille exacte),
agrandissement à 300 ppp, fond perdu, taille d'image plus petite que la plaque, sources et sécurité des chemins.
Lancer : python tests/test_impression.py"""
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
tmp = Path(tempfile.mkdtemp(prefix="impression_"))
racine = tmp / "FINAUX"
trav = racine / "NGC 7000 - Buc - 2026-09-12"
trav.mkdir(parents=True)
os.environ["ATELIER_VIGNETTES"] = str(tmp / "vign")

from app import config, galerie, impression  # noqa: E402
config.load = lambda: {**config.DEFAULTS, "dossier_finaux": str(racine)}
galerie.config.load = impression.config.load = config.load
import tifffile  # noqa: E402
from PIL import Image  # noqa: E402

W, H = 1080, 1920                                   # Seestar S50 : image en portrait
rng = np.random.default_rng(1)
img = (rng.random((H, W, 3)) * 65535).astype(np.uint16)
img[:, :, 0] = np.arange(W, dtype=np.uint16)[None, :] * 60          # repère : la colonne se lit dans le rouge
img[:, :, 1] = np.arange(H, dtype=np.uint16)[:, None] * 30          # et la ligne dans le vert
tifffile.imwrite(str(trav / "NGC7000_FINAL.tif"), img, photometric="rgb")
Image.fromarray((img >> 8).astype(np.uint8)).save(trav / "NGC7000_FINAL_colorise_HD.jpg", quality=95)
Image.fromarray((img[::4, ::4] >> 8).astype(np.uint8)).save(trav / "NGC7000_FINAL_partage.jpg")

src = impression.sources(trav.name)
assert src[0]["nom"] == "NGC7000_FINAL.tif" and src[0]["bits"] == 16, src
assert all("partage" not in s["nom"] for s in src), "le JPEG de partage est réduit : jamais pour imprimer"
s = src[0]
plaque = impression.formats()[0]
assert plaque["largeur_mm"] == 355 and plaque["hauteur_mm"] == 280

# image portrait : la plaque se pose en portrait (28 × 35,5) ; toute la largeur gardée
c = impression.calcul(s, plaque)
assert c["orientation"] == "portrait" and c["image_mm"] == [280, 355], c
x, y, w, h = c["rect"]
assert w == W and abs(h - W * 355 / 280) <= 1 and abs(c["ppp_natif"] - W / (280 / 25.4)) < 0.2, c
assert "faible" in c["verdict"] or "correct" in c["verdict"], c["verdict"]
assert y == round((H - h) / 2), "centré par défaut"
# paysage forcé : cadre bien plus petit
cp = impression.calcul(s, plaque, orientation="paysage")
assert cp["rect"][2] == W and abs(cp["rect"][3] - W * 280 / 355) <= 1 and cp["image_mm"] == [355, 280]
# placement et taille : le cadre reste dans l'image
c2 = impression.calcul(s, plaque, cx=0.0, cy=1.0, taille=0.5)
x2, y2, w2, h2 = c2["rect"]
assert x2 == 0 and y2 + h2 == H and abs(w2 - W / 2) <= 1 and c2["ppp_natif"] < c["ppp_natif"]
# fond perdu : les proportions suivent la taille imprimée fond perdu compris
cf = impression.calcul(s, plaque, fond_perdu=3)
assert cf["imprime_mm"] == [286, 361] and abs(cf["rect"][3] / cf["rect"][2] - 361 / 286) < 0.002, cf
# taille d'image plus petite : 30 × 20 cm sur la plaque, en portrait (20 × 30), centrée
ct = impression.calcul(s, plaque, image_mm=[300, 200])
assert ct["image_mm"] == [200, 300] and ct["marges_mm"] == [40.0, 27.5] and ct["partiel"], ct
assert abs(ct["rect"][3] / ct["rect"][2] - 1.5) < 0.002 and ct["ppp_natif"] > c["ppp_natif"]
try:
    impression.calcul(s, plaque, image_mm=[400, 200])
    raise AssertionError("40 cm ne tient pas sur la plaque")
except ValueError as e:
    assert "ne tient pas" in str(e)
assert not impression.calcul(s, plaque, image_mm=[355, 280])["partiel"]

# fabrication pleine résolution : pixels identiques à l'original, ppp inscrits pour 28 × 35,5 cm
r = impression.fabriquer(trav.name, src[0]["chemin"], plaque, cx=0.3, cy=0.4, taille=0.8, log=lambda *a: None)
f_tif = racine / r["fichiers"][0]
a = tifffile.imread(str(f_tif))
x, y, w, h = r["rect"]
assert a.shape == (h, w, 3) and np.array_equal(a, img[y:y + h, x:x + w]), "découpe non identique à l'original"
with tifffile.TiffFile(str(f_tif)) as t:
    xr = t.pages[0].tags["XResolution"].value
    ppp = xr[0] / xr[1]
assert abs(w / ppp * 25.4 - 280) < 0.5, (w, ppp)
with Image.open(racine / r["fichiers"][1]) as im:
    assert im.size == (w, h) and abs(im.info["dpi"][0] - ppp) < 1
assert f_tif.parent.name == "impression" and sorted(p.name for p in trav.iterdir() if p.is_file()) == [
    "NGC7000_FINAL.tif", "NGC7000_FINAL_colorise_HD.jpg", "NGC7000_FINAL_partage.jpg"], "rien d'autre ne change"

# agrandi à 300 ppp : taille en pixels pour 28 × 35,5 cm à 300 ppp
r3 = impression.fabriquer(trav.name, src[0]["chemin"], plaque, sortie="300", log=lambda *a: None)
a3 = tifffile.imread(str(racine / r3["fichiers"][0]))
assert a3.shape[:2] == (round(355 / 25.4 * 300), round(280 / 25.4 * 300)) and r3["agrandi"], a3.shape
assert r3["fichiers"][0] != r["fichiers"][0]
# un deuxième fichier identique ne remplace pas le premier
r4 = impression.fabriquer(trav.name, src[0]["chemin"], plaque, cx=0.3, cy=0.4, taille=0.8, log=lambda *a: None)
assert r4["fichiers"][0] != r["fichiers"][0] and "_v2" in r4["fichiers"][0]

# depuis le JPEG
rj = impression.fabriquer(trav.name, src[1]["chemin"], plaque, log=lambda *a: None)
assert rj["bits_source"] == 8
# aperçu (le navigateur n'affiche pas les TIFF 16 bits)
assert impression.apercu(src[0]["chemin"]).exists()
# sécurité : pas de chemin hors du dossier des travaux, pas d'image d'un autre travail
for mauvais in ("../x", "/etc"):
    try:
        impression.sources(mauvais)
        raise AssertionError("chemin hors des travaux accepté")
    except FileNotFoundError:
        pass
(racine / "Autre - Buc - 2026").mkdir()
try:
    impression.fabriquer("Autre - Buc - 2026", src[0]["chemin"], plaque, log=lambda *a: None)
    raise AssertionError("image d'un autre travail acceptée")
except ValueError:
    pass
# tailles et formats retenus
vals = {}
config.set_value = lambda k, v: vals.__setitem__(k, v)
impression.config.set_value = config.set_value
impression.retenir_taille(150, 100)
assert vals["tailles_impression"][-1] == {"nom": "15 × 10 cm", "largeur_mm": 150, "hauteur_mm": 100}
impression.retenir_format("", 297, 210)
assert vals["formats_impression"][-1]["largeur_mm"] == 297
print("OK")
