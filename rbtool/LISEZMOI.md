# RB Toolkit

Maintenance de bibliothèque Rekordbox 6/7, en local, sans rien installer
d'autre que Python 3.9+. Tourne sur macOS 10.14 Mojave comme sur macOS 15.

| Problème Rekordbox | Ce que fait l'outil |
|---|---|
| Morceaux perdus, recherche lente, aucun souvenir de l'ancien emplacement | Recherche instantanée (tous les mots, n'importe quel ordre, filtres), dernier emplacement connu, relocalisation par nom **et taille à l'octet**, règles de chemin (« 3000 morceaux ont bougé ensemble »), contrôle que le fichier retrouvé garde cues et grille — sinon nouvelle analyse proposée |
| Fichiers illisibles sur la platine | Conversion vers **WAV PCM classique** en gardant cues, grille (placement compris), genre, tags, playlists : on garde le même ContentID |
| Doublons | Pourcentage de doute, versions jamais confondues, playlists reportées au gagnant à la même position, perdant en quarantaine |
| Genres vides | Signaux locaux d'abord (tags, Bandcamp, dossiers Soulseek, label, artiste), web à la demande |
| Niveaux disparates | Gain pur EBU R128, jamais d'écrêtage ni de limiteur |
| Pas d'historique | Journal lisible, chaque action annulable |

## Le bon format pour les CDJ

Vérifié dans le tableau compilé depuis les manuels Pioneer
([joeselway/Pioneer-DJ-File-Formats](https://github.com/joeselway/Pioneer-DJ-File-Formats)) :

- **WAV/AIFF 16 ou 24 bits, 44,1 ou 48 kHz** : lu par *tous* les CDJ et XDJ
  depuis le CDJ-900/2000 (2009). 24 bits / 44,1 kHz convient donc partout.
- 88,2/96 kHz : seulement CDJ-2000NXS2, CDJ-3000, TOUR1, OPUS-QUAD.
- FLAC : NXS2, CDJ-3000, XDJ-1000MK2, XDJ-XZ, XDJ-RX3 — pas les NXS/2000.
- **Le vrai piège : l'en-tête `WAVE_FORMAT_EXTENSIBLE`.** Un WAV « au bon
  format » peut être refusé par la platine s'il porte cet en-tête. ffmpeg
  l'écrit d'office dès 24 bits, et beaucoup de téléchargements hi-res
  (Bandcamp) l'ont. L'outil le détecte, et le **répare sans toucher un seul
  échantillon** (action « entete », niveau 0, zéro risque pour la grille).

Profil par défaut « universel » : WAV PCM classique, 24 bits si la source a
24 bits, 16 sinon (MP3/AAC compris), 44,1/48 kHz gardés, 88,2→44,1 et 96→48.
Détail : [docs/FORMATS_CDJ.md](docs/FORMATS_CDJ.md).

## Installation

```bash
cd rbtool
python3 rbt.py doctor --volume /Volumes/MA_CLE
```

Niveaux de capacité (affichés par `doctor` et par le vumètre de l'interface) :

| Niveau | Requiert | Débloque |
|---|---|---|
| 0 | Python 3.9 | recherche, doublons, genres locaux, préparation et relecture des plans, réparation d'en-têtes WAV (préparée) |
| 1 | + `sqlcipher3` | lecture/écriture de master.db. Sans lui : export XML |
| 2 | + `ffmpeg` | conversion, loudness, mesure de décalage |
| 3 | + réseau | Discogs, Bandcamp, MusicBrainz |

Pour le niveau 1 : `python3 -m venv .venv && .venv/bin/pip install pyrekordbox`
(installe `sqlcipher3` et fournit la clé de la base). Pour le niveau 2 sur
Mojave : déposer les binaires statiques `ffmpeg` et `ffprobe` (evermeet.cx)
dans `rbtool/bin/`.

Le dossier `data/` (plans, fiches, journal, cache, instantanés) vit **à côté
de l'outil, sur la clé** : les deux Mac partagent tout. On peut préparer un
plan dans le train sur le Mac Mojave et l'exécuter le soir sur l'autre.

## L'interface

`python3 rbt.py serveur` ouvre l'interface dans le navigateur (ou
`./creer_app.sh` pour fabriquer `RB Toolkit.app`, lancée d'un double-clic).
Tout se fait à la demande, rien ne part sans plan validé.

![Playlists et fiche d'un morceau](docs/images/playlists.png)

| Écran | Ce qu'on y voit et fait |
|---|---|
| **Tableau de bord** | Morceaux, manquants, sans genre/label/cue, formats, genres et labels les plus présents, lisibilité sur platine (après audit), plans en attente. Chaque case ouvre la liste correspondante. |
| **Collection** | Recherche instantanée, filtres en un clic (Manquants, Sans genre, MP3, Hors Rekordbox…), tri par colonne, cases à cocher pour constituer une sélection. |
| **Playlists** | L'arborescence de Rekordbox (dossiers, listes, listes intelligentes), les morceaux dans l'ordre avec leur position, les manquants en rouge. « Sélectionner la playlist », « Convertir », « Relocaliser les manquants » en un clic. |
| **Fiche d'un morceau** (clic sur une ligne) | Tout ce que Rekordbox sait (genre, label, BPM, tonalité, note, couleur, commentaire, My Tags), cues avec positions, résumé de la grille, playlists et positions, fichier réel (format, fréquence, bits, en-tête EXTENSIBLE, retard d'encodeur, tags embarqués), verdict platine, emplacements connus. Boutons pour agir sur ce seul morceau. |
| **Outils** | Pour chaque outil : ce qu'il fait, **la portée** (toute la collection, la sélection, ou une playlist), **tous ses paramètres** avec leur explication, et la liste exacte de ce qui sera modifié à l'exécution. |
| **Plans** | Étapes Relire → Cocher → Valider → Répéter → Appliquer, filtres (cochés, bloqués, douteux), confiance par ligne, lien vers la fiche de chaque morceau. |
| **Historique / Quarantaine** | Chaque action avec son annulation (précédée d'un aperçu) ; fichiers mis de côté, à remettre ou à supprimer définitivement. |
| **Réglages** | Chaque paramètre de `data/config.json` en formulaire, groupé, typé et expliqué ; enregistré dès qu'on quitte le champ. |
| **Environnement** | Niveau de capacité, outils disponibles pour préparer et pour exécuter sur cette machine, diagnostic et audit en un clic. |

La barre de sélection, en bas, suit dans tous les écrans : on coche des
morceaux dans la collection ou une playlist, puis « Convertir », « Niveau
sonore », « Genres », « Doublons » ou « Relocaliser » prépare un plan limité
à ces morceaux.

## Ligne de commande

Tout ce que fait l'interface existe aussi en ligne de commande :

```bash
python3 rbt.py config volume=/Volumes/MA_CLE dossier_musique=/Volumes/MA_CLE/Musique
python3 rbt.py lire                       # lit la collection, enregistre l'instantané
python3 rbt.py recon                      # audit : FileType, part de MP3, fréquences, CDJ
python3 rbt.py chercher hessle 128        # aussi : manquant, hors:rb, sans:genre, playlist:"set a"
python3 rbt.py fiches                     # photographie chaque morceau (data/fiches/)
python3 rbt.py relocaliser                # -> plan
python3 rbt.py convertir                  # -> plan
python3 rbt.py doublons                   # -> plan
python3 rbt.py genres [--reseau]          # -> plan
python3 rbt.py loudness --limite 200      # -> plan
python3 rbt.py plan liste
python3 rbt.py plan valider <id>
python3 rbt.py executer <id>              # RÉPÉTITION : rien ne bouge
python3 rbt.py executer <id> --appliquer
python3 rbt.py journal
python3 rbt.py annuler <id-journal> [--appliquer]
```

## Ce qui protège la bibliothèque

1. **Mode plan** : tout passe par un JSON relu, coché, validé (empreinte :
   un plan modifié doit être revalidé).
2. **Répétition par défaut** : conversion dans le staging, base modifiée sur
   une copie, ANLZ modifiés en copie. Rien ne bouge sur la clé.
3. **Instantané de master.db** avant chaque écriture (`data/instantanes/`),
   sauvegarde des ANLZ (`data/anlz_sauvegardes/`).
4. **Refus si Rekordbox tourne** ou si `master.db-wal` n'est pas vide.
5. **Politique d'écriture** : seules les colonnes qui décrivent le fichier
   (`FolderPath, FileNameL, FileType, FileSize, BitRate, BitDepth,
   SampleRate`) et, pour les genres, `GenreID, LabelID`. BPM, cues, clé,
   note, couleur, commentaire, date… : interdits, contrôlé dans le code.
6. **Aucune suppression** : les fichiers remplacés vont en quarantaine
   (renommage sur le même volume, instantané). Seul le bouton « Supprimer »
   de la quarantaine, avec le nom du fichier à retaper, efface.
7. **Retour arrière par morceau** : un morceau qui échoue est défait
   entièrement (base et fichiers) sans bloquer les autres.
8. **Premier usage bridé** : tant que `ecriture_validee` est faux, 10
   morceaux au plus par plan appliqué.

Avant toute écriture : Rekordbox fermé, Cloud Library Sync et analyse
automatique désactivées, sauvegarde Rekordbox faite (Fichier > Bibliothèque
> Sauvegarder).

## Les fiches (comme les .asd d'Ableton)

`data/fiches/<ContentID>.json` : identité du fichier (taille, empreinte,
durée, format, retard d'encodeur), tout ce que Rekordbox sait du morceau
(cues, grille temps par temps, genre, label, note, couleur, playlists avec
positions, My Tags) et l'historique des emplacements. Option `fiches_a_cote`
pour écrire aussi `<audio>.rbt.json` à côté du fichier.

Elles servent à reconnaître un fichier déplacé et renommé, à juger un
remplacement (identique / compatible / décalage possible / nouvelle analyse),
et à **survivre à Rekordbox** : `python3 rbt.py fiches --vers-xml secours.xml`
reconstruit un rekordbox.xml importable avec cues et grille.

## Tests

```bash
python3 -m unittest discover -s tests     # bibliothèque simulée, jamais la vraie
python3 tests/demo.py                     # interface sur la bibliothèque simulée
```
