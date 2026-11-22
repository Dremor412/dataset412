"""Vue unifiée de la collection, quelle que soit la source.

Sources, par ordre de préférence :
  1. master.db (copie)   niveau 1, complet (cues, playlists, My Tags)
  2. export XML          niveau 0, sans My Tags
  3. instantané JSON     niveau 0 : la dernière lecture, enregistrée dans
                         data/cache/bibliotheque.json. C'est ce qui permet de
                         préparer un plan sur le Mac Mojave sans sqlcipher3 à
                         partir d'une lecture faite sur l'autre Mac.
"""

import os
import time

from . import config, fsutil, rbdb, rbxml

SNAPSHOT = "bibliotheque.json"


def snapshot_path():
    return os.path.join(config.data_dir(), "cache", SNAPSHOT)


def _assemble(tracks, cues, playlists, mytags, source, extra=None):
    for t in tracks:
        t["cues"] = cues.get(t["id"], [])
        t["playlists"] = playlists.get(t["id"], [])
        t["mytags"] = mytags.get(t["id"], [])
        t["exists"] = None
    lib = {"source": source, "lu_le": time.strftime("%Y-%m-%d %H:%M:%S"),
           "machine": config.machine_id(), "tracks": tracks}
    lib.update(extra or {})
    return lib


def load_from_db(db_path, key=None):
    work = os.path.join(config.staging_dir(), "lecture")
    copy = rbdb.copy_for_read(db_path, work)
    conn = rbdb.connect(copy, key=key, data_dir=config.data_dir())
    try:
        tracks = rbdb.read_tracks(conn)
        cues = rbdb.read_cues(conn)
        pl, plist = rbdb.read_playlists(conn)
        mt = rbdb.read_mytags(conn)
        mapping, counts = rbdb.filetype_mapping(conn)
        schema = {t: rbdb.columns(conn, t) for t in ("djmdContent", "djmdCue")}
    finally:
        conn.close()
    return _assemble(tracks, cues, pl, mt, "master.db",
                     {"db_path": db_path, "playlists": plist, "filetype_map": mapping,
                      "filetype_counts": {k: {str(a): b for a, b in v.items()} for k, v in counts.items()},
                      "schema": schema})


def load_from_xml(xml_path):
    tracks, cues, pl, plist = rbxml.read_xml(xml_path)
    return _assemble(tracks, cues, pl, {}, "xml", {"xml_path": xml_path, "playlists": plist})


def load(cfg=None, prefer=None, save_snapshot=True):
    """Charge la meilleure source disponible. Renvoie (bibliothèque, notes)."""
    cfg = cfg or config.load()
    notes = []
    db = config.master_db_path(cfg)
    if prefer in (None, "db") and db:
        try:
            lib = load_from_db(db)
            if save_snapshot:
                fsutil.atomic_write_json(snapshot_path(), lib)
            return lib, notes
        except rbdb.DbError as e:
            notes.append("master.db : %s" % e)
    if prefer in (None, "xml") and cfg.get("xml") and os.path.isfile(cfg["xml"]):
        lib = load_from_xml(cfg["xml"])
        notes.append("lecture depuis l'export XML (pas de My Tags)")
        if save_snapshot:
            fsutil.atomic_write_json(snapshot_path(), lib)
        return lib, notes
    snap = fsutil.read_json(snapshot_path())
    if snap:
        notes.append("instantané du %s (%s)" % (snap.get("lu_le"), snap.get("machine")))
        return snap, notes
    raise RuntimeError("aucune source de bibliothèque : " + " / ".join(notes or ["rien de configuré"]))


def mark_existence(lib):
    """Renseigne t['exists'] (le fichier est-il à sa place ?)."""
    for t in lib["tracks"]:
        t["exists"] = bool(t["path"]) and os.path.isfile(t["path"])
    return lib


def missing(lib):
    mark_existence(lib)
    return [t for t in lib["tracks"] if not t["exists"]]
