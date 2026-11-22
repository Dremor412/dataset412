"""Environnement simulé : une clé USB, un dossier Rekordbox, une master.db
non chiffrée au schéma Rekordbox 6 (colonnes utilisées par l'outil), des
fichiers ANLZ et de vrais fichiers audio.

Rien ici ne touche une vraie bibliothèque : tout vit dans un dossier
temporaire, et les variables RBT_DATA / RBT_LOCAL / RBT_VOLUME_ROOT y
pointent.
"""

import math
import os
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from rbt import anlz  # noqa: E402

SCHEMA = """
CREATE TABLE djmdContent (ID VARCHAR(255) PRIMARY KEY, FolderPath VARCHAR(255), FileNameL VARCHAR(255),
  FileNameS VARCHAR(255), Title VARCHAR(255), ArtistID VARCHAR(255), AlbumID VARCHAR(255), GenreID VARCHAR(255),
  BPM INTEGER, Length INTEGER, TrackNo INTEGER, BitRate INTEGER, BitDepth INTEGER, Commnt TEXT, FileType INTEGER,
  Rating INTEGER, ReleaseYear INTEGER, RemixerID VARCHAR(255), LabelID VARCHAR(255), OrgArtistID VARCHAR(255),
  KeyID VARCHAR(255), StockDate VARCHAR(255), ColorID VARCHAR(255), DJPlayCount VARCHAR(255),
  AnalysisDataPath VARCHAR(255), FileSize INTEGER, SampleRate INTEGER, Analysed INTEGER, DateCreated VARCHAR(255),
  ContentLink INTEGER, OrgFolderPath VARCHAR(1024), rb_LocalFolderPath VARCHAR(1024),
  UUID VARCHAR(255), rb_data_status INTEGER, rb_local_data_status INTEGER, rb_local_deleted TINYINT,
  rb_local_synced TINYINT, usn BIGINT, rb_local_usn BIGINT, created_at TEXT, updated_at TEXT);
CREATE TABLE djmdArtist (ID VARCHAR(255) PRIMARY KEY, Name VARCHAR(255), UUID VARCHAR(255), rb_local_usn BIGINT, created_at TEXT, updated_at TEXT);
CREATE TABLE djmdAlbum (ID VARCHAR(255) PRIMARY KEY, Name VARCHAR(255));
CREATE TABLE djmdGenre (ID VARCHAR(255) PRIMARY KEY, Name VARCHAR(255), UUID VARCHAR(255), rb_data_status INTEGER,
  rb_local_data_status INTEGER, rb_local_deleted TINYINT, rb_local_synced TINYINT, usn BIGINT, rb_local_usn BIGINT,
  created_at TEXT, updated_at TEXT);
CREATE TABLE djmdLabel (ID VARCHAR(255) PRIMARY KEY, Name VARCHAR(255), UUID VARCHAR(255), rb_data_status INTEGER,
  rb_local_data_status INTEGER, rb_local_deleted TINYINT, rb_local_synced TINYINT, usn BIGINT, rb_local_usn BIGINT,
  created_at TEXT, updated_at TEXT);
CREATE TABLE djmdKey (ID VARCHAR(255) PRIMARY KEY, ScaleName VARCHAR(255));
CREATE TABLE djmdCue (ID VARCHAR(255) PRIMARY KEY, ContentID VARCHAR(255), InMsec INTEGER, InFrame INTEGER,
  InMpegFrame INTEGER, InMpegAbs INTEGER, OutMsec INTEGER, OutFrame INTEGER, OutMpegFrame INTEGER, OutMpegAbs INTEGER,
  Kind INTEGER, Color INTEGER, ColorTableIndex INTEGER, ActiveLoop INTEGER, Comment VARCHAR(255),
  BeatLoopSize INTEGER, CueMicrosec INTEGER, rb_local_deleted TINYINT, rb_local_usn BIGINT, updated_at TEXT);
CREATE TABLE djmdPlaylist (ID VARCHAR(255) PRIMARY KEY, Seq INTEGER, Name VARCHAR(255), Attribute INTEGER,
  ParentID VARCHAR(255), rb_local_deleted TINYINT);
CREATE TABLE djmdSongPlaylist (ID VARCHAR(255) PRIMARY KEY, PlaylistID VARCHAR(255), ContentID VARCHAR(255),
  TrackNo INTEGER, rb_local_deleted TINYINT, rb_local_usn BIGINT, updated_at TEXT);
CREATE TABLE djmdMyTag (ID VARCHAR(255) PRIMARY KEY, Name VARCHAR(255));
CREATE TABLE djmdSongMyTag (ID VARCHAR(255) PRIMARY KEY, MyTagID VARCHAR(255), ContentID VARCHAR(255),
  TrackNo INTEGER, rb_local_deleted TINYINT);
CREATE TABLE agentRegistry (registry_id VARCHAR(255) PRIMARY KEY, id_1 VARCHAR(255), id_2 VARCHAR(255),
  int_1 INTEGER, int_2 INTEGER, str_1 VARCHAR(255), str_2 VARCHAR(255), date_1 TEXT, date_2 TEXT,
  text_1 TEXT, text_2 TEXT);
"""


def has_ffmpeg():
    return shutil.which("ffmpeg") is not None


def write_wav(path, seconds=4.0, rate=44100, bits=16, ch=2, freq=220.0, clicks_bpm=128.0, level=0.3,
              extensible=False, extra_chunk=False):
    """WAV de test : sinus + clic à chaque temps (sert aux mesures de
    décalage). extensible=True écrit l'en-tête WAVE_FORMAT_EXTENSIBLE."""
    n = int(seconds * rate)
    beat = int(rate * 60.0 / clicks_bpm)
    width = bits // 8
    peak = (1 << (bits - 1)) - 1
    frames = bytearray()
    for i in range(n):
        v = level * math.sin(2 * math.pi * freq * i / rate)
        if i % beat < 60:
            v += 0.5 * (1 - (i % beat) / 60.0)
        s = int(max(-1.0, min(1.0, v)) * peak)
        b = s.to_bytes(width, "little", signed=True)
        frames += b * ch
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not extensible:
        with wave.open(path, "wb") as w:
            w.setnchannels(ch)
            w.setsampwidth(width)
            w.setframerate(rate)
            w.writeframes(bytes(frames))
        return path
    align = ch * width
    fmt = struct.pack("<HHIIHHHHI", 0xFFFE, ch, rate, rate * align, align, bits, 22, bits, 3)
    fmt += struct.pack("<H", 1) + b"\x00\x00\x00\x00\x10\x00\x80\x00\x00\xaa\x00\x38\x9b\x71"
    extra = b""
    if extra_chunk:
        info = b"INFO" + b"INAM" + struct.pack("<I", 6) + b"Titre\0"
        extra = b"LIST" + struct.pack("<I", len(info)) + info
    body = b"fmt " + struct.pack("<I", len(fmt)) + fmt + extra + b"data" + struct.pack("<I", len(frames)) + bytes(frames)
    with open(path, "wb") as f:
        f.write(b"RIFF" + struct.pack("<I", 4 + len(body)) + b"WAVE" + body)
    return path


def ffmpeg_encode(src, dst, args):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src] + args + [dst], check=True)
    return dst


class Env(object):
    """Fabrique et décrit l'environnement simulé."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="rbt-test-")
        self.vol = os.path.join(self.root, "Volumes", "MUSIQUE")
        self.rb = os.path.join(self.root, "rekordbox")
        self.data = os.path.join(self.vol, "rbtool", "data")
        self.local = os.path.join(self.root, "local")
        for d in (self.vol, self.rb, self.data, self.local):
            os.makedirs(d, exist_ok=True)
        os.environ.update(RBT_DATA=self.data, RBT_LOCAL=self.local, RBT_VOLUME_ROOT=self.vol,
                          RBT_SANS_VERIF_RB="1")
        self.db = os.path.join(self.rb, "master.db")
        self.music = os.path.join(self.vol, "Musique")
        from rbt import config
        config.save(dict(config.DEFAULTS, volume=self.vol, dossier_musique=self.music,
                         rekordbox_dir=self.rb, master_db=self.db))
        self.conn = sqlite3.connect(self.db)
        self.conn.executescript(SCHEMA)
        self.conn.execute("INSERT INTO agentRegistry (registry_id, int_1) VALUES ('localUpdateCount', 1000)")
        self.next_id = 1

    def close(self):
        self.conn.commit()
        self.conn.close()

    def cleanup(self):
        try:
            self.conn.close()
        except Exception:
            pass
        shutil.rmtree(self.root, ignore_errors=True)

    def _named(self, table, name):
        if not name:
            return None
        r = self.conn.execute("SELECT ID FROM %s WHERE Name=?" % table, (name,)).fetchone()
        if r:
            return r[0]
        nid = "%s%d" % (table[4:6], self.next_id)
        self.next_id += 1
        self.conn.execute("INSERT INTO %s (ID, Name) VALUES (?, ?)" % table, (nid, name))
        return nid

    def add_track(self, cid, path, title, artist="", genre="", label="", bpm=128.0, cues_ms=(),
                  grid=True, playlists=(), mytags=(), filetype=None, length=None, comment="", org_path=None):
        from rbt import audiofile
        info = audiofile.probe(path) if os.path.isfile(path) else {}
        ext = os.path.splitext(path)[1].lower()
        ftype = filetype or {".mp3": 1, ".m4a": 4, ".flac": 5, ".wav": 11, ".aiff": 12}.get(ext, 0)
        dur = length if length is not None else int(info.get("duration") or 0)
        apath = "/PIONEER/USBANLZ/%s/%s/ANLZ0000.DAT" % (cid[:3], cid)
        self.conn.execute(
            "INSERT INTO djmdContent (ID, FolderPath, FileNameL, Title, ArtistID, GenreID, LabelID, BPM, Length,"
            " FileType, FileSize, BitRate, BitDepth, SampleRate, AnalysisDataPath, Analysed, DateCreated, UUID,"
            " rb_local_usn, Commnt, OrgFolderPath, rb_local_deleted) VALUES"
            " (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)",
            (cid, path, os.path.basename(path), title, self._named("djmdArtist", artist),
             self._named("djmdGenre", genre), self._named("djmdLabel", label), int(bpm * 100), dur, ftype,
             os.path.getsize(path) if os.path.isfile(path) else 123456, info.get("bitrate"),
             info.get("bit_depth") or 16, info.get("sample_rate") or 44100, apath, 105, "2024-01-01",
             "uuid-" + cid, 1, comment, org_path))
        for i, ms in enumerate(cues_ms):
            self.conn.execute("INSERT INTO djmdCue (ID, ContentID, InMsec, InFrame, OutMsec, OutFrame, Kind,"
                              " CueMicrosec, rb_local_deleted) VALUES (?,?,?,?,?,?,?,?,0)",
                              ("cue-%s-%d" % (cid, i), cid, ms, ms * 150 // 1000, -1, 0, i + 1, ms * 1000))
        for pl, pos in playlists:
            pid = self._playlist(pl)
            self.conn.execute("INSERT INTO djmdSongPlaylist (ID, PlaylistID, ContentID, TrackNo, rb_local_deleted)"
                              " VALUES (?,?,?,?,0)", ("sp-%s-%s" % (cid, pid), pid, cid, pos))
        for tg in mytags:
            tid = self._named("djmdMyTag", tg)
            self.conn.execute("INSERT INTO djmdSongMyTag (ID, MyTagID, ContentID, rb_local_deleted)"
                              " VALUES (?,?,?,0)", ("mt-%s-%s" % (cid, tid), tid, cid))
        if grid:
            step = 60000.0 / bpm
            beats = [((i % 4) + 1, int(bpm * 100), int(round(30 + i * step))) for i in range(int(dur * 1000 / step) or 8)]
            data = anlz.make_test_file(path, beats, cues=[(i + 1, ms) for i, ms in enumerate(cues_ms)])
            full = os.path.join(self.rb, "share", apath.lstrip("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb") as f:
                f.write(data)
            with open(full[:-4] + ".EXT", "wb") as f:
                f.write(data)
        return cid

    def _playlist(self, name):
        r = self.conn.execute("SELECT ID FROM djmdPlaylist WHERE Name=?", (name,)).fetchone()
        if r:
            return r[0]
        pid = "pl%d" % self.next_id
        self.next_id += 1
        self.conn.execute("INSERT INTO djmdPlaylist (ID, Seq, Name, Attribute, ParentID, rb_local_deleted)"
                          " VALUES (?,?,?,0,'root',0)", (pid, self.next_id, name))
        return pid

    def anlz_path(self, cid):
        return os.path.join(self.rb, "share", "PIONEER", "USBANLZ", cid[:3], cid, "ANLZ0000.DAT")

    def q(self, sql, params=()):
        c = sqlite3.connect(self.db)
        try:
            return c.execute(sql, params).fetchall()
        finally:
            c.close()


def build_scenario():
    """Bibliothèque de démonstration : FLAC 24 bits, WAV EXTENSIBLE, MP3,
    un label stable, un doublon, une radio edit, des manquants déplacés
    ensemble, un fichier renommé, un MP3 devenu WAV."""
    from rbt import audioproc
    e = Env()
    M = e.music
    old = "/Volumes/ANCIENNE/Musique"
    w = lambda rel, **k: write_wav(os.path.join(M, rel), **k)
    src = w("_src/s.wav", seconds=4)
    e.add_track("101", ffmpeg_encode(w("_src/x24.wav", seconds=4, bits=24),
                                     os.path.join(M, "Aphex Twin/Xtal.flac"), []),
                "Xtal", "Aphex Twin", genre="Ambient", cues_ms=(1000, 2500),
                playlists=[("Set A", 1)], mytags=["Warmup"])
    e.add_track("102", w("Burial/Archangel.wav", seconds=4, bits=24, extensible=True, extra_chunk=True),
                "Archangel", "Burial", label="Hyperdub", cues_ms=(500,), playlists=[("Set A", 2)])
    os.makedirs(os.path.join(M, "Hessle"), exist_ok=True)
    e.add_track("103", ffmpeg_encode(src, os.path.join(M, "Hessle/Track A.mp3"),
                                     ["-c:a", "libmp3lame", "-b:a", "320k"]),
                "Track A", "Pangaea", label="Hessle Audio")
    for i in range(3):
        e.add_track("11%d" % i, w("Hessle/H%d.wav" % i, seconds=1, freq=300 + 50 * i), "H%d" % i, "Ben UFO",
                    genre="Techno", label="Hessle Audio")
    e.add_track("104", ffmpeg_encode(src, os.path.join(M, "Doublons/Xtal (Original Mix).mp3"),
                                     ["-c:a", "libmp3lame", "-b:a", "192k"]),
                "Xtal (Original Mix)", "Aphex Twin", length=4, playlists=[("Set B", 3)])
    e.add_track("105", w("Aphex Twin/Xtal radio.wav", seconds=3), "Xtal - Radio Edit", "Aphex Twin")
    # Manquants : trois morceaux déplacés ensemble (règle de chemin)
    for i, n in enumerate(("Lost1", "Lost2", "Lost3")):
        real = w("Old/%s.wav" % n, seconds=1, freq=400 + 30 * i)
        e.add_track("12%d" % i, real, n, "Old Artist")
        e.conn.execute("UPDATE djmdContent SET FolderPath=? WHERE ID=?", ("%s/Old/%s.wav" % (old, n), "12%d" % i))
    # Renommé entièrement : seule la taille le trahit
    real = w("Divers/fichier_sans_rapport.wav", seconds=2, freq=555)
    e.add_track("130", real, "Mystery", "Someone", cues_ms=(700,))
    e.conn.execute("UPDATE djmdContent SET FolderPath=? WHERE ID='130'", (old + "/Mystery.wav",))
    # MP3 devenu WAV (converti hors de l'outil)
    mp3 = ffmpeg_encode(src, os.path.join(M, "Conv/Song.mp3"), ["-c:a", "libmp3lame"])
    e.add_track("140", mp3, "Song", "Conv Artist", cues_ms=(1500,))
    audioproc.transcode_to_wav(mp3, os.path.join(M, "Conv/Song.wav"))
    os.rename(mp3, os.path.join(e.root, "mp3_disparu.mp3"))
    shutil.rmtree(os.path.join(M, "_src"))
    e.close()
    return e
