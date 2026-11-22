"""Détection des capacités, à l'appel uniquement.

Niveaux :
  0  Python seul         consultation, recherche, doublons 1-2, plans
  1  + sqlcipher3        lecture/écriture de master.db (sinon export XML)
  2  + ffmpeg/ffprobe    conversion, loudness, mesure de décalage
  3  + réseau            enrichissement web
"""

import glob
import os
import platform
import shutil
import socket
import subprocess
import sys


def python_ok():
    return sys.version_info >= (3, 9)


def has_module(name):
    import importlib.util
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


def find_binary(name, extra_dirs=None):
    """Cherche un binaire dans le PATH puis dans les dossiers habituels
    (Mojave : pas de Homebrew récent, on dépose ffmpeg dans rbtool/bin)."""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dirs = list(extra_dirs or []) + [os.path.join(here, "bin"),
                                     "/usr/local/bin", "/opt/homebrew/bin",
                                     os.path.expanduser("~/bin")]
    p = shutil.which(name)
    if p:
        return p
    for d in dirs:
        c = os.path.join(d, name)
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    return None


def ffmpeg_path():
    return os.environ.get("RBT_FFMPEG") or find_binary("ffmpeg")


def ffprobe_path():
    return os.environ.get("RBT_FFPROBE") or find_binary("ffprobe")


def fpcalc_path():
    return find_binary("fpcalc")


def binary_version(path):
    if not path:
        return None
    try:
        out = subprocess.run([path, "-version"], capture_output=True, text=True,
                             timeout=10).stdout
        return out.splitlines()[0] if out else "?"
    except (OSError, subprocess.SubprocessError):
        return None


def network_ok(host="musicbrainz.org", port=443, timeout=3):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def sqlcipher_available():
    return has_module("sqlcipher3")


def rekordbox_running():
    """Vrai si Rekordbox (ou son agent) tourne. Rekordbox garde la base en
    mémoire et l'écrase en quittant : toute écriture est refusée s'il tourne."""
    try:
        if sys.platform == "win32":
            out = subprocess.run(["tasklist"], capture_output=True, text=True,
                                 timeout=10).stdout.lower()
            return "rekordbox.exe" in out
        out = subprocess.run(["ps", "-axo", "comm"], capture_output=True,
                             text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None  # inconnu : traité comme « peut-être » par les appelants
    for line in out.splitlines():
        base = os.path.basename(line.strip()).lower()
        if base in ("rekordbox", "rekordboxagent"):
            return True
    return False


def rekordbox_dirs():
    """Dossiers de données Rekordbox possibles sur cette machine."""
    home = os.path.expanduser("~")
    cands = [os.path.join(home, "Library", "Pioneer", "rekordbox")]
    appdata = os.environ.get("APPDATA")
    if appdata:
        cands.append(os.path.join(appdata, "Pioneer", "rekordbox"))
    return [c for c in cands if os.path.isdir(c)]


def rekordbox_installs():
    """Versions installées, lues dans les paquets d'application."""
    found = []
    for app in glob.glob("/Applications/rekordbox*/rekordbox*.app") + \
            glob.glob("/Applications/rekordbox*.app"):
        plist = os.path.join(app, "Contents", "Info.plist")
        version = None
        try:
            import plistlib
            with open(plist, "rb") as f:
                version = plistlib.load(f).get("CFBundleShortVersionString")
        except (OSError, ValueError):
            pass
        found.append({"app": app, "version": version})
    return found


def library_kind(rb_dir):
    """master.db (Rekordbox 6/7) ou datafile.edb (Rekordbox 5)."""
    if os.path.isfile(os.path.join(rb_dir, "master.db")):
        return "master.db"
    if os.path.isfile(os.path.join(rb_dir, "datafile.edb")):
        return "rekordbox5"
    return None


def capability_level(check_network=False):
    lvl = 0
    details = {"python": platform.python_version(), "python_ok": python_ok(),
               "sqlcipher3": sqlcipher_available(),
               "pyrekordbox": has_module("pyrekordbox"),
               "ffmpeg": ffmpeg_path(), "ffprobe": ffprobe_path(),
               "fpcalc": fpcalc_path()}
    if details["sqlcipher3"]:
        lvl = 1
    if details["ffmpeg"] and details["ffprobe"]:
        lvl = max(lvl, 2) if lvl >= 1 else lvl
        details["audio"] = True
    if check_network:
        details["reseau"] = network_ok()
    # Le niveau est cumulatif : 2 exige 1, 3 exige 2. Les capacités isolées
    # restent signalées dans details (ex. ffmpeg sans sqlcipher3 : on peut
    # mesurer la loudness d'une collection lue via XML).
    if lvl >= 2 and check_network and details.get("reseau"):
        lvl = 3
    details["niveau"] = lvl
    return details
