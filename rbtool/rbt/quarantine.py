"""Quarantaine : on ne supprime pas, on met de côté.

Un fichier écarté (original remplacé par sa conversion, doublon perdant) est
déplacé par renommage dans <volume>/.rbtool-quarantaine/<date>/<chemin
relatif>. Sur le même volume, c'est instantané et ne consomme aucun octet.
Jamais de copie suivie d'une suppression.

purge() est la seule fonction de suppression du projet. Elle n'est appelée
que par le bouton du gestionnaire de quarantaine, avec confirmation.
"""

import os
import time

from . import fsutil

QDIR = ".rbtool-quarantaine"


def qroot_for(path):
    return os.path.join(fsutil.volume_root(path), QDIR)


def put(path, reason, plan_id=None):
    """Déplace path en quarantaine. Renvoie le nouveau chemin."""
    root = qroot_for(path)
    vol = fsutil.volume_root(path)
    rel = os.path.relpath(os.path.abspath(path), vol)
    day = time.strftime("%Y-%m-%d")
    dst = os.path.join(root, day, rel)
    n = 1
    base, ext = os.path.splitext(dst)
    while os.path.exists(dst):
        n += 1
        dst = "%s (%d)%s" % (base, n, ext)
    fsutil.move_same_volume(path, dst)
    manifest = os.path.join(root, "manifeste.jsonl")
    import json
    with open(manifest, "a", encoding="utf-8") as f:
        f.write(json.dumps({"le": time.strftime("%Y-%m-%d %H:%M:%S"), "origine": path,
                            "quarantaine": dst, "raison": reason, "plan": plan_id},
                           ensure_ascii=False) + "\n")
    return dst


def restore(qpath, original):
    fsutil.move_same_volume(qpath, original)
    return original


def listing(volume):
    import json
    root = os.path.join(volume, QDIR)
    out = []
    man = os.path.join(root, "manifeste.jsonl")
    if os.path.isfile(man):
        with open(man, encoding="utf-8") as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                e["present"] = os.path.exists(e["quarantaine"])
                if e["present"]:
                    e["taille"] = os.path.getsize(e["quarantaine"])
                out.append(e)
    return out


def purge(qpath, confirmation):
    """Suppression définitive d'UN fichier en quarantaine.

    confirmation doit être exactement le nom du fichier : protection contre
    un appel automatique ou une boucle. Refuse tout chemin hors quarantaine.
    """
    real = os.path.realpath(qpath)
    if ("/%s/" % QDIR) not in real.replace("\\", "/"):
        raise PermissionError("hors quarantaine : refusé")
    if confirmation != os.path.basename(real):
        raise PermissionError("confirmation incorrecte")
    os.remove(real)
    return True
