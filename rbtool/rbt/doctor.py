"""Diagnostic d'environnement. Bibliothèque standard uniquement : doit
tourner avant toute installation, sur n'importe quel Mac."""

import os
import platform
import shutil
import subprocess
import sys

from . import compat, fsutil

LEVEL_TEXT = {0: "consultation, recherche, doublons 1-2, plans",
              1: "+ lecture/écriture de master.db",
              2: "+ conversion, loudness, étalonnage",
              3: "+ enrichissement web"}


def volume_report(vol, max_files=200000):
    r = {"chemin": vol, "existe": os.path.isdir(vol)}
    if not r["existe"]:
        return r
    try:
        st = shutil.disk_usage(vol)
        r.update(total_go=round(st.total / 1e9, 1), libre_go=round(st.free / 1e9, 1))
    except OSError:
        pass
    fs = None
    if sys.platform == "darwin":
        try:
            out = subprocess.run(["diskutil", "info", vol], capture_output=True, text=True, timeout=20).stdout
            for line in out.splitlines():
                if "File System Personality" in line or "Type (Bundle)" in line:
                    fs = line.split(":", 1)[1].strip()
                    break
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            out = subprocess.run(["df", "-T", vol], capture_output=True, text=True, timeout=10).stdout.splitlines()
            fs = out[-1].split()[1] if len(out) > 1 else None
        except (OSError, subprocess.SubprocessError, IndexError):
            pass
    r["systeme_fichiers"] = fs
    r["export_pioneer"] = os.path.isdir(os.path.join(vol, "PIONEER"))
    n = appledouble = 0
    bad, ext = [], {}
    for dirpath, dirnames, filenames in os.walk(vol, onerror=lambda e: None):
        dirnames[:] = [d for d in dirnames if not d.startswith(".") or d.startswith("._")]
        for fn in filenames:
            if fn.startswith("._"):
                appledouble += 1
                continue
            e = os.path.splitext(fn)[1].lower()
            if e in fsutil.AUDIO_EXT:
                n += 1
                ext[e] = ext.get(e, 0) + 1
                if fsutil.exfat_problems(fn) and len(bad) < 50:
                    bad.append(os.path.join(dirpath, fn))
        if n > max_files:
            r["tronque"] = True
            break
    r.update(fichiers_audio=n, extensions=ext, fichiers_appledouble=appledouble,
             noms_interdits_exfat=bad)
    return r


def run(volumes=(), network=True):
    caps = compat.capability_level(check_network=network)
    rb = {"dossiers": compat.rekordbox_dirs(), "installations": compat.rekordbox_installs(),
          "ouvert": compat.rekordbox_running()}
    rb["bases"] = {d: compat.library_kind(d) for d in rb["dossiers"]}
    return {"machine": {"os": platform.platform(), "mac": platform.mac_ver()[0], "arch": platform.machine(),
                        "python": sys.version.split()[0], "executable": sys.executable},
            "capacites": caps,
            "versions": {"ffmpeg": compat.binary_version(caps.get("ffmpeg")),
                         "ffprobe": compat.binary_version(caps.get("ffprobe"))},
            "rekordbox": rb, "volumes": [volume_report(v) for v in volumes]}


def format_text(d):
    L = []
    m, c = d["machine"], d["capacites"]
    L.append("RB Toolkit — diagnostic")
    L.append("=" * 50)
    L.append("Système   : %s (macOS %s, %s)" % (m["os"], m["mac"] or "-", m["arch"]))
    L.append("Python    : %s %s" % (m["python"], "OK" if c["python_ok"] else "TROP ANCIEN (3.9 minimum)"))
    L.append("sqlcipher3: %s" % ("oui" if c["sqlcipher3"] else "non  -> master.db illisible, repli XML"))
    L.append("pyrekordbox: %s" % ("oui" if c["pyrekordbox"] else "non (facultatif : fournit la clé de la base)"))
    L.append("ffmpeg    : %s" % (d["versions"]["ffmpeg"] or "absent -> pas de conversion ni de loudness"))
    L.append("fpcalc    : %s" % (c.get("fpcalc") or "absent (doublons niveau 3 désactivés)"))
    if "reseau" in c:
        L.append("Réseau    : %s" % ("oui" if c["reseau"] else "non"))
    L.append("")
    L.append("NIVEAU DE CAPACITÉ : %d / 3" % c["niveau"])
    for i in range(4):
        L.append("  [%s] %d  %s" % ("#" if i <= c["niveau"] else " ", i, LEVEL_TEXT[i]))
    if not c["sqlcipher3"] and c.get("ffmpeg"):
        L.append("  (ffmpeg présent : loudness et conversion possibles sur une bibliothèque lue en XML)")
    L.append("")
    rb = d["rekordbox"]
    L.append("Rekordbox : %s" % (", ".join("%s %s" % (os.path.basename(i["app"]), i["version"] or "?")
                                          for i in rb["installations"]) or "non trouvé dans /Applications"))
    for k, v in rb["bases"].items():
        L.append("  %s : %s" % (k, v or "aucune base"))
        if v == "rekordbox5":
            L.append("    Rekordbox 5 : base non lisible, utiliser l'export XML")
    L.append("  ouvert : %s" % {True: "OUI — à fermer avant toute écriture", False: "non", None: "inconnu"}[rb["ouvert"]])
    for v in d["volumes"]:
        L.append("")
        L.append("Volume %s" % v["chemin"])
        if not v["existe"]:
            L.append("  introuvable")
            continue
        L.append("  système : %s   libre : %s Go / %s Go" % (v.get("systeme_fichiers"), v.get("libre_go"), v.get("total_go")))
        L.append("  fichiers audio : %d %s" % (v["fichiers_audio"], v.get("extensions")))
        L.append("  AppleDouble (._) : %d   export Pioneer : %s" % (v["fichiers_appledouble"], v["export_pioneer"]))
        if v["noms_interdits_exfat"]:
            L.append("  noms interdits sur exFAT : %d (exemples :)" % len(v["noms_interdits_exfat"]))
            for p in v["noms_interdits_exfat"][:5]:
                L.append("    " + p)
    return "\n".join(L)
