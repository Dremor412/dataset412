#!/usr/bin/env python3
# Génère des signaux de test représentatifs du matériau cible
# (prises naturalistes, textures, transitoires) pour éprouver la transparence.
# SPDX-License-Identifier: GPL-3.0-or-later
import os, sys
import numpy as np
import soundfile as sf

OUT = os.path.join(os.path.dirname(__file__), "out", "signals")
os.makedirs(OUT, exist_ok=True)

def save(name, x, sr, subtype="FLOAT"):
    x = np.asarray(x, dtype=np.float32)
    peak = np.max(np.abs(x)) or 1.0
    x = 0.89 * x / peak  # marge sous 0 dBFS
    sf.write(os.path.join(OUT, name), x.T if x.ndim > 1 else x, sr, subtype=subtype)
    print(f"  {name:28s} {sr} Hz  {x.shape}")

def sine(f, dur, sr):
    t = np.arange(int(dur*sr))/sr
    return np.sin(2*np.pi*f*t)

def main():
    print("Génération des signaux de test ->", OUT)

    # 1) Sinus pur — révèle la phasiness / l'étalement spectral.
    save("sine_440.wav", sine(440, 2.0, 48000), 48000)

    # 2) Sweep log — révèle les artefacts dépendants de la fréquence.
    sr = 48000; dur = 3.0
    t = np.arange(int(dur*sr))/sr
    f0, f1 = 50.0, 18000.0
    k = (f1/f0)**(1/dur)
    phase = 2*np.pi*f0*(k**t - 1)/np.log(k)
    save("sweep.wav", np.sin(phase), sr)

    # 3) Transitoires — clics espacés : teste la préservation (pas, impacts, gouttes).
    sr = 48000
    x = np.zeros(int(2.0*sr))
    for i in range(10):
        n = int((0.1 + i*0.18)*sr)
        # clic = impulsion filtrée (burst court)
        L = 60
        env = np.exp(-np.arange(L)/8.0)
        click = env*np.sin(2*np.pi*3000*np.arange(L)/sr)
        x[n:n+L] += click
    save("transients.wav", x, sr)

    # 4) Texture de bruit — bruit filtré en bandes : le piège « métallique/aquatique ».
    sr = 48000
    n = int(3.0*sr)
    rng = np.random.default_rng(1)
    w = rng.standard_normal(n)
    # filtrage passe-bande simple par FFT (800–4000 Hz) + un peu de large bande
    X = np.fft.rfft(w)
    freqs = np.fft.rfftfreq(n, 1/sr)
    band = ((freqs > 800) & (freqs < 4000)).astype(float)
    band += 0.15  # résidu large bande
    x = np.fft.irfft(X*band, n=n)
    save("noise_texture.wav", x, sr)

    # 5) Mix naturaliste — harmonique + texture + transitoires (le cas réel).
    sr = 48000
    dur = 3.0
    tone = 0.6*(sine(220,dur,sr)+0.5*sine(440,dur,sr)+0.25*sine(660,dur,sr))
    tex = 0.25*np.interp(np.linspace(0,1,int(dur*sr)),
                         np.linspace(0,1,len(x)), x[:len(x)])
    trans = np.zeros(int(dur*sr))
    for i in range(6):
        p = int((0.3+i*0.45)*sr); L=80
        trans[p:p+L] += np.exp(-np.arange(L)/10.0)*np.sin(2*np.pi*1500*np.arange(L)/sr)
    save("mix.wav", tone+tex+trans, sr)

    # 6) Stéréo — teste la cohérence d'image (pan + léger décalage).
    sr = 48000
    l = sine(330, 2.0, sr)
    r = np.roll(sine(330, 2.0, sr), 7)  # micro-délai -> image
    save("stereo.wav", np.vstack([l, r]), sr)

    # 7) Taux élevé — vérifie la gestion 96k.
    save("sine_96k.wav", sine(1000, 1.0, 96000), 96000)
    # 8) 44.1k.
    save("sine_44k.wav", sine(1000, 1.0, 44100), 44100)

    print("OK")

if __name__ == "__main__":
    main()
