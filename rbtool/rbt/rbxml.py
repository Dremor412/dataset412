"""Lecture de l'export XML de Rekordbox (Fichier > Exporter la collection au
format xml). Python pur : c'est le repli quand sqlcipher3 manque, et la seule
voie pour Rekordbox 5 (datafile.edb n'est pas lisible).

L'XML contient cues (POSITION_MARK) et grille (TEMPO), mais pas les My Tags
ni l'historique : un plan préparé depuis l'XML le signale.
"""

import os
import xml.etree.ElementTree as ET
from urllib.parse import quote, unquote


def location_to_path(loc):
    if not loc:
        return ""
    if loc.startswith("file://localhost"):
        loc = loc[len("file://localhost"):]
    elif loc.startswith("file://"):
        loc = loc[len("file://"):]
    p = unquote(loc)
    if len(p) > 2 and p[0] == "/" and p[2] == ":":  # file://localhost/C:/...
        p = p[1:]
    return p


def path_to_location(path):
    return "file://localhost" + quote(path.replace("\\", "/"), safe="/:")


def _f(v, cast=float):
    try:
        return cast(v)
    except (TypeError, ValueError):
        return None


def read_xml(path):
    tree = ET.parse(path)
    root = tree.getroot()
    tracks, cues = [], {}
    by_key = {}
    coll = root.find("COLLECTION")
    for t in (coll.findall("TRACK") if coll is not None else []):
        a = t.attrib
        tid = a.get("TrackID", "")
        p = location_to_path(a.get("Location", ""))
        tr = {
            "id": tid, "title": a.get("Name", ""), "artist": a.get("Artist", ""),
            "album": a.get("Album", ""), "genre": a.get("Genre", ""),
            "label": a.get("Label", ""), "key": a.get("Tonality", ""),
            "path": p, "filename": os.path.basename(p), "filetype": a.get("Kind"),
            "size": _f(a.get("Size"), int), "bitrate": _f(a.get("BitRate"), int),
            "bitdepth": None, "samplerate": _f(a.get("SampleRate"), int),
            "bpm": _f(a.get("AverageBpm")), "length": _f(a.get("TotalTime"), int),
            "comment": a.get("Comments", ""), "rating": _f(a.get("Rating"), int),
            "color": a.get("Colour"), "analysis_path": "", "analysed": None,
            "added": a.get("DateAdded"), "org_path": "", "local_path": "",
            "year": _f(a.get("Year"), int), "uuid": None,
        }
        tracks.append(tr)
        by_key[tid] = tr
        cl = []
        for pm in t.findall("POSITION_MARK"):
            s = _f(pm.get("Start"))
            e = _f(pm.get("End"))
            cl.append({"InMsec": int(round(s * 1000)) if s is not None else None,
                       "OutMsec": int(round(e * 1000)) if e is not None else -1,
                       "Kind": _f(pm.get("Num"), int), "Comment": pm.get("Name", "")})
        if cl:
            cues[tid] = cl
        grid = [(_f(tm.get("Inizio")), _f(tm.get("Bpm")), _f(tm.get("Battito"), int))
                for tm in t.findall("TEMPO")]
        if grid:
            tr["grid_markers"] = grid
    playlists = {}
    plist = []

    def walk(node, prefix, parent):
        for i, n in enumerate(node.findall("NODE")):
            name = n.get("Name", "")
            if name == "ROOT" and parent is None and not prefix:
                walk(n, "", None)
                continue
            full = (prefix + " / " if prefix else "") + name
            is_list = n.get("Type") == "1"
            plist.append({"id": full, "name": full, "nom": name, "attribute": 0 if is_list else 1,
                          "type": "playlist" if is_list else "dossier", "seq": i, "parent": parent})
            if is_list:
                for j, tk in enumerate(n.findall("TRACK")):
                    playlists.setdefault(tk.get("Key"), []).append(
                        {"playlist": full, "playlist_id": full, "position": j + 1})
            else:
                walk(n, full, full)

    pl = root.find("PLAYLISTS")
    if pl is not None:
        walk(pl, "", None)
    return tracks, cues, playlists, plist
