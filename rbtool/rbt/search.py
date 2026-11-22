"""Recherche instantanée, à la manière du navigateur d'Ableton.

Tous les mots doivent apparaître, dans n'importe quel ordre, dans
l'artiste, le titre, l'album, le label, le genre, le commentaire, le nom
de fichier ou le chemin. Sans accents, sans casse. Filtres :

  manquant        morceaux dont le fichier est introuvable
  sans:genre  sans:label  sans:cue  playlist:warmup
  hors:rb         fichiers sur le disque absents de Rekordbox
  genre:techno    label:hessle   ext:mp3   bpm:124-128   cdj:risque
  dossier:soulseek  (un morceau du chemin)

Chaque résultat manquant porte son dernier emplacement connu (chemin
Rekordbox, chemin d'origine, historique des fiches) : on sait où il était.
"""

import os
import re

from . import fsutil, titles


def _hay(t):
    parts = [t.get("artist"), t.get("title"), t.get("album"), t.get("label"), t.get("genre"),
             t.get("comment"), t.get("filename"), t.get("path"), " ".join(t.get("mytags") or [])]
    return " ".join(titles.tokens(" ".join(p or "" for p in parts)))


class Searcher(object):
    def __init__(self, lib, index=None):
        self.tracks = lib["tracks"]
        self.index = index
        for t in self.tracks:
            t["_hay"] = _hay(t)
        self.known = {fsutil.norm_path(t["path"]) for t in self.tracks}
        self.orphans = []
        if index is not None:
            for e in index.entries:
                if fsutil.norm_path(e["path"]) not in self.known:
                    self.orphans.append({"id": None, "title": os.path.splitext(e["name"])[0], "artist": "",
                                         "path": e["path"], "filename": e["name"], "size": e["size"],
                                         "hors_rb": True, "exists": True,
                                         "_hay": " ".join(titles.tokens(e["path"]))})

    def search(self, query, limit=200):
        words, filters = [], {}
        import shlex
        try:  # guillemets pour les valeurs à espaces : playlist:"set a"
            parts = shlex.split(query)
        except ValueError:
            parts = query.replace('"', " ").split()
        for tok in parts:
            if ":" in tok and not tok.startswith("http"):
                k, v = tok.split(":", 1)
                filters[k.lower()] = v
            elif tok.lower() in ("manquant", "manquants", "missing"):
                filters["manquant"] = True
            else:
                words.extend(titles.tokens(tok))
        pool = self.orphans if "hors" in filters else self.tracks
        out = []
        for t in pool:
            h = t["_hay"]
            if any(w not in h for w in words):
                continue
            if not self._filters_ok(t, filters):
                continue
            score = 0
            ta = " ".join(titles.tokens((t.get("artist") or "") + " " + (t.get("title") or "")))
            for w in words:
                if re.search(r"\b%s" % re.escape(w), ta):
                    score += 2
                elif w in ta:
                    score += 1
            out.append((score, t))
        out.sort(key=lambda st: (-st[0], (st[1].get("artist") or "").lower(), (st[1].get("title") or "").lower()))
        return [self._public(t) for _s, t in out[:limit]], len(out)

    def _filters_ok(self, t, f):
        if f.get("manquant") and t.get("exists") is not False:
            return False
        if "genre" in f and titles.fold(f["genre"]) not in titles.fold(t.get("genre") or ""):
            return False
        if "label" in f and titles.fold(f["label"]) not in titles.fold(t.get("label") or ""):
            return False
        if "format" in f:
            f["ext"] = f["format"]
        if "ext" in f and not (t.get("path") or "").lower().endswith("." + f["ext"].lower().lstrip(".")):
            return False
        if "dossier" in f and titles.fold(f["dossier"]) not in titles.fold(t.get("path") or ""):
            return False
        if "bpm" in f:
            m = re.match(r"^(\d+(?:\.\d+)?)(?:-(\d+(?:\.\d+)?))?$", f["bpm"])
            if not m or not t.get("bpm"):
                return False
            lo = float(m.group(1))
            hi = float(m.group(2)) if m.group(2) else lo + 0.999
            if not lo <= t["bpm"] <= hi:
                return False
        if f.get("sans") in ("genre", "label", "artist", "artiste") and t.get(
                {"artiste": "artist"}.get(f["sans"], f["sans"])):
            return False
        if f.get("sans") == "cue" and t.get("cues"):
            return False
        if "playlist" in f and not any(titles.fold(f["playlist"]) in titles.fold(e.get("playlist") or "")
                                       for e in t.get("playlists") or []):
            return False
        if "cdj" in f and t.get("cdj") != f["cdj"]:
            return False
        return True

    @staticmethod
    def _public(t):
        d = {k: v for k, v in t.items() if not k.startswith("_") and k != "cues"}
        d["n_cues"] = len(t.get("cues") or [])
        if t.get("exists") is False:
            from . import fiches
            prev = [t.get("path")]
            if t.get("org_path"):
                prev.append(t["org_path"])
            fi = fiches.load(t["id"]) if t.get("id") else None
            if fi:
                prev.extend(h.get("chemin") for h in fi.get("historique", []))
            d["emplacements_connus"] = [p for i, p in enumerate(prev) if p and p not in prev[:i]]
        return d
