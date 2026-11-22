"""Détection de doublons avec pourcentage de doute. Rien n'est supprimé.

Niveau 1 (métadonnées) : artistes normalisés + titre de base identiques.
Niveau 2 (fichier)     : durée, taille, empreinte rapide.
Niveau 3 (acoustique)  : Chromaprint sur 60 s, seulement pour les paires
                         encore ambiguës (fpcalc requis).

Règle absolue : jetons de version différents => jamais un doublon.

Le plan propose un « gagnant » (meilleure qualité, puis le plus riche en
cues/playlists) et ne coche rien par défaut. À l'exécution : les entrées de
playlist du perdant passent au gagnant à la même position, puis le fichier
perdant va en quarantaine. La ligne du perdant reste dans Rekordbox
(affichée comme manquante) : à retirer à la main, en connaissance de cause.
"""

import os
import subprocess

from . import compat, fsutil, plan, titles

QUALITY = {"wav": 5, "aiff": 5, "flac": 5, "alac": 5, "m4a": 2, "aac": 2, "mp3": 1}


def _ext(t):
    return os.path.splitext(t.get("path") or "")[1].lower().lstrip(".")


def quality(t):
    q = QUALITY.get(_ext(t), 0) * 1000
    q += min(t.get("bitrate") or 0, 999)
    return q


def richness(t):
    return len(t.get("cues") or []) * 3 + len(t.get("playlists") or []) * 2 + len(t.get("mytags") or [])


def pair_doubt(a, b, fp=None):
    """Pourcentage de confiance que a et b sont le même enregistrement,
    avec la liste des indices. 0 si les versions diffèrent."""
    ba, va = titles.normalize_title(a["title"])
    bb, vb = titles.normalize_title(b["title"])
    if va != vb:
        return 0, ["versions différentes : %s / %s" % (va or "originale", vb or "originale")]
    reasons = []
    sim_t = titles.similarity(ba, bb)
    aa, ab = titles.normalize_artist(a["artist"]), titles.normalize_artist(b["artist"])
    sim_a = 1.0 if aa == ab else (0.7 if set(aa) & set(ab) else
                                  titles.similarity(" ".join(aa), " ".join(ab)))
    if not a["artist"] or not b["artist"]:
        sim_a = 0.5
        reasons.append("artiste absent d'un côté")
    score = 60 * sim_t + 20 * sim_a
    reasons.append("titre %.0f %%, artiste %.0f %%" % (100 * sim_t, 100 * sim_a))
    la, lb = a.get("length"), b.get("length")
    if la and lb:
        d = abs(la - lb)
        if d <= 1:
            score += 20
            reasons.append("même durée")
        elif d <= 4:
            score += 8
            reasons.append("durées proches (%d s d'écart)" % d)
        else:
            score -= 30
            reasons.append("durées différentes (%d s d'écart)" % d)
    if a.get("size") and a.get("size") == b.get("size"):
        score = max(score, 97)
        reasons.append("même taille à l'octet")
    if fp is not None:
        if fp >= 0.85:
            score = max(score, 95)
            reasons.append("empreinte acoustique identique (%.0f %%)" % (100 * fp))
        elif fp < 0.5:
            score = min(score, 40)
            reasons.append("empreinte acoustique différente (%.0f %%)" % (100 * fp))
    return int(max(0, min(100, round(score)))), reasons


def chromaprint(path, seconds=60):
    exe = compat.fpcalc_path()
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "-raw", "-length", str(seconds), path], capture_output=True,
                             text=True, timeout=60).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        if line.startswith("FINGERPRINT="):
            return [int(x) for x in line.split("=", 1)[1].split(",") if x]
    return None


def fp_similarity(f1, f2, max_shift=40):
    """Similarité de deux empreintes brutes (1 - taux d'erreur binaire), avec
    recherche du meilleur alignement."""
    if not f1 or not f2:
        return None
    best = 0.0
    for shift in range(-max_shift, max_shift + 1):
        pairs = [(f1[i], f2[i + shift]) for i in range(len(f1)) if 0 <= i + shift < len(f2)]
        if len(pairs) < 50:
            continue
        bits = sum(bin((x ^ y) & 0xFFFFFFFF).count("1") for x, y in pairs)
        best = max(best, 1 - bits / (32.0 * len(pairs)))
    return best


def find_groups(lib, acoustic=False, min_score=50):
    tracks = [t for t in lib["tracks"] if t.get("title") or t.get("path")]
    buckets = {}
    for t in tracks:
        base, _v = titles.normalize_title(t["title"] or os.path.splitext(os.path.basename(t["path"]))[0])
        key = base[:12]
        if key:
            buckets.setdefault(key, []).append(t)
    pairs = []
    for group in buckets.values():
        if len(group) < 2 or len(group) > 60:
            continue
        for i in range(len(group)):
            for j in range(i + 1, len(group)):
                a, b = group[i], group[j]
                s, why = pair_doubt(a, b)
                if s >= min_score:
                    pairs.append([a, b, s, why])
    if acoustic and compat.fpcalc_path():
        cache = {}
        for p in pairs:
            if 50 <= p[2] < 90 and all(os.path.isfile(x["path"]) for x in p[:2]):
                fps = [cache.setdefault(x["path"], chromaprint(x["path"])) for x in p[:2]]
                sim = fp_similarity(*fps)
                p[2], p[3] = pair_doubt(p[0], p[1], sim)
    # Regroupement transitif (union-find) des paires retenues
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for a, b, s, _ in pairs:
        if s >= min_score:
            parent[find(a["id"])] = find(b["id"])
    clusters = {}
    by_id = {t["id"]: t for t in tracks}
    for a, b, s, why in pairs:
        if s >= min_score:
            clusters.setdefault(find(a["id"]), {"ids": set(), "pairs": []})
            c = clusters[find(a["id"])]
            c["ids"].update([a["id"], b["id"]])
            c["pairs"].append({"a": a["id"], "b": b["id"], "confiance": s, "raisons": why})
    out = []
    for c in clusters.values():
        members = [by_id[i] for i in c["ids"]]
        members.sort(key=lambda t: (-quality(t), -richness(t), t.get("added") or ""))
        out.append((members, c["pairs"]))
    return out


def build_plan(lib, acoustic=False, min_score=50):
    elements = []
    for members, pairs in find_groups(lib, acoustic, min_score):
        winner = members[0]
        conf = min(p["confiance"] for p in pairs)
        def desc(t):
            return {"id": t["id"], "titre": t["title"], "artiste": t["artist"], "chemin": t["path"],
                    "format": _ext(t), "debit": t.get("bitrate"), "duree": t.get("length"),
                    "taille": t.get("size"), "cues": len(t.get("cues") or []),
                    "playlists": len(t.get("playlists") or []), "present": os.path.isfile(t["path"] or "")}
        why = []
        if quality(winner) > quality(members[1]):
            why.append("meilleure qualité (%s)" % _ext(winner))
        if richness(winner) > richness(members[1]):
            why.append("plus de cues/playlists")
        if richness(members[1]) > richness(winner):
            why.append("ATTENTION : le perdant a plus de cues — à fusionner à la main")
        elements.append({
            "cle": "+".join(sorted(t["id"] for t in members)), "action": "fusionner",
            "gagnant": desc(winner), "perdants": [desc(t) for t in members[1:]],
            "confiance": conf, "paires": pairs, "raisons_gagnant": why or ["premier par défaut"],
            "choix": False, "statut": "propose",
            "niveau_doute": "faible" if conf >= 90 else ("moyen" if conf >= 70 else "fort"),
        })
    elements.sort(key=lambda e: -e["confiance"])
    resume = {"groupes": len(elements), "morceaux_concernes": sum(1 + len(e["perdants"]) for e in elements),
              "doute_faible": sum(1 for e in elements if e["niveau_doute"] == "faible"),
              "doute_moyen": sum(1 for e in elements if e["niveau_doute"] == "moyen"),
              "doute_fort": sum(1 for e in elements if e["niveau_doute"] == "fort"),
              "acoustique": bool(acoustic and compat.fpcalc_path())}
    return plan.new("doublons", elements, {"score_min": min_score, "acoustique": acoustic}, resume,
                    lib.get("source"))


def exact_copies(lib):
    """Fichiers identiques à l'octet près importés deux fois (empreinte)."""
    by_size = {}
    for t in lib["tracks"]:
        if t.get("size") and os.path.isfile(t.get("path") or ""):
            by_size.setdefault(t["size"], []).append(t)
    out = []
    for group in by_size.values():
        if len(group) > 1:
            fps = {}
            for t in group:
                fps.setdefault(fsutil.quick_fingerprint(t["path"]), []).append(t)
            out.extend(g for g in fps.values() if len(g) > 1)
    return out
