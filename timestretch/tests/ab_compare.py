#!/usr/bin/env python3
# Harnais A/B : lance les moteurs sur un signal à un ratio donné, produit
# une planche de spectrogrammes + des métriques de transparence.
# Réutilisable pour tous les moteurs (rubberband / pv / sms).
#
#   python3 tests/ab_compare.py SIGNAL.wav RATIO [--engines rubberband,pv,sms] [--pitch S]
#
# SPDX-License-Identifier: GPL-3.0-or-later
import os, sys, subprocess, argparse
import numpy as np
import soundfile as sf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from scipy.signal import spectrogram

HERE = os.path.dirname(__file__)
ROOT = os.path.dirname(HERE)
BIN  = os.path.join(ROOT, "build", "tsstretch")

def load_mono(path):
    x, sr = sf.read(path, always_2d=True)
    return x.mean(axis=1), sr

def run_engine(engine, inp, outp, ratio, pitch):
    cmd = [BIN, inp, outp, "--engine", engine, "--time", str(ratio)]
    if pitch: cmd += ["--pitch", str(pitch)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr)

# ---- métriques intrinsèques (pas de vérité terrain pour un signal étiré) ----

def tonal_purity_db(x, sr):
    """Rapport énergie aux pics spectraux nets / reste. Chute = phasiness/sidebands."""
    X = np.abs(np.fft.rfft(x*np.hanning(len(x))))**2
    if X.sum() <= 0: return 0.0
    # pics = bins locaux dominants
    k = np.argsort(X)[::-1]
    top = X[k[:20]].sum()
    rest = X.sum() - top
    return 10*np.log10((top+1e-20)/(rest+1e-20))

def transient_sharpness(x, sr):
    """Médiane de la pente d'attaque des pics d'enveloppe (plus grand = plus net)."""
    env = np.abs(x)
    # enveloppe lissée courte
    w = max(1, int(sr*0.001))
    env = np.convolve(env, np.ones(w)/w, mode="same")
    thr = env.max()*0.3
    peaks = np.where((env[1:-1] > thr) & (env[1:-1] >= env[2:]) & (env[1:-1] > env[:-2]))[0]+1
    slopes = []
    L = int(sr*0.005)
    for p in peaks:
        a = max(0, p-L)
        slopes.append((env[p]-env[a])/(L+1e-9))
    return float(np.median(slopes)) if slopes else 0.0

def spectral_flatness(x, sr):
    """Planéité spectrale (0..1). Pour une texture de bruit, doit rester haute."""
    X = np.abs(np.fft.rfft(x))**2 + 1e-12
    gm = np.exp(np.mean(np.log(X)))
    am = np.mean(X)
    return float(gm/am)

def metrics(x, sr):
    return dict(tonal_db=tonal_purity_db(x,sr),
                trans=transient_sharpness(x,sr),
                flat=spectral_flatness(x,sr),
                rms_db=20*np.log10(np.sqrt(np.mean(x**2))+1e-20))

def spec_ax(ax, x, sr, title, fmax=None):
    f,t,S = spectrogram(x, sr, nperseg=2048, noverlap=1536, scaling="spectrum")
    SdB = 10*np.log10(S+1e-12)
    ax.pcolormesh(t,f,SdB, shading="auto", vmin=SdB.max()-90, vmax=SdB.max(), cmap="magma")
    if fmax: ax.set_ylim(0,fmax)
    ax.set_title(title, fontsize=9); ax.set_ylabel("Hz", fontsize=7)
    ax.tick_params(labelsize=6)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("signal")
    ap.add_argument("ratio", type=float)
    ap.add_argument("--engines", default="rubberband")
    ap.add_argument("--pitch", default=None)
    ap.add_argument("--fmax", type=float, default=None)
    args = ap.parse_args()

    engines = [e.strip() for e in args.engines.split(",") if e.strip()]
    name = os.path.splitext(os.path.basename(args.signal))[0]
    outdir = os.path.join(HERE, "out", "ab", f"{name}_x{args.ratio:g}")
    os.makedirs(outdir, exist_ok=True)

    xo, sr = load_mono(args.signal)
    rows = [("original", xo, sr)]
    print(f"\n=== {name}  ratio x{args.ratio:g}  pitch={args.pitch or 0} ===")
    print(f"{'moteur':12s} {'tonal(dB)':>10s} {'transit.':>9s} {'flatness':>9s} {'rms(dB)':>8s}")
    mo = metrics(xo, sr)
    print(f"{'(original)':12s} {mo['tonal_db']:10.1f} {mo['trans']:9.4f} {mo['flat']:9.4f} {mo['rms_db']:8.1f}")
    for eng in engines:
        outp = os.path.join(outdir, f"{eng}.wav")
        ok, log = run_engine(eng, args.signal, outp, args.ratio, args.pitch)
        if not ok:
            print(f"{eng:12s}  INDISPONIBLE ({log.strip().splitlines()[-1][:60] if log.strip() else '?'})")
            continue
        x, s = load_mono(outp)
        m = metrics(x, s)
        print(f"{eng:12s} {m['tonal_db']:10.1f} {m['trans']:9.4f} {m['flat']:9.4f} {m['rms_db']:8.1f}")
        rows.append((eng, x, s))

    n = len(rows)
    fig, axes = plt.subplots(n, 1, figsize=(10, 2.3*n))
    if n == 1: axes = [axes]
    for ax,(lbl,x,s) in zip(axes, rows):
        spec_ax(ax, x, s, f"{name}  —  {lbl}", fmax=args.fmax)
    axes[-1].set_xlabel("temps (s)")
    fig.suptitle(f"A/B  {name}  ×{args.ratio:g}" + (f"  pitch {args.pitch}" if args.pitch else ""), fontsize=11)
    fig.tight_layout(rect=[0,0,1,0.98])
    png = os.path.join(outdir, "compare.png")
    fig.savefig(png, dpi=100); plt.close(fig)
    print("planche ->", png)

if __name__ == "__main__":
    main()
