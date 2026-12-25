"""Reprise des projets et presets faits avant l'étape Couleurs unique (P8, décembre 2026).

Les anciennes étapes P7BIS (couleur des étoiles), P8B (couleurs par gaz), P8 (compléments et fantaisies) et P8F
(réglage fin) sont converties en un seul jeu de réglages de la nouvelle étape P8. Un projet dont ces étapes étaient
validées voit la nouvelle étape « à refaire » avec les réglages convertis (le rendu peut différer un peu : la
saturation de Siril et le contraste local de P8 sont remplacés par leurs équivalents du réglage fin), et un message le
dit sur la page de l'étape. L'aplanissement du fond, qui était une option de l'ancienne P8, est passé à l'étape P6N.
"""

ANCIENNES = ("P7BIS", "P8B", "P8", "P8F")
NOUVELLES_CLES = {"base", "force_gaz", "force_degrade", "force_base", "K"}
FIN = ("temperature", "teinte", "rotation", "saturation", "sat_rouge", "sat_bleu", "vibrance", "luminosite", "ombres",
       "hautes_lumieres", "clarte", "noirs", "proteger_fond")
GAZ = ("registre", "palette", "c_ha", "c_oiii", "ha_lum", "ha_contraste", "ha_debruit", "oiii_pur", "oiii_debruit",
       "oiii_gain", "oiii_lum")
TEINTES = {"rose": ("#b0306e", "#ffc4e4"), "rouge": ("#a01c1c", "#ff9a78"), "emeraude": ("#0f7a6a", "#a8f5e2")}


def est_ancien_p8(prm):
    """Réglages de l'ancienne étape P8 (« methode ») et non de la nouvelle (« base »)."""
    return isinstance(prm, dict) and "methode" in prm and not (NOUVELLES_CLES & set(prm))


def convertir(r7bis=None, r8b=None, r8=None, r8f=None):
    """Réglages des anciennes étapes (dict, ou None si l'étape n'était pas faite / passée) -> (réglages P8, remarques)."""
    out, rem = {}, []
    if r8b:
        reg = r8b.get("registre") or ("fantaisie" if any(k in r8b for k in ("palette", "c_ha", "c_oiii")) else "fidele")
        out.update({k: r8b[k] for k in GAZ if k in r8b}, base="gaz", registre=reg)
        if "force" in r8b:
            out["force_gaz"] = r8b["force"]
    m = (r8 or {}).get("methode")
    if m and m != "aucune":
        if m == "satu":
            out["saturation"] = round(float(r8.get("satu", 0.3)), 2)
            rem.append("saturation de Siril remplacée par le curseur « Saturation » du réglage fin")
        elif m in ("objet", "dore", "froid", "hii"):
            out.update(base=m, force_base=r8.get("force", 0.5), lissage=r8.get("lissage", 6))
            if m == "hii":
                out["seuil"] = r8.get("seuil", 2.5)
            if r8b:
                rem.append("couleurs par gaz et base calculée ne se cumulent plus : la base calculée est gardée")
        elif m in TEINTES or m == "degrade":
            c1, c2 = (r8.get("c1", "#3a5fd0"), r8.get("c2", "#ffb070")) if m == "degrade" else TEINTES[m]
            out.update(base="degrade", c1=c1, c2=c2, teinte_pretes="perso" if m == "degrade" else m,
                       force_degrade=r8.get("force", 0.5), etendue=r8.get("etendue", 1.0))
            if r8b:
                rem.append("couleurs par gaz et dégradé ne se cumulent plus : le dégradé est gardé")
        elif m in ("hoo", "cuivre_bleu"):
            out.update(base="gaz", registre="fantaisie", palette=m, force_gaz=min(float(r8.get("force", 1.0)), 1.0))
            rem.append(f"palette {m} sur l'image entière remplacée par la même palette en couleurs par gaz")
    if r8 and r8.get("contraste"):
        out["clarte"] = round(min(float(r8.get("c_force", 0.6)), 1.0), 2)
        rem.append("contraste local de l'ancienne P8 remplacé par le curseur « Contraste local » du réglage fin")
    if r8 and r8.get("aplanir"):
        rem.append("l'aplanissement du fond est maintenant à l'étape P6N : à y refaire si tu en as besoin")
    for k in FIN:
        if r8f and k in r8f:
            if k == "saturation" and "saturation" in out:
                out[k] = round(float(out[k]) + float(r8f[k]), 2)
            elif k == "clarte" and "clarte" in out:
                out[k] = round(min(float(out[k]) + float(r8f[k]), 1.0), 2)
            else:
                out[k] = r8f[k]
    if r7bis:
        out["K"], out["vert"] = r7bis.get("K", 1.8), bool(r7bis.get("vert", True))
    else:
        out["K"], out["vert"] = 1.0, False
    out.setdefault("base", "naturel")
    return out, rem


def _params(st):
    return st.get("params") if st and st.get("status") in ("done", "stale") else None


def migrer_projet(state):
    """Convertit un project.json d'avant l'étape unique, en place. Renvoie True si quelque chose a changé."""
    steps = state.get("steps", {})
    p8 = steps.get("P8") or {}
    ancien_p8 = bool(p8.get("params")) and est_ancien_p8(p8["params"])
    ancien_p8 = ancien_p8 or any(v.get("params") and est_ancien_p8(v["params"]) for v in p8.get("variants", []))
    if not (ancien_p8 or any(s in steps for s in ("P7BIS", "P8B", "P8F"))):
        return False
    faites = [s for s in ANCIENNES if (steps.get(s) or {}).get("status") in ("done", "stale")]
    r8 = _params(p8) if ancien_p8 else None
    prm, rem = convertir(_params(steps.get("P7BIS")), _params(steps.get("P8B")), r8, _params(steps.get("P8F")))
    for s in ("P7BIS", "P8B", "P8F"):
        steps.pop(s, None)
    files = state.get("files", {})
    for k in ("bicolore", "G_fin", "G_final", "stars_couleur"):
        files.pop(k, None)
    if faites:
        msg = ("Projet repris de l'ancienne version : les étapes de couleur (" + ", ".join(faites) + ") sont réunies dans "
               "celle-ci. Leurs réglages ont été convertis ; vérifie l'aperçu puis applique en pleine résolution.")
        if rem:
            msg += " Remarques : " + " ; ".join(rem) + "."
        steps["P8"] = {"status": "stale", "runs": p8.get("runs", 0), "variants": [], "params": prm, "migration": msg}
        order_after = ("P9", "P10", "P11", "P12", "P13")
        for s in order_after:
            if (steps.get(s) or {}).get("status") == "done":
                steps[s]["status"] = "stale"
    else:
        steps["P8"] = {"status": "todo", "runs": p8.get("runs", 0), "variants": []}
    return True


def migrer_preset(data):
    """Convertit les étapes de couleur d'un preset ({sid: [réglages] | "passer"}), en place."""
    st = data.get("steps", {})
    p8 = st.get("P8")
    ancien_p8 = isinstance(p8, list) and p8 and est_ancien_p8(p8[0])
    if not (ancien_p8 or any(s in st for s in ("P7BIS", "P8B", "P8F"))):
        return data

    def un(sid):
        v = st.get(sid)
        return v[0] if isinstance(v, list) and v else None
    prm, _ = convertir(un("P7BIS"), un("P8B"), un("P8") if ancien_p8 else None, un("P8F"))
    for s in ("P7BIS", "P8B", "P8F"):
        st.pop(s, None)
    st["P8"] = [prm]
    return data
