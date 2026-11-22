"""Traitements audio.

- rewrite_wav_header : niveau 0, Python pur. Réécrit un WAV
  WAVE_FORMAT_EXTENSIBLE en WAVE_FORMAT_PCM classique, sans toucher un seul
  échantillon. Les octets audio sont identiques, donc le timing aussi :
  cues et grille restent justes à coup sûr.
- transcode_to_wav : niveau 2. ffmpeg décode en PCM brut, et c'est Python
  (module wave) qui écrit l'en-tête — WAVE_FORMAT_PCM, sans bloc
  superflu. ffmpeg, lui, écrit WAVE_FORMAT_EXTENSIBLE dès 24 bits.
- measure_loudness : ffmpeg ebur128 (intégrée LUFS + crête vraie dBTP).
- apply_gain : gain pur en flottant, dither unique à l'écriture.
"""

import os
import re
import struct
import subprocess
import wave

from . import audiofile, compat

CHUNK_KEEP = (b"fmt ", b"data")


class AudioError(RuntimeError):
    pass


# ----------------------------------------------------------- en-tête WAV (niv. 0)

def rewrite_wav_header(src, dst, keep_chunks=()):
    """Copie src vers dst avec un en-tête PCM classique.

    keep_chunks : identifiants de blocs à conserver en plus de fmt/data
    (par défaut aucun : les blocs LIST/id3/bext sont la deuxième cause de
    refus par les platines, et Rekordbox garde les tags dans sa base).
    """
    info = audiofile.probe(src)
    if info.get("format") != "wav":
        raise AudioError("pas un WAV")
    if info.get("codec") != "pcm":
        raise AudioError("WAV non PCM (%s) : conversion complète nécessaire" % info.get("codec"))
    ch, rate, bits = info["channels"], info["sample_rate"], info.get("valid_bits") or info["bit_depth"]
    container_bits = info["bit_depth"]
    if bits != container_bits:
        raise AudioError("bits utiles %d ≠ conteneur %d : conversion complète nécessaire" % (bits, container_bits))
    align = ch * (bits // 8)
    fmt = struct.pack("<HHIIHH", 1, ch, rate, rate * align, align, bits)
    with open(src, "rb") as f, open(dst, "wb") as out:
        f.seek(12)
        chunks = []
        data_pos = data_size = None
        while True:
            h = f.read(8)
            if len(h) < 8:
                break
            cid, size = h[:4], struct.unpack("<I", h[4:])[0]
            pos = f.tell()
            if cid == b"data":
                data_pos, data_size = pos, size
            elif cid in keep_chunks:
                chunks.append((cid, f.read(size)))
            f.seek(pos + size + (size & 1))
        if data_pos is None:
            raise AudioError("bloc data absent")
        extra = b"".join(c + struct.pack("<I", len(b)) + b + (b"\0" if len(b) & 1 else b"") for c, b in chunks)
        riff_size = 4 + (8 + len(fmt)) + len(extra) + 8 + data_size + (data_size & 1)
        out.write(b"RIFF" + struct.pack("<I", riff_size) + b"WAVE")
        out.write(b"fmt " + struct.pack("<I", len(fmt)) + fmt)
        out.write(extra)
        out.write(b"data" + struct.pack("<I", data_size))
        f.seek(data_pos)
        left = data_size
        while left:
            block = f.read(min(left, 1 << 20))
            if not block:
                raise AudioError("fichier tronqué")
            out.write(block)
            left -= len(block)
        if data_size & 1:
            out.write(b"\0")
        out.flush()
        os.fsync(out.fileno())
    return dst


def pcm_data_equal(a, b):
    """Vrai si les blocs data de deux WAV sont identiques octet pour octet."""
    import hashlib

    def data_hash(p):
        with open(p, "rb") as f:
            f.seek(12)
            while True:
                h = f.read(8)
                if len(h) < 8:
                    return None
                cid, size = h[:4], struct.unpack("<I", h[4:])[0]
                if cid == b"data":
                    hh = hashlib.sha1()
                    left = size
                    while left:
                        blk = f.read(min(left, 1 << 20))
                        if not blk:
                            break
                        hh.update(blk)
                        left -= len(blk)
                    return hh.hexdigest()
                f.seek(size + (size & 1), 1)
    return data_hash(a) == data_hash(b)


# ------------------------------------------------------------- ffmpeg (niv. 2)

def _need(binary):
    if not binary:
        raise AudioError("ffmpeg/ffprobe absent (niveau 2 requis)")
    return binary


def ffprobe(path):
    exe = _need(compat.ffprobe_path())
    import json
    out = subprocess.run([exe, "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
                         capture_output=True, text=True, timeout=60)
    if out.returncode != 0:
        raise AudioError("ffprobe : %s" % out.stderr.strip()[:300])
    return json.loads(out.stdout)


def transcode_to_wav(src, dst, bits=None, rate=None, gain_db=0.0, gapless="ffmpeg", progress=None):
    """Décode src avec ffmpeg et écrit dst en WAV PCM classique.

    bits    16 ou 24 (défaut : 24 si la source a ≥ 24 bits, sinon 16)
    rate    fréquence de sortie (défaut : celle de la source)
    gain_db gain pur appliqué en flottant (0 = aucun)
    gapless "ffmpeg" (retire le retard d'encodeur MP3/AAC, comportement
            par défaut de ffmpeg) ou "brut" (le garde, comme un décodeur
            qui ignore l'en-tête LAME). L'étalonnage dit lequel colle à
            l'analyse de Rekordbox.
    """
    exe = _need(compat.ffmpeg_path())
    info = audiofile.probe(src)
    src_bits = info.get("bit_depth") or 16
    bits = bits or (24 if src_bits >= 24 else 16)
    if bits not in (16, 24):
        raise AudioError("profondeur %s non supportée" % bits)
    rate = rate or info.get("sample_rate")
    ch = info.get("channels") or 2
    if not rate:
        raise AudioError("fréquence source inconnue")
    filters = []
    if rate != info.get("sample_rate"):
        filters.append("aresample=%d:resampler=soxr:precision=28" % rate if _has_soxr(exe)
                       else "aresample=%d" % rate)
    if gain_db:
        filters.append("volume=%.4fdB:precision=double" % gain_db)
    need_dither = bits == 16 and (gain_db or src_bits > 16 or not info.get("lossless") or filters)
    cmd = [exe, "-v", "error", "-nostdin"]
    if gapless == "brut":
        cmd += ["-flags2", "+skip_manual"]
    cmd += ["-i", src, "-map", "0:a:0", "-ac", str(ch)]
    if filters:
        cmd += ["-af", ",".join(filters)]
    if need_dither:
        cmd += ["-dither_method", "triangular"]
    cmd += ["-f", "s16le" if bits == 16 else "s24le", "-acodec", "pcm_s16le" if bits == 16 else "pcm_s24le", "-"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    frames = 0
    w = wave.open(dst, "wb")
    try:
        w.setnchannels(ch)
        w.setsampwidth(bits // 8)
        w.setframerate(rate)
        align = ch * bits // 8
        rest = b""
        while True:
            block = p.stdout.read(1 << 20)
            if not block:
                break
            block = rest + block
            cut = len(block) - len(block) % align
            w.writeframesraw(block[:cut])
            rest = block[cut:]
            frames += cut // align
    finally:
        w.close()
        err = p.stderr.read().decode("utf-8", "replace")
        p.wait()
        p.stdout.close()
        p.stderr.close()
    if p.returncode != 0:
        raise AudioError("ffmpeg : %s" % err.strip()[:400])
    with open(dst, "rb") as f:
        os.fsync(f.fileno()) if hasattr(os, "fsync") else None
    return {"frames": frames, "duration": frames / float(rate), "bits": bits, "rate": rate,
            "channels": ch, "dither": bool(need_dither), "gapless": gapless}


_SOXR = {}


def _has_soxr(exe):
    if exe not in _SOXR:
        try:
            out = subprocess.run([exe, "-hide_banner", "-buildconf"], capture_output=True, text=True, timeout=10).stdout
            _SOXR[exe] = "--enable-libsoxr" in out
        except (OSError, subprocess.SubprocessError):
            _SOXR[exe] = False
    return _SOXR[exe]


def transcode_generic(src, dst, fmt, extra=()):
    """AIFF ou FLAC via ffmpeg (pas de souci d'en-tête pour ces formats)."""
    exe = _need(compat.ffmpeg_path())
    cmd = [exe, "-v", "error", "-nostdin", "-y", "-i", src, "-map", "0:a:0"] + list(extra) + ["-f", fmt, dst]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise AudioError("ffmpeg : %s" % r.stderr.strip()[:400])
    return dst


def measure_loudness(path):
    """Renvoie {'lufs': intégrée, 'lra': plage, 'peak_dbtp': crête vraie}."""
    exe = _need(compat.ffmpeg_path())
    r = subprocess.run([exe, "-hide_banner", "-nostats", "-nostdin", "-i", path, "-map", "0:a:0",
                        "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=600)
    txt = r.stderr
    tail = txt[txt.rfind("Summary:"):] if "Summary:" in txt else txt
    m_i = re.search(r"I:\s+(-?[\d.]+|-inf)\s+LUFS", tail)
    m_lra = re.search(r"LRA:\s+(-?[\d.]+)\s+LU", tail)
    m_p = re.search(r"Peak:\s+(-?[\d.]+|-inf)\s+dBFS", tail)
    if not m_i:
        raise AudioError("mesure impossible : %s" % txt.strip()[-300:])

    def f(m):
        if not m:
            return None
        return float("-inf") if m.group(1) == "-inf" else float(m.group(1))
    return {"lufs": f(m_i), "lra": f(m_lra), "peak_dbtp": f(m_p)}


def decode_mono_envelope(path, rate=11025, seconds=None, gapless="ffmpeg"):
    """Décode en mono 16 bits à basse fréquence, pour mesurer un décalage
    entre deux fichiers par corrélation."""
    exe = _need(compat.ffmpeg_path())
    cmd = [exe, "-v", "error", "-nostdin"]
    if gapless == "brut":
        cmd += ["-flags2", "+skip_manual"]
    cmd += ["-i", path, "-map", "0:a:0", "-ac", "1", "-ar", str(rate)]
    if seconds:
        cmd += ["-t", str(seconds)]
    cmd += ["-f", "s16le", "-"]
    r = subprocess.run(cmd, capture_output=True, timeout=300)
    if r.returncode != 0:
        raise AudioError(r.stderr.decode("utf-8", "replace")[:300])
    import array
    a = array.array("h")
    a.frombytes(r.stdout[:len(r.stdout) - len(r.stdout) % 2])
    if struct.pack("=h", 1) != struct.pack("<h", 1):
        a.byteswap()
    return a


def _xcorr_best(a, b, start, win, lags, step=1):
    best, best_lag = None, 0
    for lag in lags:
        off = start + lag
        if off < 0 or off + win > len(b) or start + win > len(a):
            continue
        s = 0
        for i in range(0, win, step):
            s += a[start + i] * b[off + i]
        if best is None or s > best:
            best, best_lag = s, lag
    return best_lag


def measure_offset_ms(ref_path, other_path, rate=8000, seconds=30, max_ms=200,
                      gapless_ref="ffmpeg", gapless_other="ffmpeg"):
    """Décalage (ms) de other par rapport à ref, par corrélation croisée.
    Positif : le contenu de other arrive plus tard. Deux passes : grossière
    à 1 kHz (moyenne de 8 échantillons), puis fine à 8 kHz autour du pic.
    Précision : 0,125 ms."""
    a = decode_mono_envelope(ref_path, rate, seconds, gapless_ref)
    b = decode_mono_envelope(other_path, rate, seconds, gapless_other)
    n = min(len(a), len(b))
    if n < rate * 2:
        raise AudioError("extraits trop courts")
    k = 8
    ca = [sum(a[i:i + k]) for i in range(0, n - k, k)]
    cb = [sum(b[i:i + k]) for i in range(0, n - k, k)]
    crate = rate // k
    cmax = int(max_ms * crate / 1000) + 1
    cstart = min(len(ca) // 4, crate * 4) + cmax
    cwin = min(crate * 6, len(ca) - cstart - cmax - 1)
    coarse = _xcorr_best(ca, cb, cstart, cwin, range(-cmax, cmax + 1))
    fstart = cstart * k
    fwin = min(rate * 3, n - fstart - (abs(coarse) + 2) * k - 1)
    fine = _xcorr_best(a, b, fstart, fwin, range(coarse * k - 2 * k, coarse * k + 2 * k + 1), step=2)
    return fine * 1000.0 / rate
