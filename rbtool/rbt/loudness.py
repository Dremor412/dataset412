"""Plan de normalisation du niveau sonore (EBU R128).

- gain pur (volume=XdB), jamais loudnorm ni limiteur ;
- jamais d'écrêtage : un gain positif est plafonné par la réserve de crête
  vraie (plafond_dbtp − crête mesurée). Si la cible demande plus, le
  morceau est « bloqué », jamais limité ;
- un morceau qui devait monter ne descend jamais ;
- rien sous 0,5 dB (inaudible) ;
- cible « auto » = médiane de la collection ;
- seules les sources sans perte sont modifiables (ré-encoder un MP3 ajoute
  une perte et décale le timing) : convertir d'abord.

Un gain ne change pas la durée : cues, grille et BPM restent justes. La
forme d'onde stockée par Rekordbox ne reflète plus l'amplitude (cosmétique).
"""

import os
import statistics

from . import audioproc, config, fsutil, plan

MIN_GAIN = 0.5


def cache_file():
    return os.path.join(config.data_dir(), "cache", "loudness.json")


def measure_all(tracks, limit=None, progress=None):
    cache = fsutil.read_json(cache_file(), {}) or {}
    out = {}
    n = 0
    for t in tracks:
        p = t["path"]
        if not p or not os.path.isfile(p):
            continue
        key = "%s|%d" % (p, os.path.getsize(p))
        if key in cache:
            out[t["id"]] = cache[key]
            continue
        if limit is not None and n >= limit:
            continue
        try:
            out[t["id"]] = cache[key] = audioproc.measure_loudness(p)
        except audioproc.AudioError as e:
            out[t["id"]] = {"erreur": str(e)}
        n += 1
        if progress:
            progress(n, t)
        if n % 20 == 0:
            fsutil.atomic_write_json(cache_file(), cache)
    fsutil.atomic_write_json(cache_file(), cache)
    return out


def compute_gain(lufs, peak, target, ceiling=-1.0):
    """Renvoie (gain_db, statut, explication)."""
    if lufs is None or lufs == float("-inf"):
        return 0.0, "ignore", "silence ou mesure impossible"
    wanted = target - lufs
    if abs(wanted) < MIN_GAIN:
        return 0.0, "ok", "déjà à la cible (écart %.1f dB)" % wanted
    if wanted < 0:
        return round(wanted, 2), "baisser", "baisse de %.1f dB" % -wanted
    room = ceiling - (peak if peak is not None else 0.0)
    if room <= 0:
        return 0.0, "bloque", "aucune réserve de crête (crête %.1f dBTP)" % peak
    import math
    gain = math.floor(min(wanted, room) * 100) / 100.0  # arrondi vers le bas : jamais au-delà de la réserve
    if gain < MIN_GAIN:
        return 0.0, "bloque", "réserve de crête de %.1f dB seulement" % room
    if gain < wanted - 0.05:
        return gain, "partiel", "monté de %.1f dB sur %.1f voulus (crête)" % (gain, wanted)
    return gain, "monter", "montée de %.1f dB" % gain


def build_plan(lib, target="auto", ceiling=-1.0, limit=None, progress=None):
    tracks = [t for t in lib["tracks"] if t.get("path")]
    meas = measure_all(tracks, limit, progress)
    vals = [m["lufs"] for m in meas.values() if isinstance(m.get("lufs"), float) and m["lufs"] > -70]
    if target == "auto":
        if not vals:
            raise RuntimeError("aucune mesure exploitable")
        tgt = round(statistics.median(vals), 1)
    else:
        tgt = float(target)
    elements = []
    for t in tracks:
        m = meas.get(t["id"])
        if not m or "erreur" in m:
            continue
        gain, status, why = compute_gain(m["lufs"], m.get("peak_dbtp"), tgt, ceiling)
        ext = os.path.splitext(t["path"])[1].lower()
        modifiable = ext in (".wav", ".aif", ".aiff", ".flac")
        el = {"cle": t["id"], "titre": t["title"], "artiste": t["artist"], "chemin": t["path"],
              "lufs": m["lufs"], "crete_dbtp": m.get("peak_dbtp"), "lra": m.get("lra"),
              "gain_db": gain, "action": "gain" if gain else "aucune", "etat": status,
              "explication": why, "choix": bool(gain) and modifiable, "statut": "propose"}
        if gain and not modifiable:
            el["statut"] = "bloque"
            el["explication"] += " — source compressée : convertir d'abord"
        if gain or status == "bloque":
            elements.append(el)
    resume = {"mesures": len(meas), "cible_lufs": tgt, "plafond_dbtp": ceiling,
              "a_monter": sum(1 for e in elements if e["gain_db"] > 0),
              "a_baisser": sum(1 for e in elements if e["gain_db"] < 0),
              "bloques": sum(1 for e in elements if e["etat"] == "bloque" or e["statut"] == "bloque"),
              "partiels": sum(1 for e in elements if e["etat"] == "partiel"),
              "dispersion_lu": round(statistics.pstdev(vals), 1) if len(vals) > 1 else None,
              "non_mesures": len(tracks) - len(meas)}
    return plan.new("loudness", elements, {"cible": target, "plafond_dbtp": ceiling}, resume,
                    lib.get("source"))
