"""Couleurs en direct (P8) : l'aperçu (web/js/etapes/tune.js, exécuté avec Node) doit donner la même image que la
pleine résolution (app/color_ops.py : tune, puis compose avec les couleurs par gaz, le dégradé et la couleur des
étoiles), et chaque curseur doit agir dans le bon sens.
Lancer : python tests/test_tune_js.py"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
from app import color_ops  # noqa: E402

if not shutil.which("node"):
    print("Node absent : test ignoré")
    raise SystemExit(0)

# image de test 8 bits : ciel sombre, nébuleuse rouge avec une bulle bleue, filaments (détail fin)
H, W = 120, 180
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
neb = np.exp(-((xx - 70) ** 2 + (yy - 60) ** 2) / (2 * 30 ** 2))
bulle = np.exp(-((xx - 130) ** 2 + (yy - 55) ** 2) / (2 * 18 ** 2))
fil = 0.08 * np.sin(xx / 3.0) * np.sin(yy / 4.0) * neb
img = np.stack([0.08 + 0.55 * neb + 0.10 * bulle + fil,
                0.08 + 0.20 * neb + 0.30 * bulle + fil,
                0.08 + 0.22 * neb + 0.45 * bulle + fil])
img8 = np.round(np.clip(img, 0, 1) * 255).astype(np.uint8)
x = img8.astype(np.float32) / 255
sky = float(np.median(x.mean(0)[x.mean(0) < np.percentile(x.mean(0), 30)]))

CAS = [
    {},
    {"temperature": 0.3, "teinte": -0.4, "rotation": -10, "saturation": 0.2, "vibrance": 0.3, "luminosite": 1.1, "noirs": 0.01},
    {"ombres": 0.8},
    {"hautes_lumieres": 0.8},
    {"clarte": 0.8},
    {"sat_rouge": 0.6, "sat_bleu": -0.3},
    {"sat_bleu": 0.8},
    {"ombres": 0.5, "hautes_lumieres": 0.4, "clarte": 0.6, "sat_bleu": 0.5, "proteger_fond": False},
]

tmp = Path(tempfile.mkdtemp())
shutil.copy(ROOT / "web/js/etapes/tune.js", tmp / "tune.mjs")
(tmp / "run.mjs").write_text("""
import { liveTune } from "./tune.mjs";
import { readFileSync } from "fs";
const job = JSON.parse(readFileSync(process.argv[2], "utf8"));
const base = new Uint8ClampedArray(job.rgba);
const res = job.cas.map(prm => { const out = new Uint8ClampedArray(base.length); liveTune(prm, job.sky, base, null, out, false, job.w); return Array.from(out); });
process.stdout.write(JSON.stringify(res));
""")
rgba = np.concatenate([np.moveaxis(img8, 0, 2), np.full((H, W, 1), 255, np.uint8)], 2).ravel().tolist()
(tmp / "job.json").write_text(json.dumps({"rgba": rgba, "sky": sky, "w": W, "cas": CAS}))
js = json.loads(subprocess.run(["node", str(tmp / "run.mjs"), str(tmp / "job.json")], capture_output=True, text=True,
                               check=True).stdout)

obj = x.mean(0) > sky + 0.1
ciel = x.mean(0) <= np.percentile(x.mean(0), 15)          # vrai ciel (la nébuleuse faible, elle, doit s'éclaircir)
bleu = (x[2] > x[0]) & obj
rouge = (x[0] > x[2] + 0.1) & obj
for prm, out in zip(CAS, js):
    j = np.moveaxis(np.array(out, np.uint8).reshape(H, W, 4)[..., :3], 2, 0).astype(int)
    py = color_ops.tune(x, prm, sky)
    p8 = np.round(np.clip(py, 0, 1) * 255).astype(int)
    diff = np.abs(j - p8)
    assert diff.max() <= 2, f"aperçu ≠ pleine résolution pour {prm} : écart max {diff.max()} (moyen {diff.mean():.2f})"
    print(f"  ok  {json.dumps(prm, ensure_ascii=False) or '{}'} : écart aperçu / pleine résolution max {diff.max()}")

ref = color_ops.tune(x, {}, sky)
L = lambda y: y.mean(0)
chroma = lambda y: y.max(0) - y.min(0)
om = color_ops.tune(x, {"ombres": 0.8}, sky)
assert np.median(L(om)[obj]) > np.median(L(ref)[obj]) + 0.02, "ombres : les tons moyens de l'objet doivent monter"
assert abs(np.median(L(om)[ciel]) - np.median(L(ref)[ciel])) < 0.005, "ombres : le ciel ne doit pas bouger"
hl = color_ops.tune(x, {"hautes_lumieres": 0.8}, sky)
assert np.percentile(L(hl)[obj], 99) < np.percentile(L(ref)[obj], 99) - 0.01, "hautes lumières : le cœur doit baisser"
cl = color_ops.tune(x, {"clarte": 0.8}, sky)
hp = lambda y: L(y) - color_ops.box_blur3(L(y), color_ops.box_radius(W))
assert hp(cl)[obj].std() > 1.3 * hp(ref)[obj].std(), "contraste local : le détail de l'objet doit augmenter"
sb = color_ops.tune(x, {"sat_bleu": 0.8}, sky)
assert np.median(chroma(sb)[bleu]) > np.median(chroma(ref)[bleu]) * 1.2, "saturation des bleus : la bulle doit se saturer"
assert abs(np.median(chroma(sb)[rouge]) - np.median(chroma(ref)[rouge])) < 0.01, "saturation des bleus : le rouge ne doit pas bouger"
print("  ok  chaque curseur agit dans le bon sens (ombres, hautes lumières, contraste local, saturation par couleur)")

# ---------------------------------------------------------------- composition complète (base + réglage fin + étoiles)
# mêmes entrées des deux côtés : base 8 bits, gaz et luminance lissée en 16 bits (comme l'aperçu les reçoit)
q16 = lambda a: np.round(np.clip(a, 0, 1) * 65535).astype(np.uint16)
Ha16 = q16(x[0])
O16 = q16(np.clip((x[1] + x[2]) / 2 - 0.25 * (x[0] - 0.08), 0, 1))
Haf, Of = Ha16.astype(np.float32) / 65535, O16.astype(np.float32) / 65535
gz = {"fh": 0.08, "fo": 0.075, "alpha": 0.25, "sh": float(np.percentile(Haf, 99) - 0.08)}
ls_, gs_ = color_ops.gradient_stats(x)
ls16 = q16(ls_)
lsf = ls16.astype(np.float32) / 65535
st8 = np.zeros((3, H, W), np.uint8)                         # quelques étoiles colorées
for k, (cy, cx, col) in enumerate([(20, 30, (255, 200, 150)), (90, 150, (150, 200, 255)), (60, 100, (200, 255, 180))]):
    d2 = (xx - cx) ** 2 + (yy - cy) ** 2
    for c in range(3):
        st8[c] = np.maximum(st8[c], (col[c] * np.exp(-d2 / 8)).astype(np.uint8))
stf = st8.astype(np.float32) / 255
vert = color_ops.green_factor(stf)
CAS2 = [
    {"base": "naturel", "K": 1.0},
    {"base": "naturel", "K": 2.2, "vert": True, "saturation": 0.3, "clarte": 0.5},
    {"base": "gaz", "registre": "fidele", "oiii_gain": 2.4, "K": 1.6},
    {"base": "gaz", "registre": "fantaisie", "palette": "perso", "c_ha": "#ff3020", "c_oiii": "#20c0ff", "ha_contraste": 0.7,
     "oiii_pur": 0.5, "force_gaz": 0.7, "ha_lum": 1.3, "oiii_lum": 0.8},
    {"base": "gaz", "registre": "fantaisie", "palette": "cuivre_bleu", "temperature": 0.2, "ombres": 0.5},
    {"base": "gaz", "registre": "fantaisie", "palette": "hoo", "proteger_fond": False, "noirs": 0.02},
    {"base": "degrade", "c1": "#2040ff", "c2": "#ffa040", "force_degrade": 0.8, "etendue": 0.6, "vibrance": 0.3},
    {"base": "degrade", "c1": "#b0306e", "c2": "#ffc4e4", "force_degrade": 1.3, "etendue": 1.0},
]
(tmp / "run2.mjs").write_text("""
import { composeLive, toFloat } from "./tune.mjs";
import { readFileSync } from "fs";
const job = JSON.parse(readFileSync(process.argv[2], "utf8"));
const f16 = (a) => Float32Array.from(a, v => v / 65535);
const src = { w: job.w, h: job.h, sky: job.sky, X: toFloat(new Uint8ClampedArray(job.rgba)), stars: new Uint8ClampedArray(job.stars),
  vert: job.vert, gaz: { ...job.gz, ha: f16(job.ha), oiii: f16(job.oiii) }, degrade: { ...job.gs, ls: f16(job.ls) } };
const res = job.cas.map(prm => { const out = new Uint8ClampedArray(job.rgba.length); composeLive(prm, src, out, false); return Array.from(out); });
process.stdout.write(JSON.stringify(res));
""")
from app.steps import STEP_MAP  # noqa: E402
P8 = STEP_MAP["P8"]          # réglages complets (valeurs par défaut comprises), comme l'interface les envoie
stars_rgba = np.concatenate([np.moveaxis(st8, 0, 2), np.full((H, W, 1), 255, np.uint8)], 2).ravel().tolist()
(tmp / "job2.json").write_text(json.dumps({"rgba": rgba, "w": W, "h": H, "sky": sky, "stars": stars_rgba, "vert": vert,
                                            "gz": gz, "gs": gs_, "ha": Ha16.ravel().tolist(), "oiii": O16.ravel().tolist(),
                                            "ls": ls16.ravel().tolist(), "cas": [P8.clean(c) for c in CAS2]}))
js2 = json.loads(subprocess.run(["node", str(tmp / "run2.mjs"), str(tmp / "job2.json")], capture_output=True, text=True,
                                check=True).stdout)
for prm, out in zip(CAS2, js2):
    full = P8.clean(prm)
    y = color_ops.compose(x, full, sky, (Haf, Of, gz), (lsf, gs_))
    s = color_ops.star_colors(stf, full["K"], vert if full["vert"] else 1.0)
    py = 1 - (1 - np.clip(y, 0, 1)) * (1 - s)
    j = np.moveaxis(np.array(out, np.uint8).reshape(H, W, 4)[..., :3], 2, 0).astype(int)
    p8 = np.round(np.clip(py, 0, 1) * 255).astype(int)
    diff = np.abs(j - p8)
    assert diff.max() <= 2, f"composition : aperçu ≠ pleine résolution pour {prm} : écart max {diff.max()} (moyen {diff.mean():.2f})"
    print(f"  ok  composition {json.dumps(prm, ensure_ascii=False)} : écart max {diff.max()}")

# sens des curseurs de la base
g = lambda p: color_ops.compose(x, P8.clean(p), sky, (Haf, Of, gz), (lsf, gs_))
f1, f2 = g({"base": "gaz", "oiii_gain": 1.2}), g({"base": "gaz", "oiii_gain": 2.6})
assert f2[2].mean() > f1[2].mean() and abs(f2[0].mean() - f1[0].mean()) < 0.2 * (f2[2].mean() - f1[2].mean()) + 1e-4, \
    "gain de l'OIII : plus de bleu-vert sans toucher au rouge"
assert f1[0][rouge].mean() > 1.5 * f1[2][rouge].mean(), "rendu fidèle : l'hydrogène reste rouge"
s1, s2 = color_ops.star_colors(stf, 1.0), color_ops.star_colors(stf, 2.5)
m = stf.max(0) > 0.1
assert (s2.max(0) - s2.min(0))[m].mean() > 1.2 * (s1.max(0) - s1.min(0))[m].mean(), "renfort K : étoiles plus colorées"
print("  ok  gain de l'OIII, rendu fidèle et renfort des étoiles agissent dans le bon sens")
print("OK")
