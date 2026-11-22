"""Accès à master.db (Rekordbox 6 et 7).

Lecture : toujours sur une copie (master.db + -wal + -shm copiés ensemble).
Écriture : jamais en place. Une session d'écriture
  1. refuse si Rekordbox tourne ou si un journal WAL non vide existe ;
  2. archive master.db dans data/instantanes/ ;
  3. copie la base en staging, y applique les opérations, vérifie
     l'intégrité ;
  4. en mode « répétition » (défaut) s'arrête là et laisse la copie modifiée
     à inspecter ; en mode « appliquer » remplace la base par la copie,
     par renommage atomique.

Le SQL est écrit à la main et adapté au schéma réellement présent
(PRAGMA table_info) : une version de Rekordbox qui ajoute ou retire une
colonne ne casse pas l'outil, et une colonne attendue absente est signalée.

La clé SQLCipher n'est pas stockée ici. Ordre de recherche : argument,
variable RBT_DB_KEY, fichier data/cle_db.txt, pyrekordbox s'il est installé.
"""

import datetime
import os
import shutil
import sqlite3
import time

from . import compat

SQLITE_MAGIC = b"SQLite format 3\x00"

# Politique d'écriture : ce qui décrit le fichier, jamais ce qui décrit la
# musique. Chaque type d'opération déclare ses colonnes autorisées.
FILE_COLUMNS = ("FolderPath", "FileNameL", "FileNameS", "FileType", "FileSize",
                "BitRate", "BitDepth", "SampleRate")
GENRE_COLUMNS = ("GenreID", "LabelID")
FORBIDDEN_COLUMNS = ("BPM", "Length", "AnalysisDataPath", "Analysed",
                     "AnalysisUpdated", "KeyID", "ColorID", "Rating", "Commnt",
                     "DJPlayCount", "DateCreated", "ContentLink", "ID", "UUID")

# Codes FileType (pyrekordbox masterdb/models.py, à confirmer par recon sur la
# vraie base : la correspondance apprise de la base prime toujours).
FILETYPE_DEFAULTS = {".mp3": 1, ".m4a": 4, ".mp4": 3, ".flac": 5,
                     ".wav": 11, ".wave": 11, ".aif": 12, ".aiff": 12}


class DbError(RuntimeError):
    pass


def is_encrypted(path):
    with open(path, "rb") as f:
        return f.read(16) != SQLITE_MAGIC


def find_key(data_dir=None, key=None):
    if key:
        return key
    if os.environ.get("RBT_DB_KEY"):
        return os.environ["RBT_DB_KEY"]
    if data_dir:
        p = os.path.join(data_dir, "cle_db.txt")
        if os.path.isfile(p):
            with open(p) as f:
                return f.read().strip()
    try:  # pyrekordbox embarque la clé depuis ses versions récentes
        from pyrekordbox.masterdb.database import BLOB
        from pyrekordbox.utils import deobfuscate
        return deobfuscate(BLOB)
    except Exception:
        pass
    try:  # versions plus anciennes : clé lue dans la configuration
        from pyrekordbox.config import get_config
        k = get_config("rekordbox6").get("dp")
        if k:
            return k
    except Exception:
        pass
    return None


def connect(path, key=None, data_dir=None, readonly=True):
    """Ouvre une base (chiffrée ou non). Ne pas appeler sur la base réelle
    en lecture : passer par copy_for_read()."""
    if not os.path.isfile(path):
        raise DbError("base introuvable : %s" % path)
    if not is_encrypted(path):
        uri = "file:%s?mode=%s" % (path, "ro" if readonly else "rw")
        conn = sqlite3.connect(uri, uri=True)
    else:
        if not compat.sqlcipher_available():
            raise DbError("base chiffrée et sqlcipher3 absent (niveau 1 requis). "
                          "Repli possible : exporter la collection en XML depuis Rekordbox.")
        import sqlcipher3
        k = find_key(data_dir, key)
        if not k:
            raise DbError("clé de base introuvable (voir LISEZMOI, section clé)")
        conn = sqlcipher3.connect(path)
        conn.execute("PRAGMA key='%s'" % k.replace("'", "''"))
        conn.execute("PRAGMA cipher_compatibility = 4")
    try:
        conn.execute("SELECT count(*) FROM sqlite_master").fetchone()
    except Exception as e:
        raise DbError("base illisible (clé ou version SQLCipher ?) : %s" % e)
    return conn


def copy_for_read(src, dst_dir):
    """Copie master.db et ses fichiers WAL/SHM dans dst_dir. Renvoie le
    chemin de la copie."""
    os.makedirs(dst_dir, exist_ok=True)
    dst = os.path.join(dst_dir, os.path.basename(src))
    for suffix in ("", "-wal", "-shm"):
        s = src + suffix
        if os.path.exists(s):
            shutil.copy2(s, dst + suffix)
    return dst


def rows(conn, sql, params=()):
    cur = conn.execute(sql, params)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def columns(conn, table):
    try:
        return [r[1] for r in conn.execute("PRAGMA table_info(%s)" % table).fetchall()]
    except Exception:
        return []


def tables(conn):
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'").fetchall()]


# ------------------------------------------------------------------- lecture

def _deleted_clause(conn, table, alias=""):
    p = (alias + ".") if alias else ""
    return (" AND (%srb_local_deleted IS NULL OR %srb_local_deleted = 0)" % (p, p)
            if "rb_local_deleted" in columns(conn, table) else "")


def read_tracks(conn):
    """Morceaux de la collection, avec noms d'artiste, genre, label, clé."""
    cc = set(columns(conn, "djmdContent"))
    if not cc:
        raise DbError("table djmdContent absente : est-ce bien une base Rekordbox 6/7 ?")

    def col(name, alias=None):
        return ("c.%s" % name if name in cc else "NULL") + " AS %s" % (alias or name)

    joins = []
    sel = [col(n) for n in ("ID", "Title", "FolderPath", "FileNameL", "FileType",
                            "FileSize", "BitRate", "BitDepth", "SampleRate", "BPM",
                            "Length", "Commnt", "Rating", "ColorID", "AnalysisDataPath",
                            "Analysed", "DateCreated", "StockDate", "OrgFolderPath",
                            "rb_LocalFolderPath", "ReleaseYear", "UUID",
                            "GenreID", "LabelID", "ArtistID")]
    for tbl, fk, alias in (("djmdArtist", "ArtistID", "Artist"),
                           ("djmdAlbum", "AlbumID", "Album"),
                           ("djmdGenre", "GenreID", "Genre"),
                           ("djmdLabel", "LabelID", "Label"),
                           ("djmdKey", "KeyID", "KeyName")):
        if fk in cc and columns(conn, tbl):
            name_col = "ScaleName" if tbl == "djmdKey" else "Name"
            t = "t_" + alias
            joins.append("LEFT JOIN %s %s ON %s.ID = c.%s" % (tbl, t, t, fk))
            sel.append("%s.%s AS %s" % (t, name_col, alias))
        else:
            sel.append("NULL AS %s" % alias)
    sql = "SELECT %s FROM djmdContent c %s WHERE 1=1%s" % (
        ", ".join(sel), " ".join(joins), _deleted_clause(conn, "djmdContent", "c"))
    out = []
    for r in rows(conn, sql):
        out.append({
            "id": str(r["ID"]), "title": r["Title"] or "", "artist": r["Artist"] or "",
            "album": r["Album"] or "", "genre": r["Genre"] or "", "label": r["Label"] or "",
            "key": r["KeyName"] or "", "path": r["FolderPath"] or "",
            "filename": r["FileNameL"] or "", "filetype": r["FileType"],
            "size": r["FileSize"], "bitrate": r["BitRate"], "bitdepth": r["BitDepth"],
            "samplerate": r["SampleRate"],
            "bpm": (r["BPM"] / 100.0) if r["BPM"] else None,
            "length": r["Length"], "comment": r["Commnt"] or "", "rating": r["Rating"],
            "color": r["ColorID"], "analysis_path": r["AnalysisDataPath"] or "",
            "analysed": r["Analysed"], "added": r["DateCreated"] or r["StockDate"],
            "org_path": r["OrgFolderPath"] or "", "local_path": r["rb_LocalFolderPath"] or "",
            "year": r["ReleaseYear"], "uuid": r["UUID"], "genre_id": r["GenreID"],
            "label_id": r["LabelID"],
        })
    return out


def read_cues(conn):
    cc = columns(conn, "djmdCue")
    if not cc:
        return {}
    want = [c for c in ("ID", "ContentID", "InMsec", "OutMsec", "Kind", "Color",
                        "ColorTableIndex", "Comment", "InFrame", "OutFrame",
                        "InMpegFrame", "OutMpegFrame", "InMpegAbs", "OutMpegAbs",
                        "CueMicrosec", "ActiveLoop", "BeatLoopSize") if c in cc]
    out = {}
    for r in rows(conn, "SELECT %s FROM djmdCue WHERE 1=1%s" % (
            ", ".join(want), _deleted_clause(conn, "djmdCue"))):
        out.setdefault(str(r["ContentID"]), []).append(r)
    for v in out.values():
        v.sort(key=lambda c: (c.get("InMsec") or 0))
    return out


def read_playlists(conn):
    """{content_id: [(playlist_path, position), ...]} et la liste des playlists."""
    if not columns(conn, "djmdPlaylist"):
        return {}, []
    seq = "Seq" if "Seq" in columns(conn, "djmdPlaylist") else "0"
    pls = {str(r["ID"]): r for r in rows(conn, "SELECT ID, Name, ParentID, Attribute, %s AS Seq FROM djmdPlaylist"
                                         " WHERE 1=1%s" % (seq, _deleted_clause(conn, "djmdPlaylist")))}

    def full(pid, depth=0):
        p = pls.get(str(pid))
        if not p or depth > 30:
            return ""
        parent = full(p["ParentID"], depth + 1) if str(p["ParentID"]) not in ("root", "0", "None") else ""
        return (parent + " / " if parent else "") + (p["Name"] or "")

    by_track = {}
    for r in rows(conn, "SELECT ID, PlaylistID, ContentID, TrackNo FROM djmdSongPlaylist"
                  " WHERE 1=1%s" % _deleted_clause(conn, "djmdSongPlaylist")):
        by_track.setdefault(str(r["ContentID"]), []).append(
            {"playlist": full(r["PlaylistID"]), "playlist_id": str(r["PlaylistID"]),
             "position": r["TrackNo"], "entry_id": str(r["ID"])})
    # Attribute : 0 playlist, 1 dossier, 4 liste intelligente (Rekordbox 6/7)
    kinds = {0: "playlist", 1: "dossier", 4: "intelligente"}
    plist = []
    for k, v in pls.items():
        parent = str(v["ParentID"])
        plist.append({"id": k, "name": full(k), "nom": v["Name"] or "", "attribute": v["Attribute"],
                      "type": kinds.get(v["Attribute"], "playlist"), "seq": v["Seq"] or 0,
                      "parent": parent if parent in pls else None})
    plist.sort(key=lambda p: (p["seq"], p["nom"].lower()))
    return by_track, plist


def read_mytags(conn):
    if not columns(conn, "djmdSongMyTag"):
        return {}
    names = {str(r["ID"]): r["Name"] for r in rows(conn, "SELECT ID, Name FROM djmdMyTag")}
    out = {}
    for r in rows(conn, "SELECT ContentID, MyTagID FROM djmdSongMyTag WHERE 1=1%s"
                  % _deleted_clause(conn, "djmdSongMyTag")):
        out.setdefault(str(r["ContentID"]), []).append(names.get(str(r["MyTagID"]), "?"))
    return out


def filetype_mapping(conn):
    """Correspondance extension -> FileType apprise de la base elle-même."""
    counts = {}
    for r in rows(conn, "SELECT FileNameL, FileType FROM djmdContent"):
        ext = os.path.splitext(r["FileNameL"] or "")[1].lower()
        if ext:
            counts.setdefault(ext, {}).setdefault(r["FileType"], 0)
            counts[ext][r["FileType"]] += 1
    mapping = {}
    for ext, c in counts.items():
        mapping[ext] = max(c.items(), key=lambda kv: kv[1])[0]
    return mapping, counts


def filetype_for(ext, learned=None):
    ext = ext.lower()
    if learned and ext in learned:
        return learned[ext], "appris de la base"
    if ext in FILETYPE_DEFAULTS:
        return FILETYPE_DEFAULTS[ext], "valeur par défaut pyrekordbox (non confirmée par la base)"
    return None, "inconnu"


# ------------------------------------------------------------------ écriture

def _now_rb():
    d = datetime.datetime.now(datetime.timezone.utc)
    return d.strftime("%Y-%m-%d %H:%M:%S.") + "%03d +00:00" % (d.microsecond // 1000)


class WriteSession(object):
    """Session d'écriture sur une copie de master.db.

    Usage :
        with WriteSession(db, data_dir, appliquer=False) as s:
            s.update_content(cid, {"FolderPath": ...}, FILE_COLUMNS)
        s.result  -> chemin de la copie modifiée, instantané, opérations
    """

    def __init__(self, db_path, data_dir, staging_dir, appliquer=False, key=None,
                 check_running=True):
        self.db_path = os.path.abspath(db_path)
        self.data_dir = data_dir
        self.staging_dir = staging_dir
        self.appliquer = appliquer
        self.key = key
        self.check_running = check_running
        self.ops = []
        self.conn = None
        self.result = {}
        self._usn = None
        self._cols = {}

    # ------------------------------------------------------------- garde-fous
    def preflight(self):
        problems = []
        if self.check_running:
            running = compat.rekordbox_running()
            if running:
                problems.append("Rekordbox est ouvert : fermez-le complètement (agent compris).")
            elif running is None:
                problems.append("impossible de vérifier si Rekordbox tourne.")
        wal = self.db_path + "-wal"
        if os.path.exists(wal) and os.path.getsize(wal) > 0:
            problems.append("master.db-wal non vide : Rekordbox n'a pas été fermé proprement. "
                            "Ouvrez puis refermez Rekordbox.")
        return problems

    def __enter__(self):
        problems = self.preflight()
        if problems:
            raise DbError(" / ".join(problems))
        stamp = time.strftime("%Y%m%d-%H%M%S")
        snap_dir = os.path.join(self.data_dir, "instantanes")
        os.makedirs(snap_dir, exist_ok=True)
        snap = os.path.join(snap_dir, "master-%s.db" % stamp)
        shutil.copy2(self.db_path, snap)
        work_dir = os.path.join(self.staging_dir, "db-" + stamp)
        work = copy_for_read(self.db_path, work_dir)
        self.result.update(snapshot=snap, copy=work, applied=False)
        self.conn = connect(work, key=self.key, data_dir=self.data_dir, readonly=False)
        self.conn.execute("BEGIN")
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.conn.rollback()
            self.conn.close()
            self.result["error"] = str(exc)
            return False
        self._bump_registry()
        self.conn.commit()
        ok = self.conn.execute("PRAGMA integrity_check").fetchone()[0]
        # Une base en mode WAL garde les écritures dans -wal : on les rapatrie
        # dans le fichier principal avant de le copier.
        self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self.conn.close()
        self.result["integrity"] = ok
        self.result["ops"] = self.ops
        if ok != "ok":
            raise DbError("contrôle d'intégrité échoué sur la copie : %s" % ok)
        if self.appliquer:
            problems = self.preflight()  # Rekordbox a pu être rouvert entretemps
            if problems:
                raise DbError("application annulée : " + " / ".join(problems))
            self._swap_in(self.result["copy"])
            self.result["applied"] = True
        return False

    def _swap_in(self, work):
        target_dir = os.path.dirname(self.db_path)
        tmp = os.path.join(target_dir, ".master.db.rbtool-new")
        shutil.copy2(work, tmp)
        os.replace(tmp, self.db_path)

    # ----------------------------------------------------------------- USN
    def _cols_of(self, table):
        if table not in self._cols:
            self._cols[table] = set(columns(self.conn, table))
        return self._cols[table]

    def _next_usn(self):
        if self._usn is None:
            r = None
            if "agentRegistry" in tables(self.conn):
                r = self.conn.execute(
                    "SELECT int_1 FROM agentRegistry WHERE registry_id='localUpdateCount'").fetchone()
            self._usn = int(r[0]) if r and r[0] is not None else None
        if self._usn is None:
            return None
        self._usn += 1
        return self._usn

    def _bump_registry(self):
        if self._usn is not None:
            self.conn.execute("UPDATE agentRegistry SET int_1=? WHERE registry_id='localUpdateCount'",
                              (self._usn,))

    def _touch(self, table, where_col, where_val):
        cols = self._cols_of(table)
        sets, params = [], []
        usn = self._next_usn()
        if usn is not None and "rb_local_usn" in cols:
            sets.append("rb_local_usn=?")
            params.append(usn)
        if "updated_at" in cols:
            sets.append("updated_at=?")
            params.append(_now_rb())
        if sets:
            self.conn.execute("UPDATE %s SET %s WHERE %s=?" % (table, ", ".join(sets), where_col),
                              params + [where_val])

    # ---------------------------------------------------------- opérations
    def update_content(self, content_id, changes, allowed):
        cols = self._cols_of("djmdContent")
        for k in changes:
            if k in FORBIDDEN_COLUMNS:
                raise DbError("colonne interdite d'écriture : %s" % k)
            if k not in allowed:
                raise DbError("colonne %s non autorisée pour cette opération" % k)
            if k not in cols:
                raise DbError("colonne %s absente de cette version de Rekordbox" % k)
        keys = list(changes)
        before = self.conn.execute("SELECT %s FROM djmdContent WHERE ID=?" % ", ".join(keys),
                                   (content_id,)).fetchone()
        if before is None:
            raise DbError("morceau %s introuvable" % content_id)
        before = dict(zip(keys, before))
        self.conn.execute("UPDATE djmdContent SET %s WHERE ID=?" % ", ".join("%s=?" % k for k in keys),
                          [changes[k] for k in keys] + [content_id])
        self._touch("djmdContent", "ID", content_id)
        op = {"op": "update_content", "id": str(content_id), "avant": before, "apres": dict(changes)}
        self.ops.append(op)
        return op

    def shift_cues(self, content_id, delta_ms):
        """Translation des cues en base (millisecondes et trames 1/150 s)."""
        cols = self._cols_of("djmdCue")
        delta_ms = int(delta_ms)
        sets = ["InMsec = InMsec + ?",
                "OutMsec = CASE WHEN OutMsec IS NULL OR OutMsec < 0 THEN OutMsec ELSE OutMsec + ? END"]
        params = [delta_ms, delta_ms]
        frames = int(round(delta_ms * 150 / 1000.0))
        if "InFrame" in cols:
            sets.append("InFrame = CASE WHEN InFrame IS NULL OR InFrame < 0 THEN InFrame ELSE InFrame + ? END")
            params.append(frames)
        if "OutFrame" in cols:
            sets.append("OutFrame = CASE WHEN OutFrame IS NULL OR OutFrame <= 0 THEN OutFrame ELSE OutFrame + ? END")
            params.append(frames)
        if "CueMicrosec" in cols:
            sets.append("CueMicrosec = CASE WHEN CueMicrosec IS NULL THEN NULL ELSE CueMicrosec + ? END")
            params.append(delta_ms * 1000)
        neg = self.conn.execute("SELECT count(*) FROM djmdCue WHERE ContentID=? AND InMsec + ? < 0",
                                (content_id, delta_ms)).fetchone()[0]
        if neg:
            raise DbError("décalage %d ms rendrait un cue négatif" % delta_ms)
        ids = [r[0] for r in self.conn.execute("SELECT ID FROM djmdCue WHERE ContentID=?", (content_id,))]
        self.conn.execute("UPDATE djmdCue SET %s WHERE ContentID=?" % ", ".join(sets), params + [content_id])
        for cid in ids:
            self._touch("djmdCue", "ID", cid)
        op = {"op": "shift_cues", "id": str(content_id), "delta_ms": delta_ms, "n": len(ids)}
        self.ops.append(op)
        return op

    def remap_playlist_entries(self, loser_id, winner_id):
        """Remplace le perdant par le gagnant dans chaque playlist, à la même
        position. Si le gagnant y est déjà, l'entrée du perdant est conservée
        telle quelle et signalée (aucune suppression)."""
        moved, kept = [], []
        for eid, pid, pos in self.conn.execute(
                "SELECT ID, PlaylistID, TrackNo FROM djmdSongPlaylist WHERE ContentID=?",
                (loser_id,)).fetchall():
            dup = self.conn.execute("SELECT count(*) FROM djmdSongPlaylist WHERE PlaylistID=? AND ContentID=?",
                                    (pid, winner_id)).fetchone()[0]
            if dup:
                kept.append({"entry": str(eid), "playlist": str(pid), "position": pos})
                continue
            self.conn.execute("UPDATE djmdSongPlaylist SET ContentID=? WHERE ID=?", (winner_id, eid))
            self._touch("djmdSongPlaylist", "ID", eid)
            moved.append({"entry": str(eid), "playlist": str(pid), "position": pos})
        op = {"op": "remap_playlists", "de": str(loser_id), "vers": str(winner_id),
              "deplacees": moved, "conservees_doublon": kept}
        self.ops.append(op)
        return op

    def set_genre(self, content_id, genre_name):
        gid = self._get_or_create("djmdGenre", genre_name)
        return self.update_content(content_id, {"GenreID": gid}, GENRE_COLUMNS)

    def set_label(self, content_id, label_name):
        lid = self._get_or_create("djmdLabel", label_name)
        return self.update_content(content_id, {"LabelID": lid}, GENRE_COLUMNS)

    def _get_or_create(self, table, name):
        r = self.conn.execute("SELECT ID FROM %s WHERE Name=?" % table, (name,)).fetchone()
        if r:
            return r[0]
        import random
        import uuid
        while True:
            nid = str(random.randint(1, 2 ** 32 - 1))
            if not self.conn.execute("SELECT 1 FROM %s WHERE ID=?" % table, (nid,)).fetchone():
                break
        cols = self._cols_of(table)
        vals = {"ID": nid, "Name": name}
        if "UUID" in cols:
            vals["UUID"] = str(uuid.uuid4())
        for c in ("rb_data_status", "rb_local_data_status", "rb_local_deleted", "rb_local_synced"):
            if c in cols:
                vals[c] = 0
        if "rb_local_usn" in cols:
            vals["rb_local_usn"] = self._next_usn()
        for c in ("created_at", "updated_at"):
            if c in cols:
                vals[c] = _now_rb()
        self.conn.execute("INSERT INTO %s (%s) VALUES (%s)" % (
            table, ", ".join(vals), ", ".join("?" * len(vals))), list(vals.values()))
        self.ops.append({"op": "create_" + table, "id": nid, "name": name})
        return nid
