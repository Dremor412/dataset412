"""Lecture des en-têtes et des tags audio, en Python pur.

Couvre WAV, AIFF/AIFC, FLAC, MP3, M4A (AAC/ALAC). Ne décode jamais l'audio :
lit seulement ce qui est nécessaire pour savoir si une platine le lira, la
durée exacte, et les tags utiles à l'enrichissement (genre, label, numéro de
catalogue, URL Bandcamp dans le commentaire).

Point capital pour les CDJ : un WAV dont l'en-tête est WAVE_FORMAT_EXTENSIBLE
(0xFFFE) peut être refusé par les platines Pioneer, même au format
« supporté ». ffmpeg écrit cet en-tête d'office au-delà de 16 bits, ainsi que
beaucoup de téléchargements hi-res (Bandcamp). On le détecte ici.
"""

import os
import re
import struct

WAVE_FORMAT_PCM = 0x0001
WAVE_FORMAT_IEEE_FLOAT = 0x0003
WAVE_FORMAT_EXTENSIBLE = 0xFFFE

_MP3_BITRATES = {
    # (version_bits, layer_bits) -> table kbps ; v1 L3 et v2/2.5 L3
    (3, 1): [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 0],
    (2, 1): [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0],
    (0, 1): [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160, 0],
}
_MP3_RATES = {3: [44100, 48000, 32000], 2: [22050, 24000, 16000], 0: [11025, 12000, 8000]}

URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.I)
BANDCAMP_RE = re.compile(r"https?://[a-z0-9\-]+\.bandcamp\.com[^\s\"'<>]*", re.I)
SOUNDCLOUD_RE = re.compile(r"https?://(?:www\.)?soundcloud\.com/[^\s\"'<>]+", re.I)


class AudioInfo(dict):
    """Dictionnaire avec accès par attribut, sérialisable en JSON tel quel."""

    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            raise AttributeError(k)


def _empty(path):
    return AudioInfo(path=path, format=None, codec=None, sample_rate=None,
                     channels=None, bit_depth=None, duration=None, lossless=None,
                     wav_format_tag=None, extensible=False, chunks=[],
                     encoder_delay=None, encoder_padding=None, bitrate=None,
                     tags={}, error=None)


def probe(path):
    """Renvoie un AudioInfo ; ne lève jamais d'exception sur un fichier abîmé
    (l'erreur est rangée dans info['error'])."""
    info = _empty(path)
    ext = os.path.splitext(path)[1].lower()
    try:
        with open(path, "rb") as f:
            head = f.read(12)
            f.seek(0)
            if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
                _wav(f, info)
            elif head[:4] == b"FORM" and head[8:12] in (b"AIFF", b"AIFC"):
                _aiff(f, info)
            elif head[:4] == b"fLaC":
                _flac(f, info)
            elif head[4:8] == b"ftyp":
                _mp4(f, info)
            elif head[:3] == b"ID3" or ext == ".mp3":
                _mp3(f, info)
            else:
                info["error"] = "format inconnu"
    except (OSError, struct.error, ValueError, IndexError) as e:
        info["error"] = "%s: %s" % (type(e).__name__, e)
    t = info["tags"]
    comment = " ".join(str(t.get(k, "")) for k in ("comment", "url", "description"))
    m = BANDCAMP_RE.search(comment)
    if m:
        t["bandcamp_url"] = m.group(0)
    m = SOUNDCLOUD_RE.search(comment)
    if m:
        t["soundcloud_url"] = m.group(0)
    return info


# --------------------------------------------------------------------------- WAV

def _wav(f, info):
    info["format"] = "wav"
    f.seek(12)
    data_size = None
    while True:
        h = f.read(8)
        if len(h) < 8:
            break
        cid, size = h[:4], struct.unpack("<I", h[4:])[0]
        start = f.tell()
        info["chunks"].append(cid.decode("latin-1"))
        if cid == b"fmt ":
            body = f.read(min(size, 64))
            tag, ch, rate, _brate, _align, bits = struct.unpack("<HHIIHH", body[:16])
            info["wav_format_tag"] = tag
            info["channels"], info["sample_rate"], info["bit_depth"] = ch, rate, bits
            sub = None
            if tag == WAVE_FORMAT_EXTENSIBLE and len(body) >= 40:
                info["extensible"] = True
                valid_bits = struct.unpack("<H", body[18:20])[0]
                sub = struct.unpack("<H", body[24:26])[0]  # 1 = PCM, 3 = float
                info["valid_bits"] = valid_bits
                info["subformat"] = sub
            eff = sub if sub is not None else tag
            info["codec"] = {1: "pcm", 3: "float"}.get(eff, "0x%04x" % eff)
            info["lossless"] = eff in (1, 3)
        elif cid == b"data":
            data_size = size
        elif cid in (b"id3 ", b"ID3 "):
            _id3v2(f.read(size), info["tags"])
        elif cid == b"LIST":
            body = f.read(size)
            if body[:4] == b"INFO":
                _riff_info(body[4:], info["tags"])
        f.seek(start + size + (size & 1))
    if data_size is not None and info["sample_rate"] and info["channels"] and info["bit_depth"]:
        frame = info["channels"] * ((info["bit_depth"] + 7) // 8)
        info["duration"] = data_size / float(frame) / info["sample_rate"]
        info["data_bytes"] = data_size
        info["bitrate"] = int(info["sample_rate"] * frame * 8 / 1000)


def _riff_info(body, tags):
    i = 0
    keys = {b"INAM": "title", b"IART": "artist", b"IGNR": "genre",
            b"ICMT": "comment", b"IPRD": "album", b"ICRD": "year"}
    while i + 8 <= len(body):
        cid = body[i:i + 4]
        size = struct.unpack("<I", body[i + 4:i + 8])[0]
        val = body[i + 8:i + 8 + size].rstrip(b"\0")
        if cid in keys and keys[cid] not in tags:
            tags[keys[cid]] = _dec(val)
        i += 8 + size + (size & 1)


# -------------------------------------------------------------------------- AIFF

def _ext80(b):
    """Flottant 80 bits IEEE étendu (fréquence AIFF)."""
    exp = ((b[0] & 0x7F) << 8) | b[1]
    mant = struct.unpack(">Q", b[2:10])[0]
    if exp == 0 and mant == 0:
        return 0.0
    return mant * 2.0 ** (exp - 16383 - 63)


def _aiff(f, info):
    info["format"] = "aiff"
    form = f.read(12)[8:12]
    info["codec"] = "pcm"
    while True:
        h = f.read(8)
        if len(h) < 8:
            break
        cid, size = h[:4], struct.unpack(">I", h[4:])[0]
        start = f.tell()
        info["chunks"].append(cid.decode("latin-1"))
        if cid == b"COMM":
            body = f.read(size)
            ch, frames, bits = struct.unpack(">HIH", body[:8])
            rate = _ext80(body[8:18])
            info["channels"], info["bit_depth"] = ch, bits
            info["sample_rate"] = int(round(rate))
            if rate:
                info["duration"] = frames / rate
            if form == b"AIFC" and len(body) >= 22:
                comp = body[18:22]
                info["codec"] = {b"NONE": "pcm", b"sowt": "pcm-le", b"fl32": "float",
                                 b"FL32": "float"}.get(comp, comp.decode("latin-1"))
            info["lossless"] = info["codec"] in ("pcm", "pcm-le", "float")
        elif cid in (b"ID3 ", b"id3 "):
            _id3v2(f.read(size), info["tags"])
        f.seek(start + size + (size & 1))


# -------------------------------------------------------------------------- FLAC

def _flac(f, info):
    info["format"], info["codec"], info["lossless"] = "flac", "flac", True
    f.seek(4)
    while True:
        h = f.read(4)
        if len(h) < 4:
            break
        last, btype = h[0] & 0x80, h[0] & 0x7F
        size = int.from_bytes(h[1:4], "big")
        body = f.read(size)
        if btype == 0 and len(body) >= 18:
            v = int.from_bytes(body[10:18], "big")
            rate = v >> 44
            ch = ((v >> 41) & 0x7) + 1
            bps = ((v >> 36) & 0x1F) + 1
            total = v & 0xFFFFFFFFF
            info["sample_rate"], info["channels"], info["bit_depth"] = rate, ch, bps
            if rate and total:
                info["duration"] = total / float(rate)
        elif btype == 4:
            _vorbis(body, info["tags"])
        if last:
            break


def _vorbis(body, tags):
    vlen = struct.unpack("<I", body[:4])[0]
    i = 4 + vlen
    n = struct.unpack("<I", body[i:i + 4])[0]
    i += 4
    keys = {"TITLE": "title", "ARTIST": "artist", "GENRE": "genre",
            "LABEL": "label", "ORGANIZATION": "label", "PUBLISHER": "label",
            "COMMENT": "comment", "DESCRIPTION": "description", "ALBUM": "album",
            "CATALOGNUMBER": "catalog", "CATALOG": "catalog", "DATE": "year",
            "BPM": "bpm", "INITIALKEY": "key", "WWW": "url", "URL": "url"}
    for _ in range(n):
        ln = struct.unpack("<I", body[i:i + 4])[0]
        s = body[i + 4:i + 4 + ln].decode("utf-8", "replace")
        i += 4 + ln
        if "=" in s:
            k, v = s.split("=", 1)
            k = keys.get(k.upper())
            if k and k not in tags:
                tags[k] = v


# --------------------------------------------------------------------------- MP3

def _syncsafe(b):
    return (b[0] << 21) | (b[1] << 14) | (b[2] << 7) | b[3]


def _mp3(f, info):
    info["format"], info["codec"], info["lossless"] = "mp3", "mp3", False
    head = f.read(10)
    offset = 0
    if head[:3] == b"ID3":
        tag_size = _syncsafe(head[6:10]) + 10
        if head[5] & 0x10:
            tag_size += 10
        f.seek(0)
        _id3v2(f.read(tag_size), info["tags"])
        offset = tag_size
    f.seek(offset)
    buf = f.read(65536)
    pos = None
    for i in range(len(buf) - 4):
        if buf[i] == 0xFF and (buf[i + 1] & 0xE0) == 0xE0:
            ver = (buf[i + 1] >> 3) & 3
            layer = (buf[i + 1] >> 1) & 3
            bidx = buf[i + 2] >> 4
            ridx = (buf[i + 2] >> 2) & 3
            if ver != 1 and layer == 1 and bidx not in (0, 15) and ridx != 3:
                pos = i
                break
    if pos is None:
        info["error"] = "aucune trame MP3"
        return
    b1, b2, b3 = buf[pos + 1], buf[pos + 2], buf[pos + 3]
    ver, bidx, ridx = (b1 >> 3) & 3, b2 >> 4, (b2 >> 2) & 3
    rate = _MP3_RATES[ver][ridx]
    kbps = _MP3_BITRATES[(ver, 1)][bidx]
    mono = (b3 >> 6) == 3
    info["sample_rate"], info["channels"], info["bitrate"] = rate, 1 if mono else 2, kbps
    spf = 1152 if ver == 3 else 576
    # En-tête Xing/Info : position après l'information latérale.
    side = (17 if mono else 32) if ver == 3 else (9 if mono else 17)
    x = pos + 4 + side
    tag = buf[x:x + 4]
    audio_bytes = os.fstat(f.fileno()).st_size - offset - pos
    info["vbr"] = tag == b"Xing"
    if tag in (b"Xing", b"Info"):
        flags = struct.unpack(">I", buf[x + 4:x + 8])[0]
        j = x + 8
        frames = None
        if flags & 1:
            frames = struct.unpack(">I", buf[j:j + 4])[0]
            j += 4
        if flags & 2:
            j += 4
        if flags & 4:
            j += 100
        if flags & 8:
            j += 4
        lame = buf[j:j + 9]
        info["encoder"] = lame.decode("latin-1", "replace").strip("\0 ")
        if lame[:4] in (b"LAME", b"Lavf", b"Lavc", b"GOGO"):
            d = buf[j + 21:j + 24]
            info["encoder_delay"] = (d[0] << 4) | (d[1] >> 4)
            info["encoder_padding"] = ((d[1] & 0x0F) << 8) | d[2]
        if frames:
            total = frames * spf
            if info.get("encoder_delay") is not None:
                total -= info["encoder_delay"] + info["encoder_padding"]
            info["duration"] = total / float(rate)
    if info["duration"] is None and kbps:
        info["duration"] = audio_bytes * 8 / (kbps * 1000.0)
    info["bit_depth"] = None


def _dec(b, enc=None):
    if enc is None:
        for e in ("utf-8", "cp1252"):
            try:
                return b.decode(e).strip("\0 ")
            except UnicodeDecodeError:
                pass
        return b.decode("latin-1").strip("\0 ")
    if enc == 0:
        return b.decode("latin-1").strip("\0")
    if enc == 1:
        return b.decode("utf-16", "replace").strip("\0")
    if enc == 2:
        return b.decode("utf-16-be", "replace").strip("\0")
    return b.decode("utf-8", "replace").strip("\0")


def _id3v2(data, tags):
    if data[:3] != b"ID3" or len(data) < 10:
        return
    major = data[3]
    size = _syncsafe(data[6:10])
    i, end = 10, min(len(data), 10 + size)
    if data[5] & 0x40 and major >= 3:  # en-tête étendu
        ext = _syncsafe(data[10:14]) if major == 4 else struct.unpack(">I", data[10:14])[0] + 4
        i += ext
    idlen = 3 if major == 2 else 4
    keys = {"TIT2": "title", "TT2": "title", "TPE1": "artist", "TP1": "artist",
            "TCON": "genre", "TCO": "genre", "TPUB": "label", "TPB": "label",
            "TALB": "album", "TAL": "album", "TBPM": "bpm", "TBP": "bpm",
            "TKEY": "key", "TKE": "key", "TYER": "year", "TDRC": "year",
            "TYE": "year"}
    while i + idlen + 4 < end:
        fid = data[i:i + idlen].decode("latin-1", "replace")
        if not fid.strip("\0"):
            break
        if major == 2:
            fsize = int.from_bytes(data[i + 3:i + 6], "big")
            hdr = 6
        else:
            raw = data[i + 4:i + 8]
            fsize = _syncsafe(raw) if major == 4 else struct.unpack(">I", raw)[0]
            hdr = 10
        body = data[i + hdr:i + hdr + fsize]
        i += hdr + fsize
        if not body:
            continue
        if fid in keys:
            v = _dec(body[1:], body[0])
            if fid in ("TCON", "TCO"):
                v = _id3_genre(v)
            tags.setdefault(keys[fid], v)
        elif fid in ("COMM", "COM"):
            enc = body[0]
            rest = body[4:]
            sep = b"\0\0" if enc in (1, 2) else b"\0"
            k = rest.find(sep)
            if enc in (1, 2):
                while k != -1 and k % 2:
                    k = rest.find(sep, k + 1)
            text = rest[k + len(sep):] if k != -1 else rest
            tags.setdefault("comment", _dec(text, enc))
        elif fid == "TXXX":
            enc = body[0]
            parts = body[1:].split(b"\0\0" if enc in (1, 2) else b"\0", 1)
            if len(parts) == 2:
                desc = _dec(parts[0], enc).upper()
                val = _dec(parts[1], enc)
                if "CATALOG" in desc:
                    tags.setdefault("catalog", val)
                elif desc in ("LABEL", "PUBLISHER", "ORGANIZATION"):
                    tags.setdefault("label", val)
                elif desc in ("URL", "WWW", "BANDCAMP"):
                    tags.setdefault("url", val)
                elif desc in ("COMMENT", "DESCRIPTION"):
                    tags.setdefault("comment", val)
                elif URL_RE.search(val):
                    tags.setdefault("url", val)
        elif fid in ("WXXX", "WOAF", "WOAS", "WPUB", "WOAR"):
            if fid == "WXXX":
                enc = body[0]
                parts = body[1:].split(b"\0\0" if enc in (1, 2) else b"\0", 1)
                url = parts[1] if len(parts) == 2 else b""
            else:
                url = body
            tags.setdefault("url", url.decode("latin-1", "replace").strip("\0"))


ID3V1_GENRES = ["Blues", "Classic Rock", "Country", "Dance", "Disco", "Funk",
                "Grunge", "Hip-Hop", "Jazz", "Metal", "New Age", "Oldies", "Other",
                "Pop", "R&B", "Rap", "Reggae", "Rock", "Techno", "Industrial",
                "Alternative", "Ska", "Death Metal", "Pranks", "Soundtrack",
                "Euro-Techno", "Ambient", "Trip-Hop", "Vocal", "Jazz+Funk",
                "Fusion", "Trance", "Classical", "Instrumental", "Acid", "House"]


def _id3_genre(v):
    m = re.match(r"^\((\d+)\)(.*)$", v) or re.match(r"^(\d+)$", v)
    if m:
        n = int(m.group(1))
        rest = m.group(2) if m.lastindex and m.lastindex >= 2 else ""
        if rest:
            return rest
        if n < len(ID3V1_GENRES):
            return ID3V1_GENRES[n]
    return v


# --------------------------------------------------------------------------- MP4

def _atoms(f, start, end):
    pos = start
    while pos + 8 <= end:
        f.seek(pos)
        h = f.read(8)
        if len(h) < 8:
            return
        size, typ = struct.unpack(">I4s", h)
        hdr = 8
        if size == 1:
            size = struct.unpack(">Q", f.read(8))[0]
            hdr = 16
        elif size == 0:
            size = end - pos
        if size < hdr:
            return
        yield typ, pos + hdr, pos + size
        pos += size


def _mp4(f, info):
    info["format"] = "m4a"
    end = os.fstat(f.fileno()).st_size
    tagkeys = {b"\xa9nam": "title", b"\xa9ART": "artist", b"\xa9gen": "genre",
               b"\xa9cmt": "comment", b"\xa9alb": "album", b"\xa9day": "year"}

    def walk(s, e, depth):
        for typ, cs, ce in _atoms(f, s, e):
            if typ in (b"moov", b"trak", b"mdia", b"minf", b"stbl", b"udta", b"ilst"):
                walk(cs, ce, depth + 1)
            elif typ == b"meta":
                walk(cs + 4, ce, depth + 1)
            elif typ == b"mdhd":
                f.seek(cs)
                b = f.read(32)
                if b[0] == 1:
                    ts, dur = struct.unpack(">IQ", b[20:32])
                else:
                    ts, dur = struct.unpack(">II", b[12:20])
                if ts and info["duration"] is None:
                    info["duration"] = dur / float(ts)
            elif typ == b"stsd":
                f.seek(cs + 8)
                b = f.read(40)
                codec = b[4:8]
                info["codec"] = {b"mp4a": "aac", b"alac": "alac"}.get(codec, codec.decode("latin-1"))
                info["lossless"] = info["codec"] == "alac"
                info["channels"] = struct.unpack(">H", b[24:26])[0]
                info["bit_depth"] = struct.unpack(">H", b[26:28])[0] if info["lossless"] else None
                info["sample_rate"] = struct.unpack(">I", b[32:36])[0] >> 16
            elif typ in tagkeys or typ == b"----":
                for dt, ds, de in _atoms(f, cs, ce):
                    if dt == b"data":
                        f.seek(ds + 8)
                        val = _dec(f.read(de - ds - 8), 3)
                        if typ in tagkeys:
                            info["tags"].setdefault(tagkeys[typ], val)
                        elif "iTunSMPB" not in info and val.strip().startswith("00000000"):
                            parts = val.split()
                            if len(parts) >= 3:
                                info["encoder_delay"] = int(parts[1], 16)
                                info["encoder_padding"] = int(parts[2], 16)
            elif typ == b"gnre":
                for dt, ds, de in _atoms(f, cs, ce):
                    if dt == b"data":
                        f.seek(ds + 8)
                        n = struct.unpack(">H", f.read(2))[0]
                        if 0 < n <= len(ID3V1_GENRES):
                            info["tags"].setdefault("genre", ID3V1_GENRES[n - 1])
    walk(0, end, 0)


# ------------------------------------------------------------------ Compatibilité

# Synthèse des manuels Pioneer (voir docs/FORMATS_CDJ.md) :
#  - WAV/AIFF 16 ou 24 bits, 44,1 ou 48 kHz : lus par toutes les platines
#    rekordbox depuis le CDJ-900/2000 (2009) ;
#  - 88,2/96 kHz : seulement CDJ-2000NXS2, CDJ-3000, TOUR1, OPUS-QUAD ;
#  - FLAC : NXS2, CDJ-3000, XDJ-1000MK2, XDJ-XZ (firmware 2019), XDJ-RX3 ;
#  - ALAC : NXS2, CDJ-3000, XDJ-1000MK2 ;
#  - WAV en WAVE_FORMAT_EXTENSIBLE : refus possible sur tous les modèles.

def cdj_compat(info):
    """Verdict de lisibilité. Renvoie (niveau, raisons) avec niveau parmi
    'universel', 'recent' (NXS2/3000 seulement), 'risque', 'illisible'."""
    reasons = []
    fmt, codec = info.get("format"), info.get("codec")
    rate, bits = info.get("sample_rate"), info.get("bit_depth")
    if info.get("error") and not fmt:
        return "illisible", ["en-tête illisible : %s" % info["error"]]
    level = "universel"

    def worse(new):
        order = ["universel", "recent", "risque", "illisible"]
        return new if order.index(new) > order.index(level) else level

    if fmt in ("wav", "aiff"):
        if codec not in ("pcm", "pcm-le"):
            level = worse("illisible")
            reasons.append("codec %s non PCM" % codec)
        if info.get("extensible"):
            level = worse("risque")
            reasons.append("en-tête WAVE_FORMAT_EXTENSIBLE (refus fréquent sur CDJ)")
        if bits and bits not in (16, 24):
            level = worse("illisible")
            reasons.append("%d bits (seuls 16 et 24 sont lus)" % bits)
        if fmt == "aiff" and codec == "pcm-le":
            level = worse("risque")
            reasons.append("AIFC « sowt » (petit-boutiste)")
    elif fmt == "flac":
        level = worse("recent")
        reasons.append("FLAC : NXS2, CDJ-3000 et XDJ récents uniquement")
        if bits and bits > 24:
            level = worse("illisible")
            reasons.append("FLAC %d bits" % bits)
    elif fmt == "m4a":
        if codec == "alac":
            level = worse("recent")
            reasons.append("ALAC : NXS2 et CDJ-3000 uniquement")
    elif fmt == "mp3":
        pass
    else:
        level = worse("illisible")
        reasons.append("format %s non lu par les CDJ" % (fmt or "inconnu"))
    if rate and rate not in (44100, 48000):
        if rate in (88200, 96000):
            level = worse("recent")
            reasons.append("%d Hz : NXS2/CDJ-3000 uniquement" % rate)
        elif fmt != "mp3":
            level = worse("illisible")
            reasons.append("%d Hz non supporté" % rate)
    if info.get("channels") and info["channels"] > 2:
        level = worse("illisible")
        reasons.append("%d canaux" % info["channels"])
    return level, reasons
