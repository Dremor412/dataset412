"""Photographie et comparaison de grilles (lecture seule).

Verdicts :
  IDENTIQUE          aucun temps n'a bougé (±1 ms)
  DECALAGE CONSTANT  tous les temps ont bougé de la même quantité : donne la
                     correction en ms (cas du décodeur MP3/AAC)
  DOWNBEAT DEPLACE   mêmes temps, numérotation des mesures différente
  GRILLE DEFORMEE    écart qui varie au fil du morceau (étirement, dérive)
  GRILLE RECALCULEE  nombre de temps différent : Rekordbox a ré-analysé

Étalonnage du décalage MP3 (une fois pour toutes) :
  1. choisir un MP3 jamais retouché à la main ;
  2. le convertir en WAV (rbt convertir --forcer mp3 ... en répétition, ou
     ffmpeg), importer ce WAV dans Rekordbox comme NOUVEAU morceau,
     laisser l'analyser ;
  3. photographier les deux grilles et comparer : le DECALAGE CONSTANT
     obtenu est la correction à appliquer à toutes les sources MP3.
"""

import statistics

from . import anlz, fsutil


def snapshot(anlz_path):
    a = anlz.AnlzFile.load(anlz_path)
    grid = a.get_beatgrid() or []
    return {"source": anlz_path, "ppth": a.get_path(), "tags": a.tag_names(),
            "grille": [list(g) for g in grid], "cues": a.get_cues()}


def save_snapshot(anlz_path, out):
    snap = snapshot(anlz_path)
    fsutil.atomic_write_json(out, snap)
    return snap


def compare(before, after, tol_ms=1.0):
    g1 = before.get("grille") if isinstance(before, dict) else before
    g2 = after.get("grille") if isinstance(after, dict) else after
    if not g1 or not g2:
        return {"verdict": "INCOMPARABLE", "detail": "grille absente"}
    if len(g1) != len(g2):
        return {"verdict": "GRILLE RECALCULEE", "detail": "%d temps avant, %d après" % (len(g1), len(g2)),
                "avant": len(g1), "apres": len(g2)}
    diffs = [b[2] - a[2] for a, b in zip(g1, g2)]
    mean = statistics.mean(diffs)
    sd = statistics.pstdev(diffs)
    beats_same = all(a[0] == b[0] for a, b in zip(g1, g2))
    tempo_same = all(a[1] == b[1] for a, b in zip(g1, g2))
    drift = diffs[-1] - diffs[0]
    res = {"ecart_moyen_ms": round(mean, 2), "ecart_type_ms": round(sd, 3), "derive_ms": drift,
           "n": len(g1), "tempos_identiques": tempo_same}
    if sd > 0.6 or abs(drift) > 2:
        res.update(verdict="GRILLE DEFORMEE",
                   detail="l'écart varie de %d à %d ms" % (min(diffs), max(diffs)))
    elif not beats_same:
        res.update(verdict="DOWNBEAT DEPLACE", detail="numérotation des temps différente")
    elif abs(mean) <= tol_ms:
        res.update(verdict="IDENTIQUE", detail="aucun temps déplacé")
    else:
        res.update(verdict="DECALAGE CONSTANT", correction_ms=int(round(-mean)),
                   detail="tous les temps décalés de %.1f ms : correction %+d ms" % (mean, int(round(-mean))))
    return res
