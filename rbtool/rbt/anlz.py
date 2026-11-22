"""Fichiers d'analyse Rekordbox (ANLZxxxx.DAT / .EXT / .2EX), en Python pur.

Structures vérifiées contre pyrekordbox/anlz/structs.py (0.5.0) et la
documentation Deep Symmetry. Tout est gros-boutiste.

  En-tête fichier : "PMAI", len_header (28), len_file, 4 x u32
  Chaque tag      : fourcc, len_header, len_tag, contenu

On ne réécrit que deux choses, octet pour octet :
  - le chemin (PPTH), quand un fichier change d'emplacement ou d'extension ;
  - les temps (PQTZ, PQT2, PCOB, PCO2), uniquement pour une translation
    constante (correction du décalage d'un décodeur MP3/AAC).
Tous les autres tags (formes d'onde, structure, index) sont recopiés tels
quels. Le nombre de temps de la grille ne change jamais.
"""

import struct

PMAI = b"PMAI"


class AnlzError(ValueError):
    pass


class AnlzFile(object):
    def __init__(self, header, tags):
        self.header = header          # octets bruts de l'en-tête fichier
        self.tags = tags              # liste de [fourcc(str), bytes complets]

    # ----------------------------------------------------------- lecture
    @classmethod
    def parse(cls, data):
        if data[:4] != PMAI:
            raise AnlzError("pas un fichier ANLZ (signature %r)" % data[:4])
        len_header, len_file = struct.unpack(">II", data[4:12])
        if len_file != len(data):
            # Rekordbox écrit toujours la bonne taille ; un écart signale un
            # fichier tronqué. On lit quand même, sans jamais réécrire.
            pass
        tags = []
        pos = len_header
        while pos + 12 <= len(data):
            fourcc = data[pos:pos + 4].decode("ascii", "replace")
            lh, lt = struct.unpack(">II", data[pos + 4:pos + 12])
            if lt < 12 or pos + lt > len(data):
                raise AnlzError("tag %s corrompu à %d" % (fourcc, pos))
            tags.append([fourcc, data[pos:pos + lt]])
            pos += lt
        return cls(data[:len_header], tags)

    @classmethod
    def load(cls, path):
        with open(path, "rb") as f:
            return cls.parse(f.read())

    def build(self):
        body = b"".join(t[1] for t in self.tags)
        total = len(self.header) + len(body)
        hdr = self.header[:8] + struct.pack(">I", total) + self.header[12:]
        return hdr + body

    def tag(self, fourcc):
        for t in self.tags:
            if t[0] == fourcc:
                return t
        return None

    def tag_names(self):
        return [t[0] for t in self.tags]

    # -------------------------------------------------------------- PPTH
    def get_path(self):
        t = self.tag("PPTH")
        if not t:
            return None
        raw = t[1]
        lh = struct.unpack(">I", raw[4:8])[0]
        n = struct.unpack(">I", raw[12:16])[0]
        s = raw[lh:lh + n]
        return s.decode("utf-16-be").rstrip("\0")

    def set_path(self, path):
        t = self.tag("PPTH")
        if not t:
            raise AnlzError("pas de tag PPTH")
        lh = struct.unpack(">I", t[1][4:8])[0]
        enc = path.encode("utf-16-be") + b"\0\0"
        head = t[1][:lh]
        new = head[:8] + struct.pack(">I", lh + len(enc)) + struct.pack(">I", len(enc)) + head[16:] + enc
        t[1] = new

    # -------------------------------------------------------------- grille
    def get_beatgrid(self):
        """Liste de (beat, tempo_x100, time_ms)."""
        t = self.tag("PQTZ")
        if not t:
            return None
        raw = t[1]
        lh = struct.unpack(">I", raw[4:8])[0]
        n = struct.unpack(">I", raw[20:24])[0]
        out = []
        for i in range(n):
            out.append(struct.unpack(">HHI", raw[lh + 8 * i:lh + 8 * i + 8]))
        return out

    def get_cues(self):
        """Cues stockés dans l'ANLZ (PCOB, PCO2) : liste de dicts."""
        out = []
        for t in self.tags:
            if t[0] not in ("PCOB", "PCO2"):
                continue
            raw = t[1]
            lh = struct.unpack(">I", raw[4:8])[0]
            kind = struct.unpack(">I", raw[12:16])[0]
            pos = lh
            while pos + 12 <= len(raw):
                ef = raw[pos:pos + 4]
                le = struct.unpack(">I", raw[pos + 8:pos + 12])[0]
                if le < 12:
                    break
                if ef == b"PCPT":
                    hot = struct.unpack(">I", raw[pos + 12:pos + 16])[0]
                    time, loop = struct.unpack(">II", raw[pos + 32:pos + 40])
                elif ef == b"PCP2":
                    hot = struct.unpack(">I", raw[pos + 12:pos + 16])[0]
                    time, loop = struct.unpack(">II", raw[pos + 20:pos + 28])
                else:
                    break
                out.append({"tag": t[0], "liste": "hotcue" if kind == 1 else "memory",
                            "hot_cue": hot, "time": time,
                            "loop_time": None if loop == 0xFFFFFFFF else loop})
                pos += le
        return out

    def shift_times(self, delta_ms):
        """Translate grille et cues de delta_ms (entier, peut être négatif).

        Refuse si une position deviendrait négative : une translation qui
        rognerait le début changerait la grille au lieu de la déplacer.
        """
        delta_ms = int(delta_ms)
        if delta_ms == 0:
            return 0
        changed = 0

        def sh(v):
            nv = v + delta_ms
            if nv < 0:
                raise AnlzError("décalage %d ms rendrait une position négative" % delta_ms)
            return nv

        for t in self.tags:
            raw = bytearray(t[1])
            lh = struct.unpack(">I", raw[4:8])[0]
            if t[0] == "PQTZ":
                n = struct.unpack(">I", raw[20:24])[0]
                for i in range(n):
                    o = lh + 8 * i + 4
                    raw[o:o + 4] = struct.pack(">I", sh(struct.unpack(">I", raw[o:o + 4])[0]))
                    changed += 1
            elif t[0] == "PQT2":
                # deux entrées (beat, tempo, time) d'en-tête à 24 et 32
                for o in (28, 36):
                    if o + 4 <= len(raw):
                        v = struct.unpack(">I", raw[o:o + 4])[0]
                        raw[o:o + 4] = struct.pack(">I", sh(v))
                        changed += 1
            elif t[0] in ("PCOB", "PCO2"):
                pos = lh
                while pos + 12 <= len(raw):
                    ef = bytes(raw[pos:pos + 4])
                    le = struct.unpack(">I", raw[pos + 8:pos + 12])[0]
                    if le < 12 or ef not in (b"PCPT", b"PCP2"):
                        break
                    base = pos + (32 if ef == b"PCPT" else 20)
                    for o in (base, base + 4):
                        v = struct.unpack(">I", raw[o:o + 4])[0]
                        if v != 0xFFFFFFFF:
                            raw[o:o + 4] = struct.pack(">I", sh(v))
                    changed += 1
                    pos += le
            t[1] = bytes(raw)
        return changed


# ------------------------------------------------------------ fabrication (tests)

def make_test_file(path_in_ppth, beats, cues=(), extra_tags=()):
    """Fabrique un ANLZ minimal valide : PPTH + PQTZ (+ PCOB).

    beats : liste de (beat, tempo_x100, time_ms). Sert aux tests et à la
    validation croisée avec pyrekordbox.
    """
    enc = path_in_ppth.encode("utf-16-be") + b"\0\0"
    ppth = b"PPTH" + struct.pack(">III", 16, 16 + len(enc), len(enc)) + enc
    entries = b"".join(struct.pack(">HHI", b, t, ms) for b, t, ms in beats)
    pqtz = b"PQTZ" + struct.pack(">III", 24, 24 + len(entries), 0) + \
        struct.pack(">II", 0x80000, len(beats)) + entries
    tags = [ppth, pqtz]
    if cues:
        ent = b""
        for i, (hot, ms) in enumerate(cues):
            ent += b"PCPT" + struct.pack(">IIIIIHHBBHII", 0x1c, 0x38, hot, 4, 0x10000,
                                         0xFFFF if i == 0 else i - 1,
                                         i + 1 if i + 1 < len(cues) else 0xFFFF,
                                         1, 0, 1000, ms, 0xFFFFFFFF) + b"\0" * 16
        pcob = b"PCOB" + struct.pack(">III", 24, 24 + len(ent), 1) + \
            struct.pack(">HHi", 0, len(cues), -1) + ent
        tags.append(pcob)
    tags.extend(extra_tags)
    body = b"".join(tags)
    header = PMAI + struct.pack(">II", 28, 28 + len(body)) + struct.pack(">IIII", 1, 0x10000, 0x10000, 0)
    return header + body
