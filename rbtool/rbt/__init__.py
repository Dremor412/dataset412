"""RB Toolkit — maintenance de bibliothèque Rekordbox.

Règles du paquet (voir PASSATION.md / ARCHITECTURE.md) :
- Python 3.9 minimum, bibliothèque standard seule à l'import ;
- les dépendances optionnelles (sqlcipher3, ffmpeg, réseau) sont détectées
  à l'appel, jamais à l'import ;
- aucune suppression de fichier dans le code, aucune écriture en place.
"""

__version__ = "0.1.0"
