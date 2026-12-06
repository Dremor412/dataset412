# Tests & mesures

Scripts Python (numpy, scipy, soundfile, matplotlib) pour éprouver la **transparence**.

```sh
pip install numpy scipy soundfile matplotlib
python3 gen_signals.py          # -> out/signals/*.wav (signaux de test)
```

## Signaux (représentatifs du matériau cible)

| fichier | contenu | ce qu'il révèle |
|---|---|---|
| `sine_440.wav` | sinus pur | phasiness, lobes/sidebands |
| `sweep.wav` | balayage log 50→18 k | artefacts dépendant de la fréquence |
| `transients.wav` | clics espacés | préservation des attaques (pas, gouttes) |
| `noise_texture.wav` | bruit filtré en bande | smear « métallique/aquatique » |
| `mix.wav` | harmonique + texture + transitoires | cas naturaliste réel |
| `stereo.wav` | source stéréo | cohérence d'image |
| `sine_96k.wav`, `sine_44k.wav` | 96 k / 44,1 k | gestion des taux |

## Mesures

```sh
# null-test : traiter à ratio 1 doit redonner l'entrée (haut = transparent)
../build/tsstretch out/signals/sine_440.wav /tmp/o.wav --engine pv --time 1.0
python3 measure.py null out/signals/sine_440.wav /tmp/o.wav

# spectrogramme
python3 measure.py spec out/signals/mix.wav /tmp/mix.png "mon titre"
```

## A/B entre moteurs

```sh
python3 ab_compare.py SIGNAL.wav RATIO [--engines rubberband,pv,sms] [--pitch S] [--fmax Hz]
# -> out/ab/<signal>_x<ratio>/compare.png  (planche de spectrogrammes)
#    + tableau de métriques (pureté tonale, transitoires, planéité, RMS)
```

Les métriques sont **intrinsèques** (pas de vérité terrain pour un signal étiré) :
- *tonal(dB)* : énergie aux pics nets / reste — chute = phasiness.
- *transit.* : pente d'attaque médiane — grand = transitoires nets.
- *flatness* : planéité spectrale — pour une texture, rester proche de l'original.
- *rms(dB)* : niveau — doit être conservé.

Sortie ignorée par git (`out/`).
