"""Emplacements et réglages.

- data/ vit sur la clé (partagé entre les machines) : plans, fiches, cache
  de bibliothèque, quarantaine, instantanés, config.json ;
- le dossier de travail local (disque interne) reçoit le staging et les
  bases SQLite actives (journal, caches), recopiées vers data/ en fin de
  session : SQLite verrouille mal sur exFAT.
"""

import os
import platform
import socket
import sys

from . import fsutil

DEFAULTS = {
    "volume": None,                # ex. /Volumes/MUSIQUE
    "dossier_musique": None,       # racine à indexer (défaut : volume)
    "rekordbox_dir": None,         # ~/Library/Pioneer/rekordbox (auto)
    "master_db": None,             # auto : <rekordbox_dir>/master.db
    "xml": None,                   # export XML (repli niveau 0)
    "profil_conversion": "universel",
    # Décalage mesuré (ms) entre l'analyse Rekordbox et le WAV produit par
    # ffmpeg, par type de source. 0 tant que non mesuré : la conversion des
    # sources compressées est alors bloquée (voir grid_check).
    "decalages_ms": {},
    "decalage_mesure": {},         # {"mp3": true} une fois l'étalonnage fait
    "mode_gapless": {},            # {"mp3": "ffmpeg"|"brut"} : retard d'encodeur retiré ou gardé
    "ecriture_validee": False,     # passe à true après le test d'écriture (étape 4)
    "cible_lufs": "auto",
    "plafond_dbtp": -1.0,
    "fiches_a_cote": False,        # écrire aussi une fiche .rbt.json à côté de l'audio
    "jetons": {},                  # discogs, acoustid (facultatifs)
}


def app_root():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def local_dir():
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support/RB Toolkit")
    elif os.environ.get("APPDATA"):
        base = os.path.join(os.environ["APPDATA"], "RB Toolkit")
    else:
        base = os.path.expanduser("~/.rbtool")
    d = os.environ.get("RBT_LOCAL") or base
    os.makedirs(d, exist_ok=True)
    return d


def data_dir():
    d = os.environ.get("RBT_DATA") or os.path.join(app_root(), "data")
    for sub in ("plans", "fiches", "cache", "instantanes", "rapports", "anlz_sauvegardes"):
        os.makedirs(os.path.join(d, sub), exist_ok=True)
    return d


def staging_dir():
    d = os.path.join(local_dir(), "staging")
    os.makedirs(d, exist_ok=True)
    return d


def machine_id():
    osname = ("macOS " + platform.mac_ver()[0]) if platform.mac_ver()[0] else platform.system()
    return "%s (%s, %s, Python %s)" % (socket.gethostname().split(".")[0], platform.machine(),
                                       osname, platform.python_version())


def load():
    cfg = dict(DEFAULTS)
    cfg.update(fsutil.read_json(os.path.join(data_dir(), "config.json"), {}) or {})
    return cfg


def save(cfg):
    fsutil.atomic_write_json(os.path.join(data_dir(), "config.json"), cfg)


def rekordbox_dir(cfg):
    if cfg.get("rekordbox_dir"):
        return cfg["rekordbox_dir"]
    from . import compat
    dirs = compat.rekordbox_dirs()
    return dirs[0] if dirs else None


def master_db_path(cfg):
    if cfg.get("master_db"):
        return cfg["master_db"]
    d = rekordbox_dir(cfg)
    if d and os.path.isfile(os.path.join(d, "master.db")):
        return os.path.join(d, "master.db")
    return None


def anlz_root(cfg):
    """Dossier « share » auquel AnalysisDataPath est relatif."""
    d = rekordbox_dir(cfg)
    return os.path.join(d, "share") if d else None
