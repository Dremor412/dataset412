"""Outils de système de fichiers adaptés à exFAT et aux clés USB.

- parcours filtré (AppleDouble, .DS_Store, Spotlight, corbeilles) ;
- empreinte rapide (taille + SHA-1 du début et de la fin) : on ne se fie
  jamais au mtime, peu fiable sur exFAT ;
- écriture atomique (fichier temporaire dans le même dossier, fsync,
  renommage) ;
- déplacement par renommage sur le même volume uniquement.

Ce module ne contient aucune fonction de suppression.
"""

import hashlib
import json
import os
import re
import sys
import tempfile

AUDIO_EXT = {
    ".mp3", ".wav", ".wave", ".aif", ".aiff", ".flac", ".m4a", ".mp4",
    ".aac", ".alac", ".ogg",
}

IGNORED_NAMES = {".DS_Store", ".Spotlight-V100", ".Trashes", ".fseventsd",
                 ".TemporaryItems", "System Volume Information", "$RECYCLE.BIN",
                 ".rbtool-quarantaine"}

# Interdits dans un nom de fichier exFAT (en plus des caractères de contrôle).
EXFAT_FORBIDDEN = set(':*?"<>|\\')


def is_ignored(name):
    return name in IGNORED_NAMES or name.startswith("._")


def walk_audio(root, extensions=None):
    """Itère sur les fichiers audio sous root, sans suivre les liens.

    Renvoie des tuples (chemin, taille). Les erreurs de lecture d'un dossier
    sont ignorées (clé débranchée en cours de route, droits).
    """
    exts = extensions or AUDIO_EXT
    for dirpath, dirnames, filenames in os.walk(root, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if not is_ignored(d)]
        for fn in filenames:
            if is_ignored(fn):
                continue
            if os.path.splitext(fn)[1].lower() not in exts:
                continue
            p = os.path.join(dirpath, fn)
            try:
                st = os.lstat(p)
            except OSError:
                continue
            if not os.path.isfile(p):
                continue
            yield p, st.st_size


def exfat_problems(name):
    """Renvoie la liste des caractères d'un nom interdits sur exFAT."""
    bad = sorted({c for c in name if c in EXFAT_FORBIDDEN or ord(c) < 32})
    return bad


def exfat_safe_name(name):
    out = []
    for c in name:
        if c in EXFAT_FORBIDDEN or ord(c) < 32:
            out.append("_" if c != ":" else " -")
        else:
            out.append(c)
    s = "".join(out).rstrip(" .")
    return s or "_"


def quick_fingerprint(path, chunk=65536):
    """Empreinte rapide : taille + SHA-1 des 64 premiers et derniers Kio.

    Suffisante pour reconnaître un même fichier déplacé ou renommé, sans
    lire 50 Mo par morceau.
    """
    size = os.path.getsize(path)
    h = hashlib.sha1()
    h.update(str(size).encode())
    with open(path, "rb") as f:
        h.update(f.read(chunk))
        if size > 2 * chunk:
            f.seek(-chunk, os.SEEK_END)
            h.update(f.read(chunk))
    return "%d:%s" % (size, h.hexdigest()[:20])


def full_hash(path, algo="sha1"):
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def atomic_write_bytes(path, data):
    """Écrit data dans path sans jamais laisser un fichier à moitié écrit."""
    d = os.path.dirname(os.path.abspath(path))
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".rbt-", suffix=".tmp", dir=d)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        # Le temporaire est le nôtre et incomplet : on le met de côté plutôt
        # que de le supprimer (règle : aucune suppression dans le code).
        if os.path.exists(tmp):
            os.replace(tmp, tmp + ".echec")
        raise


def atomic_write_json(path, obj):
    data = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=False)
    atomic_write_bytes(path, (data + "\n").encode("utf-8"))


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def same_volume(a, b):
    try:
        da = os.stat(a if os.path.exists(a) else os.path.dirname(a)).st_dev
        db = os.stat(b if os.path.exists(b) else os.path.dirname(b)).st_dev
        return da == db
    except OSError:
        return False


def move_same_volume(src, dst):
    """Déplace par renommage. Refuse un déplacement entre volumes (qui
    serait une copie suivie d'une suppression) et refuse d'écraser."""
    if os.path.exists(dst):
        raise FileExistsError(dst)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if not same_volume(src, os.path.dirname(dst)):
        raise OSError("déplacement entre volumes refusé : %s -> %s" % (src, dst))
    os.rename(src, dst)


def volume_root(path):
    """Racine du volume (macOS : /Volumes/NOM)."""
    p = os.path.abspath(path)
    forced = os.environ.get("RBT_VOLUME_ROOT")  # tests : volume simulé
    if forced and (p + "/").startswith(forced.rstrip("/") + "/"):
        return forced.rstrip("/")
    m = re.match(r"^(/Volumes/[^/]+)", p)
    if m:
        return m.group(1)
    while not os.path.ismount(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return p


def norm_path(p):
    """Forme de comparaison d'un chemin : NFC, séparateurs unifiés."""
    import unicodedata
    if p is None:
        return ""
    p = unicodedata.normalize("NFC", p.replace("\\", "/"))
    if sys.platform == "darwin":
        p = p.lower()  # APFS/HFS+ et exFAT sous macOS : insensibles à la casse
    return p
