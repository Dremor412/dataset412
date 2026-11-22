"""Plan de conversion vers un format lu par toutes les platines.

Profils :
  universel (défaut)  WAV PCM classique (jamais EXTENSIBLE), 16 ou 24 bits
                      selon la source, 44,1/48 kHz conservés ; 88,2 -> 44,1
                      et 96 -> 48 kHz. Lu par tous les CDJ/XDJ depuis 2009.
  legacy              WAV 16 bits 44,1 kHz forcé.
  aiff                même chose en AIFF (tags mieux affichés sur CDJ).
  archive             FLAC (stockage, pas pour la clé de mix).

Actions par morceau :
  entete      WAV PCM en en-tête EXTENSIBLE : seul l'en-tête est réécrit,
              les échantillons sont identiques octet pour octet. Niveau 0.
  convertir   source sans perte (FLAC, ALAC, AIFF, WAV flottant/32 bits,
              hi-res) : aucun décalage possible.
  convertir_compresse  MP3/AAC forcés : décalage du décodeur possible,
              bloqué tant que l'étalonnage n'est pas fait.
"""

import os

from . import audiofile, fsutil, plan, rbdb

PROFILES = {
    "universel": {"format": "wav", "bits": "auto", "rate": "auto"},
    "legacy": {"format": "wav", "bits": 16, "rate": 44100},
    "aiff": {"format": "aiff", "bits": "auto", "rate": "auto"},
    "archive": {"format": "flac", "bits": "auto", "rate": "keep"},
}
DOWN = {88200: 44100, 176400: 44100, 96000: 48000, 192000: 48000, 32000: 44100, 22050: 44100}
LOSSY = ("mp3", "aac")


def target_params(info, profile):
    p = PROFILES[profile]
    src_bits = info.get("bit_depth") or 16
    lossy = info.get("codec") in LOSSY
    if p["bits"] == "auto":
        bits = 16 if (lossy or src_bits <= 16) else 24
    else:
        bits = p["bits"]
    rate = info.get("sample_rate")
    if p["rate"] == "auto":
        rate = DOWN.get(rate, rate)
    elif p["rate"] != "keep":
        rate = p["rate"]
    return p["format"], bits, rate


def plan_item(t, profile, force_exts=(), cfg=None, learned_types=None, calibration=False):
    path = t["path"]
    el = {"cle": t["id"], "titre": t["title"], "artiste": t["artist"], "source": path,
          "n_cues": len(t.get("cues") or []), "choix": False, "statut": "propose", "alertes": []}
    if not path or not os.path.isfile(path):
        el.update(action="ignorer", statut="manquant", raison="fichier introuvable (relocaliser d'abord)")
        return el
    info = audiofile.probe(path)
    level, reasons = audiofile.cdj_compat(info)
    el["avant"] = {"format": info.get("format"), "codec": info.get("codec"), "bits": info.get("bit_depth"),
                   "frequence": info.get("sample_rate"), "extensible": info.get("extensible"),
                   "duree": info.get("duration"), "cdj": level, "raisons": reasons}
    ext = os.path.splitext(path)[1].lower()
    forced = ext.lstrip(".") in force_exts
    if level == "universel" and not forced:
        el.update(action="ignorer", statut="deja_compatible", raison="déjà lisible partout")
        return el
    fmt, bits, rate = target_params(info, profile)
    new_ext = {"wav": ".wav", "aiff": ".aiff", "flac": ".flac"}[fmt]
    stem = os.path.splitext(os.path.basename(path))[0]
    safe = fsutil.exfat_safe_name(stem)
    if safe != stem:
        el["alertes"].append("nom avec caractères interdits sur exFAT : renommé en « %s »" % safe)
    dst = os.path.join(os.path.dirname(path), safe + new_ext)
    el.update(cible=dst, apres={"format": fmt, "bits": bits, "frequence": rate})
    ftype, how = rbdb.filetype_for(new_ext, learned_types)
    el["filetype"] = ftype
    if "non confirmée" in how:
        el["alertes"].append("code FileType %s non confirmé par la base (aucun %s existant)" % (ftype, new_ext))
    if os.path.exists(dst) and os.path.abspath(dst) != os.path.abspath(path):
        el.update(action="ignorer", statut="conflit", raison="la cible existe déjà : %s" % dst)
        return el
    if fmt == "wav" and info.get("format") == "wav" and info.get("codec") == "pcm" and \
            info.get("extensible") and (info.get("valid_bits") or bits) == info.get("bit_depth") and \
            info.get("bit_depth") in (16, 24) and info.get("sample_rate") == rate:
        el.update(action="entete", niveau=0, risque_grille="aucun : échantillons identiques")
        el["choix"] = True
        return el
    if info.get("codec") in LOSSY:
        el.update(action="convertir_compresse", niveau=2,
                  risque_grille="décalage constant possible (décodeur MP3/AAC) : étalonnage requis")
        dec = ((cfg or {}).get("decalage_mesure") or {}).get(info.get("codec"))
        el["etalonne"] = bool(dec)
        if not dec and calibration:
            el["alertes"].append("mode étalonnage : convertir, puis comparer les grilles avant/après")
        elif not dec:
            el["statut"] = "bloque"
            el["alertes"].append("étalonnage du décalage %s non fait (voir « grille etalonner »)"
                                 % info.get("codec"))
        return el
    el.update(action="convertir", niveau=2, risque_grille="aucun (source sans perte)")
    if rate != info.get("sample_rate"):
        el["alertes"].append("rééchantillonnage %d -> %d Hz (le timing en ms est conservé)"
                             % (info.get("sample_rate"), rate))
    el["choix"] = not any("rééchantillonnage" in a for a in el["alertes"])
    return el


def build_plan(lib, profile="universel", force_exts=(), cfg=None, calibration=False):
    """calibration=True : MP3/AAC non bloqués, pour le test d'étalonnage
    (10 morceaux au plus)."""
    if calibration and len(lib["tracks"]) > 10:
        raise ValueError("mode étalonnage : 10 morceaux au plus (--seulement)")
    learned = lib.get("filetype_map") or {}
    elements = [plan_item(t, profile, force_exts, cfg, learned, calibration) for t in lib["tracks"]]
    keep = [e for e in elements if e["action"] != "ignorer" or e["statut"] in ("conflit",)]
    counts = {}
    for e in elements:
        counts[e.get("statut") if e["action"] == "ignorer" else e["action"]] = \
            counts.get(e.get("statut") if e["action"] == "ignorer" else e["action"], 0) + 1
    resume = {"analyses": len(elements), "compteurs": counts,
              "entetes_seuls": counts.get("entete", 0),
              "manquants": counts.get("manquant", 0)}
    return plan.new("conversion", keep, {"profil": profile, "forcer": list(force_exts), "etalonnage": calibration}, resume,
                    lib.get("source"))
