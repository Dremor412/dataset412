"""Index des fichiers présents sur les disques, mis en cache.

Indexer ne lit aucun fichier : nom, taille et chemin suffisent (quelques
secondes pour 10 000 fichiers sur une clé USB). Les empreintes ne sont
calculées qu'à la demande, pour départager des candidats.

La taille en octets est une empreinte gratuite que Rekordbox ignore : deux
fichiers audio différents ont très rarement exactement la même taille.
"""

import os
import time

from . import config, fsutil, titles


def cache_path(root):
    safe = root.strip("/").replace("/", "_").replace(" ", "_") or "racine"
    return os.path.join(config.data_dir(), "cache", "index-%s.json" % safe)


class FileIndex(object):
    def __init__(self, entries=None, roots=None):
        self.entries = entries or []    # dicts : path, name, size, ext, stem, toks
        self.roots = roots or []
        self._build_maps()

    def _build_maps(self):
        self.by_name, self.by_stem, self.by_size, self.by_path = {}, {}, {}, {}
        for e in self.entries:
            self.by_name.setdefault(fsutil.norm_path(e["name"]).lower(), []).append(e)
            self.by_stem.setdefault(e["stem"], []).append(e)
            self.by_size.setdefault(e["size"], []).append(e)
            self.by_path[fsutil.norm_path(e["path"])] = e

    @staticmethod
    def entry(path, size):
        name = os.path.basename(path)
        stem = " ".join(titles.tokens(os.path.splitext(name)[0]))
        return {"path": path, "name": name, "size": size,
                "ext": os.path.splitext(name)[1].lower(), "stem": stem}

    @classmethod
    def scan(cls, roots, progress=None):
        entries = []
        for r in roots:
            for i, (p, size) in enumerate(fsutil.walk_audio(r)):
                entries.append(cls.entry(p, size))
                if progress and i % 1000 == 0:
                    progress(i)
        idx = cls(entries, roots)
        for r in roots:
            sub = [e for e in entries if e["path"].startswith(r)]
            fsutil.atomic_write_json(cache_path(r), {"racine": r, "le": time.strftime("%Y-%m-%d %H:%M:%S"),
                                                     "entries": sub})
        return idx

    @classmethod
    def cached(cls, roots, max_age_s=None):
        entries = []
        for r in roots:
            c = fsutil.read_json(cache_path(r))
            if not c:
                return None
            entries.extend(c["entries"])
        return cls(entries, roots)

    @classmethod
    def get(cls, roots, refresh=False):
        if not refresh:
            idx = cls.cached(roots)
            if idx is not None:
                return idx
        return cls.scan(roots)

    def exists(self, path):
        return fsutil.norm_path(path) in self.by_path
