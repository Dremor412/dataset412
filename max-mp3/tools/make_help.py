#!/usr/bin/env python3
"""Génère help/mp3encode~.maxhelp et help/mp3decode~.maxhelp.

    python3 tools/make_help.py

Patch : source (boucle de batterie ou micro) -> mp3encode~ 32 -> matrix~ 32 32
(remappage des bandes, comme dans la vidéo de littlescale) -> mp3decode~ -> sortie.
"""
import json
import os

boxes, lines = [], []
_n = [0]


def box(maxclass, rect, text=None, ins=1, outs=0, outtype=None, **extra):
    _n[0] += 1
    oid = "obj-%d" % _n[0]
    b = {"id": oid, "maxclass": maxclass, "numinlets": ins, "numoutlets": outs,
         "patching_rect": list(rect)}
    if text is not None:
        b["text"] = text
    if outs:
        b["outlettype"] = outtype if outtype is not None else [""] * outs
    b.update(extra)
    boxes.append({"box": b})
    return oid


def obj(text, x, y, w=None, ins=1, outs=1, outtype=None):
    return box("newobj", (x, y, w or max(40, 7 * len(text) + 14), 22), text, ins, outs, outtype)


def msg(text, x, y, w=None):
    return box("message", (x, y, w or max(30, 7 * len(text) + 14), 22), text, 2, 1, [""])


def comment(text, x, y, w=300, h=20, **kw):
    return box("comment", (x, y, w, h), text, 1, 0, **kw)


def attrui(attr, x, y, w=210):
    return box("attrui", (x, y, w, 22), None, 1, 1, [""], attr=attr, parameter_enable=0)


def toggle(x, y):
    return box("toggle", (x, y, 24, 24), None, 1, 1, ["int"], parameter_enable=0)


def line(src, so, dst, di):
    lines.append({"patchline": {"source": [src, so], "destination": [dst, di]}})


SIG = ["signal"]

# titre
comment("mp3encode~ / mp3decode~", 20, 12, 400, 30, fontsize=20.0, fontface=1)
comment("Codec type MP3 temps réel : on manipule le domaine compressé (32 sous-bandes x 18 raies MDCT "
        "quantifiées). Tout ce qui se passe entre les deux objets s'entend comme un MP3 abîmé.",
        20, 44, 900, 34)

# source sonore
lb = obj("loadbang", 20, 90, outs=1, outtype=["bang"])
m_loop = msg("loop 1, startloop", 20, 120)
buf = obj("buffer~ mp3demo drumLoop.aif", 160, 90, ins=1, outs=2, outtype=["float", "bang"])
s1 = obj("sig~ 1", 20, 150, outs=1, outtype=SIG)
grv = obj("groove~ mp3demo", 20, 180, ins=3, outs=2, outtype=["signal", "signal"])
adc = obj("adc~ 1", 160, 180, outs=1, outtype=SIG)
comment("source : 1 = boucle, 2 = micro", 250, 150, 220)
src_tog = box("number", (160, 150, 50, 22), None, 1, 2, ["", "bang"], minimum=1, maximum=2,
              parameter_enable=0)
sel = obj("selector~ 2 1", 20, 215, ins=3, outs=1, outtype=SIG)
line(lb, 0, m_loop, 0)
line(m_loop, 0, grv, 0)
line(s1, 0, grv, 0)
line(grv, 0, sel, 1)
line(adc, 0, sel, 2)
line(src_tog, 0, sel, 0)

# encodeur
enc = obj("mp3encode~ 32", 20, 300, 420, ins=1, outs=32, outtype=SIG * 32)
line(sel, 0, enc, 0)

# réglages de compression
comment("réglages de compression (attributs)", 480, 90, 260, fontface=1)
attrs = ["bitrate", "lowpass", "mask", "ath", "sfscale", "psy", "reservoir", "bypass", "freeze"]
for i, a in enumerate(attrs):
    u = attrui(a, 480, 115 + 26 * i)
    line(u, 0, enc, 0)
m_br = []
for i, v in enumerate([8, 16, 32, 64, 128, 320]):
    m = msg("bitrate %d" % v, 700 + (i % 3) * 80, 115 + (i // 3) * 26, 75)
    line(m, 0, enc, 0)
m_info = msg("info", 700, 175)
m_reset = msg("reset", 745, 175)
line(m_info, 0, enc, 0)
line(m_reset, 0, enc, 0)
comment("info : bits utilisés, réservoir, gain global... dans la console", 700, 200, 250, 34)
comment("mask : + = plus de bruit autorisé\nath : + = on jette plus de raies faibles\n"
        "psy 0 : gain global seul (bruit plat)\nfreeze : répète le dernier granule",
        700, 240, 260, 70)

# remappage des bandes (matrix~)
comment("remappage des bandes", 480, 360, 200, fontface=1)
m_clear = msg("clear", 480, 385)
b_id = box("button", (540, 385, 22, 22), None, 1, 1, ["bang"], parameter_enable=0)
comment("identité", 565, 385, 70)
b_rev = box("button", (640, 385, 22, 22), None, 1, 1, ["bang"], parameter_enable=0)
comment("inverse", 665, 385, 60)
b_rnd = box("button", (730, 385, 22, 22), None, 1, 1, ["bang"], parameter_enable=0)
comment("hasard", 755, 385, 60)
n_shift = box("number", (820, 385, 50, 22), None, 1, 2, ["", "bang"], parameter_enable=0)
comment("décalage", 875, 385, 70)

mtx = obj("matrix~ 32 32", 20, 450, 420, ins=32, outs=33, outtype=SIG * 32 + ["list"])
for k in range(32):
    line(enc, k, mtx, k)

# identité au chargement
t_id = obj("t b b", 540, 415, ins=1, outs=2, outtype=["bang", "bang"])
uzi_id = obj("uzi 32 0", 540, 440, ins=2, outs=3, outtype=["bang", "bang", "int"])
m_id = msg("$1 $1 1.", 540, 465)
line(lb, 0, t_id, 0)
line(b_id, 0, t_id, 0)
line(t_id, 1, m_clear, 0)
line(t_id, 0, uzi_id, 0)
line(uzi_id, 2, m_id, 0)
line(m_id, 0, mtx, 0)
line(m_clear, 0, mtx, 0)

# inverse : bande i -> 31 - i
t_rev = obj("t b b", 640, 415, ins=1, outs=2, outtype=["bang", "bang"])
uzi_rev = obj("uzi 32 0", 640, 440, ins=2, outs=3, outtype=["bang", "bang", "int"])
t_ri = obj("t i i", 640, 465, ins=1, outs=2, outtype=["int", "int"])
e_rev = obj("!- 31", 680, 490, ins=2, outs=1, outtype=["int"])
p_rev = obj("pack i i 1.", 640, 515, ins=3, outs=1)
line(b_rev, 0, t_rev, 0)
line(t_rev, 1, m_clear, 0)
line(t_rev, 0, uzi_rev, 0)
line(uzi_rev, 2, t_ri, 0)
line(t_ri, 1, e_rev, 0)
line(e_rev, 0, p_rev, 1)
line(t_ri, 0, p_rev, 0)
line(p_rev, 0, mtx, 0)

# hasard : chaque bande vers une sortie aléatoire
t_rnd = obj("t b b", 730, 415, ins=1, outs=2, outtype=["bang", "bang"])
uzi_rnd = obj("uzi 32 0", 730, 440, ins=2, outs=3, outtype=["bang", "bang", "int"])
t_ii = obj("t i b", 730, 465, ins=1, outs=2, outtype=["int", "bang"])
rnd = obj("random 32", 790, 490, ins=2, outs=1, outtype=["int"])
pk = obj("pack i i 1.", 730, 515, ins=3, outs=1)
line(b_rnd, 0, t_rnd, 0)
line(t_rnd, 1, m_clear, 0)
line(t_rnd, 0, uzi_rnd, 0)
line(uzi_rnd, 2, t_ii, 0)
line(t_ii, 1, rnd, 0)
line(rnd, 0, pk, 1)
line(t_ii, 0, pk, 0)
line(pk, 0, mtx, 0)

# décalage : bande i -> i + n (les bandes sorties du spectre disparaissent)
t_sh = obj("t b i b", 820, 415, ins=1, outs=3, outtype=["bang", "int", "bang"])
uzi_sh = obj("uzi 32 0", 820, 440, ins=2, outs=3, outtype=["bang", "bang", "int"])
t_si = obj("t i i", 820, 465, ins=1, outs=2, outtype=["int", "int"])
e_sh = obj("+ 0", 860, 490, ins=2, outs=1, outtype=["int"])
p_sh = obj("pack i i 1.", 820, 515, ins=3, outs=1)
line(n_shift, 0, t_sh, 0)
line(t_sh, 2, m_clear, 0)
line(t_sh, 1, e_sh, 1)
line(t_sh, 0, uzi_sh, 0)
line(uzi_sh, 2, t_si, 0)
line(t_si, 1, e_sh, 0)
line(e_sh, 0, p_sh, 1)
line(t_si, 0, p_sh, 0)
line(p_sh, 0, mtx, 0)

# décodeur et sortie
dec = obj("mp3decode~ 32", 20, 560, 420, ins=32, outs=1, outtype=SIG)
for k in range(32):
    line(mtx, k, dec, k)
m_lat = msg("latency", 460, 560)
line(m_lat, 0, dec, 0)
gain = box("live.gain~", (20, 600, 48, 136), None, 2, 5, ["signal", "signal", "", "float", "list"],
           parameter_enable=1,
           saved_attribute_attributes={"valueof": {"parameter_longname": "mp3 gain",
                                                   "parameter_shortname": "gain",
                                                   "parameter_type": 0, "parameter_mmin": -70.0,
                                                   "parameter_mmax": 6.0,
                                                   "parameter_initial": [-12.0],
                                                   "parameter_initial_enable": 1,
                                                   "parameter_unitstyle": 4}},
           varname="mp3gain")
line(dec, 0, gain, 0)
line(dec, 0, gain, 1)
dac = box("ezdac~", (20, 750, 45, 45), None, 2, 0)
line(gain, 0, dac, 0)
line(gain, 1, dac, 1)
spec = box("spectroscope~", (100, 600, 340, 136), None, 2, 1, ["float"])
line(dec, 0, spec, 0)
comment("latence totale : 2208 échantillons (50 ms à 44,1 kHz)", 100, 745, 340)
comment("Astuces : [*~] sur une bande = égaliseur dans le domaine compressé ; [delay~ 576] sur "
        "une bande = granule en retard ; [sah~] / freeze = gel spectral ; inverser le signe des "
        "raies = repliement. Pour la stéréo : une paire encodeur/décodeur par canal.",
        480, 560, 470, 80)

patch = {
    "patcher": {
        "fileversion": 1,
        "appversion": {"major": 8, "minor": 6, "revision": 0, "architecture": "x64", "modernui": 1},
        "classnamespace": "box",
        "rect": [80.0, 80.0, 980.0, 820.0],
        "openrect": [0.0, 0.0, 0.0, 0.0],
        "bglocked": 0,
        "openinpresentation": 0,
        "default_fontsize": 12.0,
        "default_fontface": 0,
        "default_fontname": "Arial",
        "gridonopen": 1,
        "gridsize": [15.0, 15.0],
        "gridsnaponopen": 1,
        "objectsnaponopen": 1,
        "statusbarvisible": 2,
        "toolbarvisible": 1,
        "boxes": boxes,
        "lines": lines,
        "dependency_cache": [],
        "autosave": 0,
    }
}

here = os.path.dirname(os.path.abspath(__file__))
for name in ("mp3encode~", "mp3decode~"):
    path = os.path.join(here, "..", "help", name + ".maxhelp")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(patch, f, indent="\t", ensure_ascii=False)
    print("écrit", os.path.normpath(path))
