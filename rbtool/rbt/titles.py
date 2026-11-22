"""Normalisation des titres et artistes pour la recherche et les doublons.

Règle absolue des doublons : si les jetons de version diffèrent
(radio edit, extended, dub, remix de X...), ce n'est jamais un doublon.
"""

import re
import unicodedata

VERSION_WORDS = {
    "edit", "radio", "extended", "dub", "remix", "rmx", "vip", "instrumental",
    "inst", "acapella", "acappella", "vocal", "rework", "reprise", "live",
    "bootleg", "mix", "version", "club", "short", "long", "remaster",
    "remastered", "demo", "intro", "outro", "clean", "dirty", "edition",
    "beats", "tool", "redux", "refix", "flip", "dubplate",
}
# Mentions qui ne disent rien de la version : on les retire.
NOISE_PATTERNS = [
    r"\boriginal mix\b", r"\boriginal version\b", r"\boriginal\b",
    r"\b(?:\d{2,3}\s?kbps|\d{3}k|320|flac|wav|mp3|aiff|hq|hd|24bit|16bit)\b",
    r"\b(?:free download|free dl|out now|premiere|exclusive|preview|snippet)\b",
    r"\b(?:final|copy\d*|copie\d*|master(?:ed)?(?: v?\d+)?|v\d+)\b",
    r"\[[a-z]{2,6}\s?\d{2,5}[a-z]?\]",          # [HES007] numéro de catalogue
]
SEPARATORS = re.compile(r"[\s_\-–—·•|/\\.,;:!?\"'`´’()\[\]{}]+")


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s)
                   if not unicodedata.combining(c))


def fold(s):
    """Forme de comparaison : minuscules, sans accents, & -> and."""
    s = strip_accents(s or "").lower()
    s = s.replace("&", " and ").replace("ø", "o").replace("æ", "ae").replace("ß", "ss")
    return s


def tokens(s):
    return [t for t in SEPARATORS.split(fold(s)) if t]


REMIXER_RE = re.compile(
    r"[\(\[]([^\)\]]*?)\s*\b(remix|rmx|edit|rework|dub|bootleg|flip|refix|vip|mix)\b\s*[\)\]]")


def normalize_title(title):
    """Renvoie (base, versions).

    base : titre sans bruit (kbps, « original mix », copie2, [CAT007]...) ;
    versions : mots de version triés, plus « par:remixeur » quand une
    parenthèse nomme l'auteur (« (Bicep Remix) »).
    """
    raw = fold(title).replace("_", " ")
    versions = set()
    for m in REMIXER_RE.finditer(raw):
        who = " ".join(tokens(m.group(1)))
        if who and who not in ("original", "extended", "radio", "club", "dub"):
            versions.add("par:" + who)
            raw = raw.replace(m.group(0), " %s " % m.group(2))
    s = re.sub(r"^\s*(?:premiere|exclusive|free download)\s*[:\-]\s*", "", raw)
    for p in NOISE_PATTERNS:
        s = re.sub(p, " ", s)
    toks = tokens(s)
    versions |= {t for t in toks if t in VERSION_WORDS} - {"mix", "version"}
    base = " ".join(t for t in toks if t not in VERSION_WORDS)
    return base.strip(), sorted(versions)


def normalize_artist(a):
    s = fold(a)
    s = re.sub(r"\b(?:feat|ft|featuring|vs|x|and|with)\b\.?", ",", s)
    parts = [" ".join(tokens(p)) for p in s.split(",")]
    return sorted(p for p in parts if p)


def split_artist_title(s):
    """'Artiste - Titre' dans un nom de fichier."""
    for sep in (" - ", " – ", " — ", "_-_"):
        if sep in s:
            a, t = s.split(sep, 1)
            return a.strip(), t.strip()
    return "", s


def similarity(a, b):
    """Similarité 0-1 entre deux chaînes normalisées (Dice sur bigrammes
    + bonus d'égalité des jetons)."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0

    def bi(s):
        s = " %s " % s
        return [s[i:i + 2] for i in range(len(s) - 1)]
    ba, bb = bi(a), bi(b)
    from collections import Counter
    ca, cb = Counter(ba), Counter(bb)
    inter = sum((ca & cb).values())
    dice = 2.0 * inter / (len(ba) + len(bb))
    ta, tb = set(a.split()), set(b.split())
    jac = len(ta & tb) / float(len(ta | tb)) if ta | tb else 0
    return max(dice, jac)
