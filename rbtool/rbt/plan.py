"""Plans portables.

Un plan est un fichier JSON dans data/plans/. Il se prépare, se relit et se
valide au niveau 0 (n'importe quelle machine) ; il ne s'exécute que là où
ses capacités existent. Rien ne s'exécute sans validation explicite, et un
plan modifié après validation doit être revalidé (empreinte SHA-1).

Structure :
{
  "id": "relocalisation-20261122-143000",
  "type": "relocalisation" | "conversion" | "doublons" | "loudness" | "genres" | "entete_wav",
  "cree_le", "machine", "source_bibliotheque",
  "niveau_requis": 1,
  "parametres": {...},
  "resume": {...},
  "elements": [ {"cle": "...", "action": "...", "choix": true/false, "statut": "propose",
                 "confiance": 0-100, ...} ],
  "validation": {"le": ..., "machine": ..., "empreinte": ...} | null,
  "execution": [ {"le":..., "mode": "repetition"|"appliquer", "resultat": ...} ]
}
"""

import hashlib
import json
import os
import time

from . import config, fsutil

TYPES = {"relocalisation": 1, "conversion": 2, "doublons": 1, "loudness": 2,
         "genres": 1, "entete_wav": 0, "fiches": 0}


def plans_dir():
    return os.path.join(config.data_dir(), "plans")


def new(kind, elements, parametres=None, resume=None, source=None):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    return {"id": "%s-%s" % (kind, stamp), "type": kind,
            "cree_le": time.strftime("%Y-%m-%d %H:%M:%S"), "machine": config.machine_id(),
            "source_bibliotheque": source, "niveau_requis": TYPES.get(kind, 1),
            "parametres": parametres or {}, "resume": resume or {},
            "elements": elements, "validation": None, "execution": []}


def path_of(plan_id):
    return os.path.join(plans_dir(), plan_id + ".json")


def save(plan):
    fsutil.atomic_write_json(path_of(plan["id"]), plan)
    return path_of(plan["id"])


def load(plan_id_or_path):
    p = plan_id_or_path if plan_id_or_path.endswith(".json") else path_of(plan_id_or_path)
    plan = fsutil.read_json(p)
    if plan is None:
        raise FileNotFoundError(p)
    return plan


def list_plans():
    out = []
    for fn in sorted(os.listdir(plans_dir()), reverse=True):
        if fn.endswith(".json") and not fn.startswith("._"):
            p = fsutil.read_json(os.path.join(plans_dir(), fn))
            if p:
                out.append({"id": p["id"], "type": p["type"], "cree_le": p["cree_le"],
                            "machine": p.get("machine"), "n": len(p["elements"]),
                            "choisis": sum(1 for e in p["elements"] if e.get("choix")),
                            "valide": bool(p.get("validation")) and is_valid(p),
                            "executions": len(p.get("execution", [])), "resume": p.get("resume")})
    return out


def fingerprint(plan):
    """Empreinte de ce qui sera exécuté : éléments choisis et paramètres."""
    payload = {"type": plan["type"], "parametres": plan["parametres"],
               "elements": [e for e in plan["elements"] if e.get("choix")]}
    return hashlib.sha1(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def validate(plan):
    plan["validation"] = {"le": time.strftime("%Y-%m-%d %H:%M:%S"),
                          "machine": config.machine_id(), "empreinte": fingerprint(plan)}
    return plan


def is_valid(plan):
    v = plan.get("validation")
    return bool(v) and v.get("empreinte") == fingerprint(plan)


def set_choice(plan, keys, choix):
    keys = set(keys)
    for e in plan["elements"]:
        if e["cle"] in keys:
            e["choix"] = bool(choix)
    plan["validation"] = None  # toute modification annule la validation
    return plan


def require_executable(plan, level):
    if not is_valid(plan):
        raise PermissionError("plan non validé (ou modifié depuis sa validation)")
    if level < plan.get("niveau_requis", 1):
        raise PermissionError("plan de niveau %d, cette machine est au niveau %d"
                              % (plan["niveau_requis"], level))
