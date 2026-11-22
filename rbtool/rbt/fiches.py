"""Fiches de morceau — l'équivalent des .asd d'Ableton.

Une fiche est un JSON qui photographie, pour un morceau, tout ce que
Rekordbox sait de lui et tout ce qui identifie son fichier :

  identite   ContentID, UUID, titre, artiste
  fichier    chemin, taille, empreinte rapide, durée, format, fréquence,
             profondeur, retard d'encodeur (MP3/AAC)
  rekordbox  BPM, tonalité, genre, label, note, couleur, commentaire,
             cues (base + ANLZ), grille complète (temps par temps),
             playlists avec positions, My Tags
  historique chemins précédents, empreintes précédentes

Elles vivent dans data/fiches/<ContentID>.json (et, si demandé, à côté du
fichier audio sous <nom>.rbt.json). À quoi elles servent :
  - relocaliser : un fichier retrouvé n'importe où se reconnaît à sa taille
    et à son empreinte ;
  - contrôler un remplacement : comparer la fiche d'avant et le fichier
    d'après (durée, grille) et dire si les données restent valides ;
  - survivre à Rekordbox : base corrompue, réinstallation, changement de
    version — fiches_vers_xml() reconstruit un rekordbox.xml importable avec
    cues et grille.
"""

import os
import time

from . import anlz, audiofile, config, fsutil


def fiche_path(content_id):
    return os.path.join(config.data_dir(), "fiches", "%s.json" % content_id)


def load(content_id):
    return fsutil.read_json(fiche_path(content_id))


def anlz_files(track, cfg=None):
    """Chemins des fichiers d'analyse d'un morceau (.DAT, .EXT, .2EX)."""
    rel = track.get("analysis_path")
    root = config.anlz_root(cfg or config.load())
    if not rel or not root:
        return []
    base = os.path.join(root, rel.lstrip("/"))
    stem = os.path.splitext(base)[0]
    return [p for p in (stem + ".DAT", stem + ".EXT", stem + ".2EX") if os.path.isfile(p)]


def read_grid(track, cfg=None):
    for p in anlz_files(track, cfg):
        if p.endswith(".DAT"):
            try:
                a = anlz.AnlzFile.load(p)
                return a.get_beatgrid(), a.get_cues(), a.get_path()
            except (OSError, anlz.AnlzError):
                return None, None, None
    return None, None, None


def build(track, cfg=None, with_file=True):
    old = load(track["id"]) or {}
    f = {"chemin": track["path"]}
    if with_file and track["path"] and os.path.isfile(track["path"]):
        info = audiofile.probe(track["path"])
        f.update(taille=os.path.getsize(track["path"]),
                 empreinte=fsutil.quick_fingerprint(track["path"]),
                 duree=info.get("duration"), format=info.get("format"),
                 codec=info.get("codec"), frequence=info.get("sample_rate"),
                 bits=info.get("bit_depth"), canaux=info.get("channels"),
                 retard_encodeur=info.get("encoder_delay"),
                 extensible=info.get("extensible"))
    elif old.get("fichier"):
        # Fichier absent : on garde ce qu'on savait de lui.
        prev = dict(old["fichier"])
        prev["chemin"] = track["path"]
        f = prev
    grid, anlz_cues, ppth = read_grid(track, cfg)
    if grid is None and old.get("rekordbox", {}).get("grille"):
        grid = old["rekordbox"]["grille"]
    hist = list(old.get("historique", []))
    if old.get("fichier", {}).get("chemin") and old["fichier"]["chemin"] != track["path"]:
        hist.append({"le": old.get("maj"), "chemin": old["fichier"]["chemin"],
                     "empreinte": old["fichier"].get("empreinte")})
    return {
        "version": 1, "maj": time.strftime("%Y-%m-%d %H:%M:%S"),
        "identite": {"id": track["id"], "uuid": track.get("uuid"), "titre": track["title"],
                     "artiste": track["artist"], "album": track.get("album")},
        "fichier": f,
        "rekordbox": {"bpm": track.get("bpm"), "duree_s": track.get("length"),
                      "tonalite": track.get("key"), "genre": track.get("genre"),
                      "label": track.get("label"), "note": track.get("rating"),
                      "couleur": track.get("color"), "commentaire": track.get("comment"),
                      "cues": track.get("cues", []), "cues_anlz": anlz_cues or [],
                      "grille": grid or [], "ppth": ppth,
                      "playlists": track.get("playlists", []), "mytags": track.get("mytags", []),
                      "chemin_origine": track.get("org_path")},
        "historique": hist,
    }


def save(fiche, beside=False):
    fsutil.atomic_write_json(fiche_path(fiche["identite"]["id"]), fiche)
    audio = fiche["fichier"].get("chemin")
    if beside and audio and os.path.isfile(audio):
        fsutil.atomic_write_json(audio + ".rbt.json", fiche)


def refresh_all(lib, cfg=None, beside=False, with_file=True, progress=None):
    n = 0
    for i, t in enumerate(lib["tracks"]):
        save(build(t, cfg, with_file), beside)
        n += 1
        if progress and i % 200 == 0:
            progress(i, len(lib["tracks"]))
    return n


def grid_summary(grid):
    if not grid:
        return None
    first_down = next((ms for b, _t, ms in grid if b == 1), None)
    tempos = sorted({t for _b, t, _ms in grid})
    return {"n": len(grid), "premier_ms": grid[0][2], "premier_temps_fort_ms": first_down,
            "dernier_ms": grid[-1][2], "tempos": [t / 100.0 for t in tempos[:8]],
            "dynamique": len(tempos) > 1}


def compare_with_file(fiche, path):
    """Le fichier `path` peut-il prendre la place du morceau décrit par la
    fiche sans invalider cues et grille ?

    Renvoie (verdict, raisons, mesures) ; verdict parmi :
      identique   même empreinte : c'est le même fichier
      compatible  autre fichier, même musique, même durée (±60 ms)
      decalage    même durée mais source compressée de l'autre côté :
                  possible décalage constant (décodeur) — vérifier la grille
      reanalyse   durée différente : cues et grille ne tomberaient plus
                  juste, une nouvelle analyse est proposée
    """
    info = audiofile.probe(path)
    f = fiche.get("fichier", {})
    raisons, m = [], {}
    try:
        emp = fsutil.quick_fingerprint(path)
    except OSError:
        emp = None
    if f.get("empreinte") and emp == f.get("empreinte"):
        return "identique", ["même empreinte"], {"duree": info.get("duration")}
    d_old = f.get("duree") or fiche.get("rekordbox", {}).get("duree_s")
    d_new = info.get("duration")
    m.update(duree_avant=d_old, duree_apres=d_new,
             format_avant=f.get("format"), format_apres=info.get("format"))
    if d_old is None or d_new is None:
        return "reanalyse", ["durée inconnue d'un côté : impossible de garantir les cues"], m
    diff_ms = abs(d_new - d_old) * 1000
    m["ecart_ms"] = round(diff_ms, 1)
    grid = fiche.get("rekordbox", {}).get("grille") or []
    cues = fiche.get("rekordbox", {}).get("cues") or []
    last_event = max([g[2] for g in grid] + [c.get("InMsec") or 0 for c in cues] + [0])
    # Rekordbox stocke Length en secondes entières : tolérance plus large si
    # on n'a que cette valeur.
    tol = 60 if f.get("duree") else 1000
    if diff_ms > tol:
        raisons.append("durée différente de %.0f ms" % diff_ms)
        if last_event and d_new * 1000 < last_event:
            raisons.append("le nouveau fichier est plus court que le dernier cue/temps")
        return "reanalyse", raisons, m
    lossy = {"mp3", "aac"}
    if (f.get("codec") in lossy) != (info.get("codec") in lossy) or \
            (f.get("codec") in lossy and info.get("codec") in lossy):
        raisons.append("source compressée d'un côté : décalage constant possible (10-50 ms)")
        return "decalage", raisons, m
    raisons.append("même durée, deux sources sans perte")
    return "compatible", raisons, m


# ----------------------------------------------------------- reconstruction XML

def fiches_vers_xml(fiches, out_path):
    """Écrit un rekordbox.xml (format d'import) depuis des fiches : titres,
    chemins, cues, grille. Filet de sécurité si la base est perdue."""
    import xml.etree.ElementTree as ET
    from .rbxml import path_to_location
    root = ET.Element("DJ_PLAYLISTS", Version="1.0.0")
    ET.SubElement(root, "PRODUCT", Name="rekordbox", Version="6.0.0", Company="AlphaTheta")
    coll = ET.SubElement(root, "COLLECTION", Entries=str(len(fiches)))
    for i, fi in enumerate(fiches):
        rb, ident = fi["rekordbox"], fi["identite"]
        attrs = {"TrackID": str(i + 1), "Name": ident.get("titre") or "",
                 "Artist": ident.get("artiste") or "", "Album": ident.get("album") or "",
                 "Genre": rb.get("genre") or "", "Label": rb.get("label") or "",
                 "Comments": rb.get("commentaire") or "",
                 "Location": path_to_location(fi["fichier"].get("chemin") or "")}
        if rb.get("bpm"):
            attrs["AverageBpm"] = "%.2f" % rb["bpm"]
        if rb.get("duree_s"):
            attrs["TotalTime"] = str(int(rb["duree_s"]))
        t = ET.SubElement(coll, "TRACK", **attrs)
        grid = rb.get("grille") or []
        prev_tempo = None
        for b, tempo, ms in grid:
            if tempo != prev_tempo:
                ET.SubElement(t, "TEMPO", Inizio="%.3f" % (ms / 1000.0), Bpm="%.2f" % (tempo / 100.0),
                              Metro="4/4", Battito=str(b))
                prev_tempo = tempo
        for c in rb.get("cues") or []:
            if c.get("InMsec") is None:
                continue
            kind = c.get("Kind") or 0
            a = {"Name": c.get("Comment") or "", "Type": "0", "Start": "%.3f" % (c["InMsec"] / 1000.0),
                 "Num": str(kind - 1 if kind else -1)}
            if c.get("OutMsec") is not None and c["OutMsec"] > 0:
                a["Type"] = "4"
                a["End"] = "%.3f" % (c["OutMsec"] / 1000.0)
            ET.SubElement(t, "POSITION_MARK", **a)
    ET.SubElement(root, "PLAYLISTS")
    data = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    fsutil.atomic_write_bytes(out_path, data)
    return out_path
