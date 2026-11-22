"""Historique d'actions, lisible et annulable.

Fichier JSON Lines (une action par ligne) dans data/journal.jsonl, écrit en
ajout avec fsync : robuste sur exFAT, lisible à l'œil, partagé par les deux
machines. Chaque action porte son opération inverse.

Types d'opérations inverses :
  {"type": "renommer", "de": A, "vers": B}               fichier B -> A
  {"type": "db_lignes", "db": ..., "ops": [...]}         remettre les valeurs « avant »
  {"type": "anlz", "sauvegarde": S, "original": O}       restaurer un .DAT/.EXT
  {"type": "aucune", "raison": "..."}                    action non annulable (signalée)
"""

import json
import os
import time
import uuid

from . import config


def path():
    return os.path.join(config.data_dir(), "journal.jsonl")


def record(action, description, inverse, plan_id=None, details=None, mode="appliquer"):
    entry = {"id": uuid.uuid4().hex[:12], "le": time.strftime("%Y-%m-%d %H:%M:%S"),
             "machine": config.machine_id(), "plan": plan_id, "action": action,
             "mode": mode, "description": description, "inverse": inverse,
             "details": details or {}, "annule_par": None}
    line = json.dumps(entry, ensure_ascii=False)
    with open(path(), "a", encoding="utf-8") as f:
        f.write(line + "\n")
        f.flush()
        os.fsync(f.fileno())
    return entry


def entries():
    out = []
    try:
        with open(path(), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if line:
                    try:
                        out.append(json.loads(line))
                    except ValueError:
                        out.append({"id": None, "erreur": "ligne illisible", "brut": line[:200]})
    except OSError:
        pass
    # Les annulations sont elles-mêmes des entrées « annulation » qui
    # désignent l'entrée annulée : on reporte l'information.
    undone = {e["details"].get("annule"): e["id"] for e in out
              if e.get("action") == "annulation" and e.get("details")}
    for e in out:
        if e.get("id") in undone:
            e["annule_par"] = undone[e["id"]]
    return out


def find(entry_id):
    for e in entries():
        if e.get("id") == entry_id:
            return e
    return None
