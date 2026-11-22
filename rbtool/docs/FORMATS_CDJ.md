# Formats lus par les platines Pioneer

Source : tableau compilé depuis les manuels utilisateur,
[joeselway/Pioneer-DJ-File-Formats](https://github.com/joeselway/Pioneer-DJ-File-Formats)
(consulté le 22/11/2026), recoupé avec le manuel du CDJ-900 (« 16/24 bits,
44,1 et 48 kHz »).

| Modèle | Année | WAV/AIFF | FLAC | ALAC |
|---|---|---|---|---|
| CDJ-3000 | 2020 | ≤ 96 kHz / 24 bits | ≤ 96/24 | ≤ 96/24 |
| CDJ-2000NXS2, CDJ-TOUR1 | 2016 | ≤ 96/24 | ≤ 96/24 | ≤ 96/24 |
| OPUS-QUAD | 2023 | ≤ 96/24 | ≤ 96/24 | ≤ 96/24 |
| CDJ-2000NXS, CDJ-900NXS | 2012-13 | ≤ 48/24 | — | — |
| CDJ-2000, CDJ-900 | 2009 | ≤ 48/24 | — | — |
| XDJ-1000MK2 | 2016 | ≤ 48/24 | ≤ 48/24 | ≤ 48/24 |
| XDJ-XZ (FLAC : firmware 2019), XDJ-RX3 | 2019-21 | ≤ 48/24 | ≤ 48/24 | — |
| XDJ-1000, XDJ-700, XDJ-RX/RX2/RR, XDJ-R1, XDJ-AERO | 2012-18 | ≤ 48/24 | — | — |

Non couverts par la source : CDJ-350, CDJ-400, CDJ-850 (le manuel du 350
indique WAV/AIFF 16 et 24 bits, sans préciser la fréquence). Le profil
`legacy` (16 bits / 44,1 kHz) existe pour ces cas.

## Conclusion

- **WAV PCM 16 ou 24 bits, 44,1 ou 48 kHz** est lu par tous les modèles du
  tableau. Le « WAV 24 bits 44,1 kHz » envisagé est donc bon partout.
- La source signale que *toutes* les platines, CDJ-3000 compris, peuvent
  refuser certains WAV pourtant conformes, surtout avec un firmware antérieur
  à 2022 ; la cause citée est l'en-tête **WAVE_FORMAT_EXTENSIBLE**, présent
  notamment dans les fichiers hi-res Bandcamp.
- ffmpeg écrit cet en-tête pour tout WAV de plus de 16 bits (vérifié par
  `tests/test_unitaires.py::test_formats_ffmpeg`). L'outil fait donc décoder
  ffmpeg en PCM brut et écrit lui-même l'en-tête, en `WAVE_FORMAT_PCM`,
  sans bloc LIST/id3/bext (les tags restent dans la base Rekordbox).

## Décalage des sources compressées

Mesuré par `tests/test_parcours.py::test_9` : décoder un MP3 avec ou sans
le retard d'encodeur (en-tête LAME) déplace l'audio de exactement
`(retard + 529) / fréquence` — ≈ 25 ms pour un MP3 LAME à 44,1 kHz. Le
décalage dépend donc du fichier (son en-tête LAME), pas seulement du type
de source. Deux réglages existent :

- `mode_gapless` : `{"mp3": "ffmpeg"}` (retard retiré, défaut ffmpeg) ou
  `{"mp3": "brut"}` (retard gardé) ;
- `decalages_ms` : correction constante additionnelle.

Le bon choix dépend du décodeur de Rekordbox, inconnu : il se détermine
une fois par le test d'écriture (voir PASSATION.md, étape 4). Tant que
`decalage_mesure.mp3` n'est pas vrai, la conversion des MP3/AAC est bloquée.
Les MP3 étant lus par toutes les platines, ce n'est jamais urgent.
