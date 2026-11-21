# mp3encode~ / mp3decode~

Deux externals Max/MSP pour jouer **en temps réel** avec la compression MP3, et
surtout pour **manipuler le domaine compressé** : entre l'encodeur et le
décodeur, le son n'est plus de l'audio mais 32 sous-bandes de raies MDCT
quantifiées. Les permuter, les multiplier, les retarder ou les geler donne ces
artefacts typiques de MP3 abîmé (gargouillis, pré-échos, bandes qui chantent).

```
[groove~] ── [mp3encode~ 32] ══ 32 signaux ══ [matrix~ 32 32] ══ [mp3decode~ 32] ── [dac~]
                 ▲                                                    
        bitrate 64, lowpass 8000, mask 12, freeze 1...
```

## Installation

1. Onglet **Actions** du dépôt → exécution **max-mp3** la plus récente →
   télécharge `max-mp3-macOS` ou `max-mp3-Windows`.
2. Décompresse le dossier `max-mp3` dans `~/Documents/Max 9/Packages/`
   (ou `Max 8/Packages`).
3. Redémarre Max, crée un objet `mp3encode~ 32` et ouvre son aide.

macOS : les binaires sont signés ad hoc. Si macOS les bloque :
`xattr -dr com.apple.quarantine ~/Documents/Max\ 9/Packages/max-mp3`.

## Compiler soi-même

CMake ≥ 3.19 et Xcode (macOS) ou Visual Studio (Windows) :

```sh
cd max-mp3
cmake -B build                      # télécharge max-sdk-base automatiquement
cmake --build build --config Release
```

Les externals arrivent dans `max-mp3/externals/` (`.mxo` universel arm64 +
x86_64 sur Mac, `.mxe64` sur Windows).

## mp3encode~

`[mp3encode~ 32]` : 1 entrée audio mono, 32 sorties signal. La sortie *k* porte
la sous-bande *k* (largeur `sr/64`, soit 689 Hz à 44,1 kHz) : ses 18 raies MDCT
quantifiées puis déquantifiées, chacune tenue pendant 32 échantillons
(18 × 32 = 576 = un granule MP3).

| attribut | valeurs | effet |
|---|---|---|
| `bitrate` | 8 … 320 kbit/s (128) | budget de bits par granule : la boucle interne choisit le gain global qui tient dedans |
| `lowpass` | Hz, `0` = auto, `-1` = aucun | coupure ; en auto elle suit le débit comme LAME (128 k → 17,5 kHz, 32 k → 7 kHz) |
| `mask` | dB (0) | décale le seuil de masquage : + = plus de bruit autorisé, − = l'encodeur se bat pour chaque bande |
| `ath` | dB (0) | décale le seuil absolu d'audition : + = les raies faibles disparaissent (« trous » spectraux) |
| `sfscale` | 0.5 / 1 | pas des facteurs d'échelle (scalefac_scale) : 1 = bruit plus grossier |
| `psy` | 0/1 (1) | boucle externe psychoacoustique ; 0 = gain global seul, bruit plat |
| `reservoir` | 0/1 (1) | réservoir de bits : un granule riche emprunte aux précédents |
| `bypass` | 0/1 | pas de quantification : PQMF + MDCT transparents (≈ 64 dB) |
| `freeze` | 0/1 | répète indéfiniment le dernier granule : gel spectral façon CD rayé |

Messages : `bitrate 64` (et tous les attributs), `info` (bits utilisés,
réservoir, gain global, nombre de bandes trop bruitées dans la console),
`reset`.

## mp3decode~

`[mp3decode~ 32]` : 32 entrées signal, 1 sortie audio. IMDCT, recouvrement puis
banc de synthèse polyphase. Message `latency` ; attribut `offset` (0 … 575) pour
recaler le découpage en granules.

**Latence totale : 2208 échantillons** (50 ms à 44,1 kHz).

## Idées de manipulations

- **Remapper les bandes** avec `matrix~ 32 32` (patch d'aide : identité,
  inversion, hasard, décalage) — c'est la vidéo de littlescale.
- `*~` sur une bande : égaliseur 32 bandes *dans* le domaine compressé.
- `delay~ 576 576` sur certaines bandes : ces bandes ont un granule de retard.
- Inverser le signe (`*~ -1`) : les raies restent mais la phase de
  reconstruction casse → repliement audible.
- `sah~` ou `freeze 1`, puis faire varier le `bitrate` : le gel est re-quantifié.
- Stéréo : une paire encodeur/décodeur par canal.

## Synchronisation

Les deux objets découpent le temps en granules de 576 échantillons à partir du
démarrage du DSP : dans un même patch ils restent alignés tout seuls (tout
traitement sans retard entre eux est permis ; un retard jusqu'à ±15
échantillons est toléré car chaque raie est lue au milieu de son palier). Si
l'encodeur et le décodeur sont dans des contextes différents (poly~, autre
patch démarré plus tard), règle `offset` sur le décalage modulo 576.

## Comment ça marche

Le cœur, `source/core/mp3c.c`, n'a aucune dépendance à Max. Il reprend la
chaîne d'un encodeur MPEG‑1 Layer III mono :

1. **banc polyphase 32 bandes** (pseudo-QMF, prototype Kaiser de 512
   coefficients optimisé au chargement pour la reconstruction quasi parfaite) ;
2. **MDCT** de 18 raies par sous-bande avec fenêtre sinus (blocs longs, 576
   raies par granule) et inversion spectrale des bandes impaires comme dans la
   norme ;
3. **modèle psychoacoustique** simplifié : énergie par bande de facteurs
   d'échelle (table 44,1 kHz), étalement −12 / −25 dB par bande, rapport
   signal/masque de 15 dB, seuil absolu de Terhardt ;
4. **quantification** non uniforme `nint(|x|^0.75 / pas^0.75 − 0.0946)`,
   boucle interne sur le gain global (budget de bits), boucle externe sur les
   facteurs d'échelle (jusqu'à 15), réservoir de bits de 4088 bits.

Il ne produit pas de fichier `.mp3` (pas de Huffman réel : le nombre de bits
est estimé), mais le son quantifié est celui d'un encodeur MP3 au même débit,
et c'est ce flux qu'on manipule entre les deux objets.

## Tests

```sh
cd max-mp3/tests
cc -O2 -std=c99 -I../source/core test_mp3c.c ../source/core/mp3c.c -lm -o test_mp3c
./test_mp3c [dossier]   # avec un dossier : écrit des .wav à chaque débit
```

Vérifie la latence annoncée, la reconstruction en bypass, le respect du débit,
la qualité croissante avec le débit, la transparence sur des sons tonals à
128 kbit/s, la tolérance d'alignement et l'absence de NaN aux réglages
extrêmes. Le patch d'aide est généré par `tools/make_help.py`.
