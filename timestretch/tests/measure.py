#!/usr/bin/env python3
# Mesures de transparence : null-test, corrélation, spectrogrammes.
# SPDX-License-Identifier: GPL-3.0-or-later
import sys, os
import numpy as np
import soundfile as sf

def load_mono(path):
    x, sr = sf.read(path, always_2d=True)
    return x.mean(axis=1), sr  # somme mono pour l'analyse

def best_align(a, b, max_lag=50000):
    """Décalage entier qui maximise la corrélation (b vs a).
    max_lag large : certains moteurs (Bungee) ont une latence > 9000 images."""
    n = min(len(a), len(b))
    a = a[:n]; b = b[:n]
    best, blag = -1e9, 0
    # recherche grossière par FFT-corr sur une fenêtre
    L = min(n, 1<<17)
    fa = np.fft.rfft(a[:L], 2*L); fb = np.fft.rfft(b[:L], 2*L)
    # Convention : lag > 0 => b est en retard de `lag` images sur a (b[lag:] s'aligne sur a).
    corr = np.fft.irfft(fb*np.conj(fa))
    lags = np.argmax(np.abs(corr))
    lag = lags if lags < L else lags-2*L
    if abs(lag) > max_lag: lag = 0
    return int(lag)

def null_test(ref_path, test_path):
    a, sra = load_mono(ref_path)
    b, srb = load_mono(test_path)
    assert sra == srb, f"SR différents {sra} vs {srb}"
    lag = best_align(a, b)
    if lag > 0:   b = b[lag:]
    elif lag < 0: a = a[-lag:]
    n = min(len(a), len(b))
    a = a[:n]; b = b[:n]
    # gain optimal (moindres carrés) pour isoler la différence non-linéaire
    g = np.dot(a, b) / (np.dot(a, a) + 1e-20)
    resid = b - g*a
    def db(x):
        r = np.sqrt(np.mean(x**2)) + 1e-20
        return 20*np.log10(r)
    corr = np.corrcoef(a, b)[0,1]
    return {
        "lag": lag, "gain": g, "corr": corr,
        "rms_ref_db": db(a), "rms_resid_db": db(resid),
        "null_depth_db": db(a) - db(resid),  # profondeur de nullité (plus grand = plus transparent)
        "n": n, "sr": sra,
    }

def spectrogram_png(path, png, title=None, nfft=2048, fmax=None):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from scipy.signal import spectrogram
    x, sr = load_mono(path)
    f, t, Sxx = spectrogram(x, sr, nperseg=nfft, noverlap=nfft*3//4, scaling="spectrum")
    S = 10*np.log10(Sxx + 1e-12)
    plt.figure(figsize=(9,4))
    plt.pcolormesh(t, f, S, shading="auto", vmin=S.max()-90, vmax=S.max(), cmap="magma")
    if fmax: plt.ylim(0, fmax)
    plt.ylabel("Hz"); plt.xlabel("s")
    plt.title(title or os.path.basename(path))
    plt.colorbar(label="dB")
    plt.tight_layout(); plt.savefig(png, dpi=96); plt.close()
    return png

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "null"
    if cmd == "null":
        r = null_test(sys.argv[2], sys.argv[3])
        print(f"  corr={r['corr']:.6f}  gain={r['gain']:.4f}  lag={r['lag']}  "
              f"null_depth={r['null_depth_db']:.1f} dB  resid={r['rms_resid_db']:.1f} dBFS")
    elif cmd == "spec":
        png = spectrogram_png(sys.argv[2], sys.argv[3],
                              title=sys.argv[4] if len(sys.argv)>4 else None)
        print("écrit", png)
