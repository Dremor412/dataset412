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


# Description de chaque réglage, pour l'interface : groupe, libellé, type,
# choix possibles, explication. Le type « chemin » propose un dossier/fichier.
SCHEMA = [
    {"cle": "volume", "groupe": "Emplacements", "libelle": "Clé de stockage", "type": "chemin",
     "aide": "Racine de la clé qui contient la musique (ex. /Volumes/MUSIQUE). La quarantaine y est créée."},
    {"cle": "dossier_musique", "groupe": "Emplacements", "libelle": "Dossier à indexer", "type": "chemin",
     "aide": "Dossier parcouru pour la recherche et la relocalisation. Vide : toute la clé."},
    {"cle": "rekordbox_dir", "groupe": "Emplacements", "libelle": "Dossier Rekordbox", "type": "chemin",
     "aide": "Vide : détection automatique (~/Library/Pioneer/rekordbox)."},
    {"cle": "master_db", "groupe": "Emplacements", "libelle": "Base master.db", "type": "chemin",
     "aide": "Vide : <dossier Rekordbox>/master.db."},
    {"cle": "xml", "groupe": "Emplacements", "libelle": "Export XML (repli)", "type": "chemin",
     "aide": "Fichier exporté par Rekordbox (Fichier > Exporter la collection au format xml). "
             "Utilisé quand master.db est illisible (sqlcipher3 absent, Rekordbox 5)."},
    {"cle": "profil_conversion", "groupe": "Conversion", "libelle": "Profil par défaut", "type": "choix",
     "choix": [["universel", "Universel — WAV 16/24 bits, 44,1/48 kHz, lu partout"],
               ["legacy", "Legacy — WAV 16 bits 44,1 kHz forcé (vieilles platines)"],
               ["aiff", "AIFF — même audio, tags mieux affichés"],
               ["archive", "Archive — FLAC (stockage, pas pour la clé de mix)"]],
     "aide": "Format de sortie proposé par les plans de conversion."},
    {"cle": "mode_gapless", "groupe": "Conversion", "libelle": "Retard d'encodeur MP3/AAC", "type": "json",
     "aide": "{\"mp3\": \"ffmpeg\"} retire le retard d'encodeur (≈ 25 ms), {\"mp3\": \"brut\"} le garde. "
             "Se détermine au test d'étalonnage."},
    {"cle": "decalages_ms", "groupe": "Conversion", "libelle": "Correction supplémentaire (ms)", "type": "json",
     "aide": "Translation appliquée aux cues et à la grille par type de source, ex. {\"mp3\": -3}. 0 par défaut."},
    {"cle": "decalage_mesure", "groupe": "Conversion", "libelle": "Étalonnage fait", "type": "json",
     "aide": "{\"mp3\": true} débloque la conversion des MP3 une fois l'étalonnage validé."},
    {"cle": "cible_lufs", "groupe": "Niveau sonore", "libelle": "Cible (LUFS)", "type": "texte",
     "aide": "« auto » = médiane de la collection, ou une valeur comme -10."},
    {"cle": "plafond_dbtp", "groupe": "Niveau sonore", "libelle": "Plafond de crête (dBTP)", "type": "nombre",
     "aide": "Un gain positif n'amène jamais la crête vraie au-dessus. -1 recommandé."},
    {"cle": "fiches_a_cote", "groupe": "Fiches", "libelle": "Fiche à côté de chaque fichier", "type": "booleen",
     "aide": "Écrit aussi <audio>.rbt.json à côté du fichier audio (comme les .asd d'Ableton)."},
    {"cle": "jetons", "groupe": "Web", "libelle": "Jetons d'API", "type": "json",
     "aide": "{\"discogs\": \"...\"} — jeton gratuit sur discogs.com/settings/developers. Facultatif."},
    {"cle": "ecriture_validee", "groupe": "Sécurité", "libelle": "Test d'écriture validé", "type": "booleen",
     "aide": "Tant que c'est faux, 10 morceaux au plus par plan appliqué. À cocher seulement après "
             "le test de l'étape 3 (PASSATION.md)."},
]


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
