# Compiler l'external `tsstretch~` pour Max/MSP

`tsstretch~` est un **pitch-shifter temps réel** transparent (Rubber Band
R3 *LiveShifter*). Il partage le cœur Rubber Band avec l'outil `tsstretch`
(ligne de commande), qui lui s'occupe du **time-stretch / slow-mo** et des
moteurs maison `pv` / `sms`.

> ⚠️ Cet external n'a **pas pu être compilé ni testé** dans l'environnement de
> développement (pas de Max ni de SDK). Le code DSP (API Rubber Band) a été
> vérifié séparément ; la glue Max suit les conventions du max-sdk. À compiler
> et valider sur ta machine.

## 1. Récupérer le Max SDK

```sh
git clone --recursive https://github.com/Cycling74/max-sdk.git
# max-sdk-base s'y trouve sous : max-sdk/source/max-sdk-base
```
(ou directement `git clone https://github.com/Cycling74/max-sdk-base.git`.)

## 2. Configurer et compiler

Depuis `timestretch/max/tsstretch~/` :

### macOS (universel Intel + Apple Silicon)
```sh
cmake -B build -G Xcode \
      -DMAX_SDK_BASE=/chemin/vers/max-sdk-base \
      -DCMAKE_OSX_ARCHITECTURES="x86_64;arm64"
cmake --build build --config Release
# -> build/Release/tsstretch~.mxo
```

### Windows (Visual Studio)
```bat
cmake -B build -G "Visual Studio 17 2022" -A x64 ^
      -DMAX_SDK_BASE=C:\chemin\vers\max-sdk-base
cmake --build build --config Release
REM -> build\Release\tsstretch~.mxe64
```

Le max-sdk nomme l'external d'après le dossier (`tsstretch~`).

## 3. Installer

Copie le `.mxo` / `.mxe64` dans le dossier `externals/` d'un package Max, par
exemple :
`~/Documents/Max 8/Packages/tsstretch/externals/` (macOS) ou
`Documents\Max 8\Packages\tsstretch\externals\` (Windows).

## 4. Utiliser dans un patch

```
[adc~ 1 2]
|        |
[tsstretch~ 2]      ← 2 canaux ; argument = nombre de canaux (défaut 2)
|        |
[dac~ 1 2]
```

Messages / attributs :

| message / attribut | effet |
|---|---|
| `pitch 7`      | transposition en demi-tons (ici +7). Flottant accepté (`pitch 7.5`). |
| `pitch -12`    | une octave plus bas. |
| `formant 1`    | préserver les formants (voix naturelle en transposant). `formant 0` sinon. |

La **durée est inchangée** (c'est du pitch-shift). La hauteur se change en direct,
sans artefact de granularité (moteur R3).

Latence : `blockSize` (≈ 512 images) + retard interne du shifter
(`getStartDelay`, ≈ 3000 images à 48 kHz). Constante pour une config donnée.

## 5. Time-stretch / slow-mo / textures → l'outil `tsstretch`

Le time-stretch (durée ×N) d'un flux live n'a pas de sens physique. Pour étirer
des **fichiers** (prises, textures, son de slow-mo) avec la meilleure qualité,
et pour les moteurs **`pv`** et **`sms`** (le spécialiste textures), utilise
l'outil en ligne de commande, même cœur DSP :

```sh
# depuis timestretch/
cmake -B build && cmake --build build
./build/tsstretch prise.wav slowmo.wav --engine sms --time 4.0
```

Tu peux l'appeler depuis Max via l'objet `[shell]` (tierce partie) ou
simplement l'utiliser hors Max pour le rendu. Voir le `README.md` du projet.

## Dépannage

- **`max-sdk-base introuvable`** : passe `-DMAX_SDK_BASE=...` avec le bon chemin.
- **L'objet n'apparaît pas dans Max** : vérifie que le `.mxo`/`.mxe64` est dans
  un dossier `externals/` d'un package, et relance Max.
- **macOS : « cannot be opened »** : l'external n'est pas signé. Autorise-le dans
  Réglages Système → Confidentialité et sécurité, ou signe-le (`codesign`).
