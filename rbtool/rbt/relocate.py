"""Relocalisation des morceaux perdus — plan, lecture seule.

Mieux que l'outil de Rekordbox sur quatre points :
  1. l'index est construit une fois (aucun fichier ouvert) et mis en cache ;
  2. la taille en octets et l'empreinte des fiches reconnaissent un fichier
     entièrement renommé ;
  3. une règle de chemin est déduite : si 3000 morceaux ont bougé ensemble
     (/Volumes/ANCIENNE/Musique -> /Volumes/MUSIQUE/Musique), c'est une
     règle, pas 3000 problèmes ;
  4. le remplacement est contrôlé : un fichier retrouvé sous un autre format
     (.mp3 devenu .wav) est comparé à la fiche du morceau (durée, codec)
     et le plan dit si cues et grille restent justes, s'il faut vérifier un
     décalage, ou s'il faut une nouvelle analyse.

Garder le même ContentID préserve cues, playlists, My Tags, historique.
"""

import os

from . import fiches, fsutil, plan, titles
from .index import FileIndex

AUTO_THRESHOLD = 90


def _split_parts(p):
    return [x for x in fsutil.norm_path(p).split("/") if x]


def infer_rule(old, new):
    """Plus longue fin commune de deux chemins -> (préfixe ancien, préfixe nouveau)."""
    a, b = _split_parts(os.path.dirname(old)), _split_parts(os.path.dirname(new))
    raw_a = [x for x in os.path.dirname(old).replace("\\", "/").split("/") if x]
    raw_b = [x for x in os.path.dirname(new).replace("\\", "/").split("/") if x]
    k = 0
    while k < min(len(a), len(b)) and a[-1 - k] == b[-1 - k]:
        k += 1
    pa = "/" + "/".join(raw_a[:len(raw_a) - k])
    pb = "/" + "/".join(raw_b[:len(raw_b) - k])
    if pa == pb:
        return None
    return pa.rstrip("/") or "/", pb.rstrip("/") or "/"


def apply_rule(path, rule):
    pa, pb = rule
    np_, npa = fsutil.norm_path(path), fsutil.norm_path(pa)
    if np_.startswith(npa + "/"):
        return pb + path[len(pa):]
    return None


def score_candidate(t, e, fiche):
    """Renvoie (score 0-100, raisons)."""
    reasons, score = [], 0
    fname = os.path.basename(t["path"] or "")
    stem_old = " ".join(titles.tokens(os.path.splitext(fname)[0]))
    ext_old = os.path.splitext(fname)[1].lower()
    same_name = fsutil.norm_path(e["name"]).lower() == fsutil.norm_path(fname).lower()
    size_known = (fiche or {}).get("fichier", {}).get("taille") or t.get("size")
    if same_name:
        score += 55
        reasons.append("même nom de fichier")
    elif e["stem"] == stem_old and stem_old:
        score += 40
        reasons.append("même nom, extension %s -> %s (converti ?)" % (ext_old, e["ext"]))
    else:
        b1, _ = titles.normalize_title(os.path.splitext(fname)[0])
        b2, _ = titles.normalize_title(os.path.splitext(e["name"])[0])
        sim = titles.similarity(b1, b2)
        tt = " ".join(titles.tokens("%s %s" % (t.get("artist", ""), t.get("title", ""))))
        sim2 = titles.similarity(tt, e["stem"])
        s = max(sim, sim2)
        if s >= 0.6:
            score += int(35 * s)
            reasons.append("nom proche (%.0f %%)" % (100 * s))
    if size_known and e["size"] == size_known:
        score += 40
        reasons.append("même taille à l'octet")
    elif size_known and e["ext"] == ext_old and abs(e["size"] - size_known) < 0.002 * size_known:
        score += 8
        reasons.append("taille quasi identique (tags modifiés ?)")
    return min(score, 100), reasons


def find_candidates(t, idx, fiche, rules=()):
    seen, cands = set(), []
    fname = os.path.basename(t["path"] or "")
    stem = " ".join(titles.tokens(os.path.splitext(fname)[0]))
    pool = []
    pool += idx.by_name.get(fsutil.norm_path(fname).lower(), [])
    pool += idx.by_stem.get(stem, [])
    size = (fiche or {}).get("fichier", {}).get("taille") or t.get("size")
    if size:
        pool += idx.by_size.get(size, [])
    for rule in rules:
        p = apply_rule(t["path"], rule)
        if p and idx.exists(p):
            pool.append(idx.by_path[fsutil.norm_path(p)])
    if not pool:
        # dernier recours : titre/artiste contre les noms de fichiers
        want = " ".join(titles.tokens("%s %s" % (t.get("artist", ""), t.get("title", ""))))
        first = want.split()[:2]
        if first:
            pool = [e for e in idx.entries if all(w in e["stem"] for w in first)][:50]
    for e in pool:
        if e["path"] in seen:
            continue
        seen.add(e["path"])
        s, reasons = score_candidate(t, e, fiche)
        for rule in rules:
            if apply_rule(t["path"], rule) and fsutil.norm_path(apply_rule(t["path"], rule)) == fsutil.norm_path(e["path"]):
                s = min(100, s + 25)
                reasons.append("suit la règle %s -> %s" % rule)
        if s >= 30:
            cands.append({"path": e["path"], "size": e["size"], "score": s, "raisons": reasons})
    # À score égal, une seule correspondance de taille vaut mieux que plusieurs
    cands.sort(key=lambda c: -c["score"])
    if len(cands) > 1 and cands[0]["score"] == cands[1]["score"]:
        for c in cands:
            c["score"] = max(0, c["score"] - 15)
            c["raisons"].append("ambigu : plusieurs candidats équivalents")
    return cands[:5]


def build_plan(lib, roots, refresh_index=False, idx=None):
    idx = idx or FileIndex.get(roots, refresh=refresh_index)
    from .library import missing
    lost = missing(lib)
    fiche_of = {t["id"]: fiches.load(t["id"]) for t in lost}
    # Passe 1 : correspondances sûres -> règles de chemin
    first = {}
    rule_votes = {}
    for t in lost:
        c = find_candidates(t, idx, fiche_of[t["id"]])
        first[t["id"]] = c
        if c and c[0]["score"] >= AUTO_THRESHOLD:
            r = infer_rule(t["path"], c[0]["path"])
            if r:
                rule_votes[r] = rule_votes.get(r, 0) + 1
    rules = sorted([r for r, n in rule_votes.items() if n >= 3], key=lambda r: -rule_votes[r])
    # Passe 2 : avec les règles
    elements = []
    for t in lost:
        fiche = fiche_of[t["id"]]
        cands = find_candidates(t, idx, fiche, rules) if rules else first[t["id"]]
        prev = [p for p in [t["path"], t.get("org_path")] +
                [h.get("chemin") for h in (fiche or {}).get("historique", [])] if p]
        el = {"cle": t["id"], "action": "relier", "titre": t["title"], "artiste": t["artist"],
              "ancien": t["path"], "emplacements_connus": list(dict.fromkeys(prev)),
              "n_cues": len(t.get("cues") or []), "n_playlists": len(t.get("playlists") or []),
              "candidats": cands, "choix": False, "statut": "propose"}
        if not cands:
            el.update(action="introuvable", confiance=0, statut="introuvable")
        else:
            best = cands[0]
            old_ext = os.path.splitext(t["path"] or "")[1].lower()
            guess = {".mp3": "mp3", ".m4a": "aac", ".aac": "aac", ".flac": "flac", ".wav": "pcm",
                     ".aif": "pcm", ".aiff": "pcm"}.get(old_ext)
            fi = fiche or {"fichier": {"taille": t.get("size"), "codec": guess}, "rekordbox": {
                "duree_s": t.get("length"), "cues": t.get("cues"), "grille": []}}
            verdict, why, mes = fiches.compare_with_file(fi, best["path"])
            el.update(nouveau=best["path"], confiance=best["score"], raisons=best["raisons"],
                      verdict=verdict, verdict_raisons=why, mesures=mes)
            if verdict == "reanalyse":
                el["action"] = "relier_reanalyser"
            el["choix"] = best["score"] >= AUTO_THRESHOLD and verdict in ("identique", "compatible")
        elements.append(el)
    resume = {"manquants": len(lost), "retrouves": sum(1 for e in elements if e.get("nouveau")),
              "surs": sum(1 for e in elements if e["choix"]),
              "a_verifier": sum(1 for e in elements if e.get("nouveau") and not e["choix"]),
              "introuvables": sum(1 for e in elements if e["action"] == "introuvable"),
              "regles": [{"de": r[0], "vers": r[1], "morceaux": rule_votes[r]} for r in rules],
              "fichiers_indexes": len(idx.entries)}
    return plan.new("relocalisation", elements, {"racines": roots}, resume, lib.get("source"))
