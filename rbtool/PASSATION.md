# RB Toolkit — passation (mise à jour du 22 novembre 2026)

Remplace la passation précédente. Les fichiers de la première tentative
n'étaient pas dans le dépôt : tout a été réécrit dans `rbtool/`, testé sur
une bibliothèque simulée (21 tests, Python 3.9 et 3.13).

**Toujours vrai : rien n'a encore tourné sur la vraie bibliothèque.**

## 1. Arborescence

```
rbtool/
├── rbt.py                 point d'entrée (CLI)
├── creer_app.sh           fabrique RB Toolkit.app
├── LISEZMOI.md            usage
├── PASSATION.md           ce document
├── docs/FORMATS_CDJ.md    formats lus par les platines, décalage MP3
├── web/index.html         interface (JS sans ?. ni ??, Safari 12 OK)
├── rbt/
│   ├── compat.py          capacités, détection Rekordbox (ouvert ? version ?)
│   ├── fsutil.py          exFAT : parcours filtré, empreinte, écriture atomique, renommage même volume
│   ├── config.py          data/ (sur la clé), dossier local (staging), config.json
│   ├── audiofile.py       en-têtes et tags WAV/AIFF/FLAC/MP3/M4A en Python pur, verdict CDJ
│   ├── anlz.py            lecture/écriture ANLZ (PPTH, PQTZ, PQT2, PCOB, PCO2) en Python pur
│   ├── rbdb.py            master.db : lecture sur copie, WriteSession (instantané, copie, intégrité, USN)
│   ├── rbxml.py           export XML (repli niveau 0, Rekordbox 5)
│   ├── library.py         vue unifiée db / xml / instantané JSON
│   ├── titles.py          normalisation titres/artistes, jetons de version
│   ├── index.py           index des fichiers (nom, taille), en cache
│   ├── search.py          recherche instantanée + emplacements connus
│   ├── fiches.py          fiches de morceau (.asd-like), comparaison de remplacement, XML de secours
│   ├── relocate.py        plan de relocalisation (taille, empreinte, règles de chemin, verdict)
│   ├── duplicates.py      plan de doublons (niveaux 1-3)
│   ├── convert.py         plan de conversion (profils, action « entete »)
│   ├── audioproc.py       réécriture d'en-tête WAV, transcodage ffmpeg -> WAV PCM, loudness, décalage
│   ├── loudness.py        plan de gain
│   ├── genres.py          plan genres/labels (local puis web)
│   ├── gridcheck.py       photo et comparaison de grilles (5 verdicts)
│   ├── plan.py            plans portables, validation par empreinte
│   ├── execute.py         exécution (répétition/appliquer), retour arrière, annulation
│   ├── journal.py         historique JSONL avec opérations inverses
│   ├── quarantine.py      quarantaine ; purge() = seule suppression du projet
│   ├── doctor.py, recon.py, cli.py, server.py
└── tests/                 fixtures (bibliothèque simulée), unitaires, parcours, demo.py
```

## 2. Faits vérifiés dans ce travail

Dans le code de pyrekordbox 0.5.0 :

- **Clé SQLCipher** : pyrekordbox ≥ 0.4 l'embarque (`masterdb/database.py`,
  `BLOB` + `utils.deobfuscate`). Plus besoin de `download-key` ; `rbdb.find_key`
  essaie aussi l'ancienne voie et `RBT_DB_KEY` / `data/cle_db.txt`.
- **FileType** : MP3 1, MP4 3, M4A/AAC 4, FLAC 5, ALAC 6, WAV 11, AIFF 12.
  L'outil apprend quand même la correspondance de la base (recon) et la
  préfère.
- **USN** : `agentRegistry.registry_id='localUpdateCount'.int_1`, +1 par
  modification ; la ligne modifiée reçoit la nouvelle valeur dans
  `rb_local_usn`. Reproduit dans `WriteSession`.
- **djmdCue** porte aussi `InFrame/OutFrame` (1/150 s), `CueMicrosec`, et des
  champs **propres au MP3** : `InMpegFrame`, `InMpegAbs`, `OutMpeg*`. Que
  vaut Rekordbox pour un WAV natif ? `recon` le relève (« champs MPEG des
  cues de WAV natifs ») : à lire avant de convertir des MP3.
- **djmdContent** a aussi `OrgFolderPath` et `rb_LocalFolderPath` (utilisés
  comme « emplacements connus »).
- **Correction de la passation précédente** : il existe une table
  `djmdMixerParam` (GainHigh/GainLow/PeakHigh/PeakLow par ContentID) — c'est
  l'Auto Gain de Rekordbox. Elle n'est pas fiable côté platines ; la
  normalisation reste inscrite dans l'audio, mais ce point mérite un regard.
- **ANLZ** : PQT2 (grille étendue, fichiers .EXT) contient deux temps à
  translater ; PCPT/PCP2 portent le temps à l'octet 32/20 ; mon
  lecteur/écrivain est validé croisé contre pyrekordbox
  (`test_contre_pyrekordbox`). Un DAT de MP3 contient aussi un index VBR
  (PVBR) propre au MP3, recopié tel quel à la conversion : **point à
  surveiller au test d'écriture**.

Sur les formats et le décalage (voir docs/FORMATS_CDJ.md) :

- WAV/AIFF 16 ou 24 bits, 44,1/48 kHz : lu par tous les CDJ/XDJ depuis 2009.
- Cause n°1 des WAV refusés : en-tête `WAVE_FORMAT_EXTENSIBLE`, qu'écrit
  ffmpeg dès 24 bits. L'outil écrit l'en-tête lui-même.
- Décalage MP3 mesuré : exactement `(retard_encodeur + 529) / fréquence`
  (≈ 25 ms). Il se lit dans l'en-tête LAME de chaque fichier.

## 3. Décisions d'architecture prises ici

1. **SQL brut adapté au schéma** (PRAGMA table_info) plutôt que l'ORM de
   pyrekordbox : une version de Rekordbox qui ajoute une colonne ne casse
   rien. pyrekordbox ne sert qu'à fournir sqlcipher3 et la clé.
2. **ANLZ en Python pur** : la photo de grille et la relocalisation
   marchent sur Mojave sans aucune dépendance.
3. **Instantané JSON de la bibliothèque** (`data/cache/bibliotheque.json`) :
   le Mac Mojave sans sqlcipher3 prépare des plans sur la dernière lecture
   faite par l'autre Mac.
4. **Écriture sur copie puis remplacement atomique** de master.db (avec
   checkpoint WAL), plutôt qu'en place.
5. **Doublons : la ligne du perdant n'est pas supprimée** (règle « aucune
   suppression »). Elle apparaît comme manquante ; à retirer à la main.
6. **Journal en JSONL** sur la clé plutôt qu'en SQLite (verrous exFAT).
7. **Garde-fou** : 10 morceaux max par plan appliqué tant que
   `ecriture_validee` est faux.

## 4. Ce qui reste à faire, dans l'ordre

### Étape 1 — Environnement (bloquant)

```bash
python3 rbt.py doctor --volume /Volumes/MA_CLE     # sur les DEUX Mac
```

Puis `python3 -m venv .venv && .venv/bin/pip install pyrekordbox` et
relancer `doctor` avec `.venv/bin/python3`. Si `sqlcipher3` refuse de
s'installer sur Mojave, relever l'erreur exacte (pip, compilateur, version
de wheel) sans contourner : le niveau 0 + instantané reste utilisable.

### Étape 2 — Audit de la vraie collection (bloquant)

Rekordbox fermé :

```bash
python3 rbt.py config volume=/Volumes/MA_CLE dossier_musique=/Volumes/MA_CLE/Musique
python3 rbt.py lire
python3 rbt.py recon
python3 rbt.py fiches          # photographie complète avant toute écriture
```

Relever : correspondance FileType, part de MP3/AAC, fréquences, nombre de
WAV « risque » (EXTENSIBLE), champs MPEG des cues de WAV natifs.

### Étape 3 — Test d'écriture (le moment de vérité)

1. Sauvegarde Rekordbox (Fichier > Bibliothèque > Sauvegarder).
2. Cloud Library Sync et analyse automatique désactivées.
3. Dossier de test : 5 morceaux dont **un WAV EXTENSIBLE, un FLAC, un MP3**,
   3-4 hot cues chacun, **une grille calée à la main**, une playlist.
4. `python3 rbt.py grille photo <ANLZ0000.DAT> -o avant.json` pour chacun.
5. Rekordbox fermé : `python3 rbt.py convertir --seulement ID1,ID2,ID3 --forcer mp3 --etalonnage`,
   relire, `plan valider`, `executer` (répétition), puis `--appliquer`.
6. Rouvrir Rekordbox : cues présents et au bon endroit ? grille sur le kick ?
   BPM ? forme d'onde sans ré-analyse ? position en playlist ? **lecture sur
   une platine** (clé de mix exportée) ?
7. `grille photo` après, `grille comparer avant.json apres.json`.
8. MP3 : tester `mode_gapless` `ffmpeg` puis `brut` ; garder celui qui donne
   IDENTIQUE, puis `config decalage_mesure='{"mp3": true}'`.
9. Si tout est bon : `config ecriture_validee=true`.

**Si ça échoue :** `annuler` depuis le journal (ou restaurer l'instantané de
`data/instantanes/`). Plan B : conversion + `fiches --vers-xml` + réimport
(cues et grille préservés, playlists à reconstruire).

### Étape 4 — Usage courant

Relocalisation, en-têtes WAV, doublons, genres, loudness : tout existe et
est testé sur la bibliothèque simulée. Première utilisation de chacun : plan
de quelques morceaux, vérification dans Rekordbox, puis lots plus gros.

## 5. Questions encore ouvertes

1. pyrekordbox / sqlcipher3 ouvrent-ils master.db de Rekordbox 6.8.6 ? sur Mojave ?
2. Rekordbox ré-analyse-t-il un morceau dont la taille de fichier a changé
   (gain, conversion) alors que l'analyse automatique est coupée ?
3. Les champs `InMpeg*` des cues et le tag PVBR d'un MP3 converti gênent-ils
   Rekordbox ou la platine ? (sinon : remise à zéro, à ajouter à l'exécuteur)
4. Quel `mode_gapless` colle au décodeur de Rekordbox ?
5. L'Auto Gain (`djmdMixerParam`) est-il exporté vers les platines ?
6. Deux sauvegardes distinctes existent-elles (audio sur la clé, et
   bibliothèque Rekordbox) ? Les fiches en sont désormais une troisième.
