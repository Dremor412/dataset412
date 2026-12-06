<div align="center">

# timestretch

**Time-stretch & pitch-shift transparents — pour Max/MSP (temps réel) et en rendu fichier (offline).**
Quatre moteurs comparables en A/B, pensés pour les prises naturalistes, les textures et le son de slow-motion.

</div>

---

## En deux mots

Un cœur DSP C++ unique, derrière une interface commune, exposé de deux façons :

- **`tsstretch` (ligne de commande)** — WAV → WAV, 44,1 k → 96 k, mono/stéréo, ratios
  jusqu'à l'extrême (slow-mo). C'est ici qu'on obtient la **meilleure qualité** (offline).
- **`tsstretch~` (external Max/MSP)** — **pitch-shift temps réel** transparent dans un patch.

Et **quatre moteurs**, parce qu'aucun algorithme n'est optimal partout :

| moteur | ce que c'est | fort sur | faible sur |
|---|---|---|---|
| **`rubberband`** | Rubber Band R3 « Finer » (référence open source proche d'élastique) | tout-terrain : mixes, voix, transitoires nets | léger lissage du bruit, −1,5 dB sur le bruit |
| **`pv`** | phase vocoder maison + **phase-locking identité** + transitoires | **transparence tonale**, quasi parfait à ratio 1 | strie un peu le bruit (comme tout PV) |
| **`sms`** | **sinus + bruit + transitoires** (modèle maison) | **textures & slow-mo extrême** : le bruit reste dense, niveau exact | pas une identité à l'unité ; transitoires purs un peu épais |
| **`bungee`** | Bungee (Parabola Research) — phase vocoder adaptatif, time+pitch natif, MPL-2.0 | **pureté tonale** (mix, balayages) ; lecture à l'envers / vitesse nulle possible | ~−3 dB sur le bruit large bande ; crêtes qui dépassent 1,0 (overshoot, non écrêté en float) ; latence ~200 ms |

> **Honnêteté** : battre zplane élastique Pro *from scratch* n'est pas réaliste. Ici,
> `rubberband` (R3) et `bungee` sont deux **références open source** qui l'égalent/l'approchent,
> et `pv`/`sms` sont un banc d'expérimentation de l'idée « éviter la répétition de grain /
> interpoler entre grains », **mesuré en continu** contre ces références. `sms` gagne
> réellement sur les textures, `bungee` sur la pureté tonale (voir plus bas).

## « Interpolation entre grains » — ce que ça veut dire ici

La *répétition de grain* est un artefact des approches **temporelles** (granulaire, SOLA) :
on recolle des bouts de forme d'onde. Les moteurs d'ici sont **spectraux** : ils
*resynthétisent* le son, il n'y a pas de grain à répéter.

Ton idée d'interpoler entre grains se traduit, côté spectral, par :
- **`pv`** : propagation de phase + **phase-locking identité (Laroche–Dolson)** — on garde
  la cohérence verticale des composantes, ce qui tue la « phasiness » (le son « sous l'eau »).
- **`sms`** : on sépare chaque trame en **sinusoïdes** (pics nets), **bruit** (le reste) et
  **transitoires**, puis on les étire *différemment*. Les sinusoïdes sont des trajectoires
  lisses interpolées dans le temps ; le **bruit est régénéré à phase aléatoire** (il reste du
  bruit, dense, au lieu de se figer en stries métalliques) ; les **transitoires** sont
  reproduits de façon cohérente (attaques nettes). C'est exactement le gain visé sur les textures.

## Démarrer (CLI)

```sh
cd timestretch
cmake -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build
```

Aucune dépendance système : Rubber Band est compilé en un seul fichier (FFT + resampler
intégrés), l'I/O WAV et le FFT des moteurs maison sont autonomes.

```sh
# Slow-mo ×4 d'une texture, moteur SMS (le plus naturel sur le bruit)
./build/tsstretch prise.wav slowmo.wav --engine sms --time 4.0

# +7 demi-tons, durée inchangée, en préservant les formants (voix)
./build/tsstretch voix.wav voix_haut.wav --pitch +7 --formant-preserve on

# Deux fois plus lent, moteur transparent pv
./build/tsstretch amb.wav amb_lent.wav --tempo 0.5 --engine pv
```

### Options

| option | effet |
|---|---|
| `--engine rubberband\|pv\|sms\|bungee` | choix du moteur (défaut `rubberband`) |
| `--time R` | ratio de **durée** (2 = deux fois plus long / slow-mo) |
| `--tempo T` | facteur de **vitesse** (0.5 = deux fois plus lent) = `1/time` |
| `--pitch S` | transposition en **demi-tons** (`+7`, `-12`, flottant accepté) |
| `--pitch-scale X` | multiplicateur de fréquence (2 = +1 octave) |
| `--formant-preserve on\|off` | préserver les formants (voix) |
| `--transient sharp\|mixed\|smooth` | gestion des transitoires |
| `--quality finer\|fast` | qualité (moteur de référence) |
| `--stereo coherent\|independent` | image stéréo |
| `--format f32\|i16\|i24\|i32` | format de sortie (défaut float 32 bits) |

## Dans Max/MSP (temps réel)

`tsstretch~` est un **pitch-shifter temps réel** (durée inchangée) — voir
[`max/BUILD-MAX.md`](max/BUILD-MAX.md) pour compiler l'external (Mac/Windows).

```
[adc~ 1 2] → [tsstretch~ 2] → [dac~ 1 2]
             messages : pitch <demi-tons>, formant 0/1
```

Pourquoi pas de time-stretch temps réel ? Étirer la **durée** d'un flux live n'a pas de
sens physique (on ne crée pas de temps). Le time-stretch / slow-mo se fait sur **fichiers**
avec le CLI ci-dessus, qui partage exactement le même cœur DSP.

## Résultats mesurés

Protocole et scripts : [`tests/`](tests/) (signaux de test, null-test, spectrogrammes, A/B).

**Null-test à ratio 1,0** (profondeur de nullité ; plus haut = plus transparent à l'unité) :

| signal | rubberband | pv | sms | bungee |
|---|---|---|---|---|
| sinus | 45 dB | **258 dB** | 31 dB | 55 dB |

- **`pv`** est *quasi parfaitement transparent* à l'unité (reconstruction ~sans perte).
- **`bungee`** nulle à 55 dB une fois sa **latence (~9 700 images, ~200 ms à 48 k)** compensée —
  très transparent pour un moteur de resynthèse. ⚠️ Mesuré sans compensation de latence, son null
  s'effondre (signaux décalés = décorrélés) : c'est un artefact de mesure, pas du moteur.
- **`sms`** a un null **bas par conception** : c'est un modèle de *resynthèse* (il reconstruit
  le bruit — forme d'onde différente, spectre identique). Son null bas ne veut pas dire
  « mauvais » : il veut dire « ce n'est pas un bypass ». Son intérêt se voit **en étirant**.

**A/B étirement ×4** sur le matériau cible (`tests/ab_compare.py`, métriques intrinsèques —
pureté *tonal* haut = net ; *flat.* proche de l'original = peu de smear sur le bruit ;
*rms* = niveau conservé). Meilleur de chaque ligne en gras :

| signal | métrique | original | rubberband | pv | sms | bungee |
|---|---|---|---|---|---|---|
| **texture bruit** | flat. | 0,113 | 0,105 | 0,109 | **0,113** | 0,110 |
|  | rms (dB) | −15,7 | −16,8 | −17,0 | **−15,7** | −19,0 |
| **mix** | tonal (dB) | 12,9 | 14,0 | 14,1 | 12,8 | **15,9** |
|  | rms (dB) | −9,7 | **−9,7** | −9,8 | **−9,7** | −10,0 |
| **sweep** | tonal (dB) | −23,1 | −27,9 | −28,4 | −28,6 | **−24,5** |
|  | rms (dB) | −4,0 | −5,0 | −4,9 | **−4,2** | −7,1 |

→ `sms` garde le bruit **le plus dense** et le **niveau exact** (textures, slow-mo). `bungee`
domine la **pureté tonale** (mix, balayages) mais perd ~3 dB de niveau sur le large bande.
`pv` reste la base la plus transparente, `rubberband` le tout-terrain le plus équilibré.
Aucun ne gagne partout — c'est pourquoi les quatre sont là, A/B dans le même outil.

### Reproduire

```sh
pip install numpy scipy soundfile matplotlib
python3 tests/gen_signals.py
python3 tests/ab_compare.py tests/out/signals/noise_texture.wav 4 --engines rubberband,pv,sms,bungee --fmax 8000
# -> tests/out/ab/noise_texture_x4/compare.png + métriques
```

## Quel moteur choisir ?

- **Mix complet, voix, matériau varié, transitoires critiques** → `rubberband`.
- **Transparence maximale à ratios modérés, contenu tonal** → `pv`.
- **Textures, ambiances, nappes, bruit, slow-mo extrême (×4 et +)** → `sms`.
- **Pureté tonale (harmoniques, balayages), lecture à l'envers / vitesse nulle** → `bungee`.

## Structure

```
timestretch/
  core/            cœur DSP partagé (C++17, sans dépendance système)
    wav.*            I/O WAV autonome (PCM 16/24/32 + float32)
    fft_lite.*       FFT réelle autonome
    resample.*       ré-échantillonnage sinc (Kaiser) pour le pitch
    ts_engine.*      interface IStretchEngine + pilote offline + fabrique
    spectral.*       détection de transitoires (partagée)
    engine_rubberband.*  moteur de référence (R3)
    engine_pv.*      phase vocoder maison
    engine_sms.*     modèle sinus + bruit + transitoires
    engine_bungee.*  wrapper Bungee (phase vocoder adaptatif, time+pitch natif)
  cli/tsstretch.cpp  outil fichier → fichier
  max/tsstretch~/    external Max (pitch-shift temps réel) + CMake
  max/BUILD-MAX.md   compiler l'external
  tests/             signaux, mesures, A/B (Python)
  vendor/rubberband/ Rubber Band v4.0 (single-file), GPL v2+
  vendor/bungee/     Bungee + submodules (pffft, Eigen), MPL-2.0
```

## Licence

Code du projet sous **GNU GPL v3** (comme le dépôt). Dépendances vendorisées :
- **Rubber Band** v4.0 — **GPL v2 ou ultérieure** (compatible), licence commerciale possible
  auprès de Particular Programs Ltd. ([breakfastquay.com/rubberband](https://breakfastquay.com/rubberband/)).
- **Bungee** (Parabola Research) — **MPL-2.0** (permissive, compatible GPL v3), avec ses
  sous-modules **pffft** (BSD) et **Eigen** (MPL-2.0) ([bungee.parabolaresearch.com](https://bungee.parabolaresearch.com/)).

## Limites connues & pistes

- `pv`/`sms` tournent **offline** (rendu fichier) ; le temps réel dans Max est couvert par
  `tsstretch~` (pitch, moteur R3). Portage streaming de `pv`/`sms` : à faire.
- `sms` : transitoires purs un peu épais (le halo large-bande part en partie dans le bruit) ;
  stéréo du bruit décorrélée par canal (naturel pour l'ambiance, à paramétrer sinon).
- `bungee` : latence élevée (~200 ms) — invisible en offline (rendu fichier), mais c'est aussi
  pourquoi il n'est pas câblé dans l'external Max temps réel. Crêtes qui dépassent parfois 1,0
  (overshoot de resynthèse) : sans danger en sortie **float 32 bits** (pas d'écrêtage), mais
  prévoir un gain/limiteur avant un export entier (`--format i16/i24`).
- Pistes : vrai **suivi de partiels** (trajectoires sinusoïdales continues), fenêtre adaptative,
  séparation sinus/bruit plus fine (synthèse de lobe), cohérence stéréo du bruit réglable.
