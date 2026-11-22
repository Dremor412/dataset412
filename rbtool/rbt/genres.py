"""Enrichissement des genres, à la demande.

Principe : le web fournit des faits, le local en déduit les jugements.
Récupérer un label vaut mieux que récupérer un genre — un label stable dans
la collection propage son genre à tous ses morceaux.

Signaux, par ordre de rendement (les premiers ne demandent aucun réseau) :
  0a tags embarqués dans le fichier (genre posé par l'artiste sur Bandcamp)
  0b URL Bandcamp/SoundCloud dans le commentaire  -> page de l'artiste (réseau)
  0c dossiers Soulseek « Artiste - Album [LABEL CAT001] »
  0d déduction par label : ≥ 3 morceaux, ≥ 70 % d'accord
  0e déduction par artiste : même règle
  1  Discogs par numéro de catalogue (jeton gratuit requis par l'API)
  2  Discogs par artiste + titre
  3  Bandcamp par recherche
  4  MusicBrainz (sans clé, 1 requête/s)

Seuils : > 85 % coché d'office, 60-85 % à valider, < 60 % : « non
identifié », rien n'est proposé. Un genre faux est pire qu'un genre absent.

L'orthographe déjà utilisée dans la collection est toujours préférée
(« Techno » plutôt que « techno » si c'est ce que vous avez).
"""

import json
import os
import re
import time
import urllib.parse
import urllib.request

from . import audiofile, config, fsutil, plan, titles

AUTO, REVIEW = 85, 60
USER_AGENT = "RBToolkit/0.1 (outil local de bibliotheque musicale)"
CATALOG_RE = re.compile(r"\[([A-Z][A-Z0-9]{1,7})\s?-?\s?(\d{2,5}[A-Z]?)\]|\b([A-Z]{2,6})\s?-?(\d{3,4})\b")

# Variantes fréquentes -> forme canonique (minuscules ; l'orthographe finale
# vient de la collection).
CANON = {
    "tech-house": "tech house", "techhouse": "tech house", "deep-house": "deep house",
    "drum and bass": "drum & bass", "dnb": "drum & bass", "drum n bass": "drum & bass",
    "d&b": "drum & bass", "electronica": "electronic", "electro house": "electro house",
    "uk garage": "uk garage", "ukg": "uk garage", "2-step": "uk garage", "idm": "idm",
    "techno (peak time / driving)": "techno", "techno (raw / deep / hypnotic)": "techno",
    "minimal / deep tech": "minimal", "breaks / breakbeat / uk bass": "breaks",
    "breakbeat": "breaks", "dubstep": "dubstep", "electro": "electro", "ambient": "ambient",
}
BANDCAMP_NOISE = {"electronic", "electronica", "dance", "music", "experimental", "underground"}


def canon(g):
    k = " ".join((g or "").lower().split())
    return CANON.get(k, k)


def vocabulary(tracks):
    """Forme écrite préférée de chaque genre, d'après la collection."""
    counts = {}
    for t in tracks:
        if t.get("genre"):
            counts.setdefault(canon(t["genre"]), {}).setdefault(t["genre"], 0)
            counts[canon(t["genre"])][t["genre"]] += 1
    return {k: max(v.items(), key=lambda kv: kv[1])[0] for k, v in counts.items()}


def spell(g, vocab):
    c = canon(g)
    return vocab.get(c) or c.title()


def folder_signals(path):
    """Label/catalogue lus dans les noms de dossier (Soulseek, Bandcamp)."""
    out = {}
    parts = (path or "").replace("\\", "/").split("/")[-4:-1]
    for p in reversed(parts):
        m = CATALOG_RE.search(p)
        if m and "catalog" not in out:
            out["catalog"] = (m.group(1) or m.group(3)) + (m.group(2) or m.group(4))
        m2 = re.search(r"\[([^\]\d][^\]]{1,40}?)\s+[A-Z0-9]{2,8}\d{2,5}\]", p)
        if m2 and "label" not in out:
            out["label"] = m2.group(1).strip()
    return out


def majority(values):
    """(valeur majoritaire, part, effectif) ou (None, 0, n)."""
    counts = {}
    for v in values:
        if v:
            counts[canon(v)] = counts.get(canon(v), 0) + 1
    n = sum(counts.values())
    if not n:
        return None, 0.0, 0
    g, c = max(counts.items(), key=lambda kv: kv[1])
    return g, c / float(n), n


# ------------------------------------------------------------------- réseau

class Web(object):
    def __init__(self, tokens=None, offline=False):
        self.tokens = tokens or {}
        self.offline = offline
        self.cache_path = os.path.join(config.data_dir(), "cache", "web.json")
        self.cache = fsutil.read_json(self.cache_path, {}) or {}
        self._last = {}

    def save(self):
        fsutil.atomic_write_json(self.cache_path, self.cache)

    def get(self, url, headers=None, min_interval=1.1, as_json=True):
        if url in self.cache:
            return self.cache[url]
        if self.offline:
            return None
        host = urllib.parse.urlparse(url).netloc
        wait = min_interval - (time.time() - self._last.get(host, 0))
        if wait > 0:
            time.sleep(wait)
        req = urllib.request.Request(url, headers=dict({"User-Agent": USER_AGENT}, **(headers or {})))
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                body = r.read().decode("utf-8", "replace")
        except Exception as e:
            return {"_erreur": str(e)[:200]}
        finally:
            self._last[host] = time.time()
        val = json.loads(body) if as_json else body
        if not as_json:
            val = {"_html": val[:400000]}
        self.cache[url] = val
        return val

    # -- Bandcamp : les tags posés par l'artiste
    def bandcamp_tags(self, url):
        r = self.get(url, as_json=False)
        html = (r or {}).get("_html") or ""
        tags = re.findall(r'class="tag"[^>]*>([^<]+)<', html)
        label = None
        m = re.search(r'<meta property="og:site_name" content="([^"]+)"', html)
        if m:
            label = m.group(1)
        return [t.strip() for t in tags], label

    def bandcamp_search(self, artist, title):
        q = urllib.parse.quote("%s %s" % (artist, title))
        r = self.get("https://bandcamp.com/search?q=%s&item_type=t" % q, as_json=False)
        html = (r or {}).get("_html") or ""
        m = re.search(r'<div class="itemurl">\s*<a href="([^"?]+)', html)
        return m.group(1) if m else None

    # -- Discogs (jeton gratuit : https://www.discogs.com/settings/developers)
    def discogs(self, **params):
        tok = self.tokens.get("discogs")
        if not tok:
            return None
        params["token"] = tok
        params.setdefault("type", "release")
        r = self.get("https://api.discogs.com/database/search?" + urllib.parse.urlencode(params))
        return (r or {}).get("results") or []

    def musicbrainz(self, artist, title):
        q = 'recording:"%s" AND artist:"%s"' % (title.replace('"', ""), artist.replace('"', ""))
        r = self.get("https://musicbrainz.org/ws/2/recording?fmt=json&limit=5&query=" + urllib.parse.quote(q))
        out = []
        for rec in (r or {}).get("recordings", []) or []:
            if rec.get("score", 0) >= 90:
                out.extend(t["name"] for t in rec.get("tags", []) or [])
        return out


# ------------------------------------------------------------------- moteur

def propose(lib, use_network=False, tokens=None, only_missing=True, progress=None):
    tracks = lib["tracks"]
    vocab = vocabulary(tracks)
    by_label, by_artist = {}, {}
    for t in tracks:
        if t.get("label"):
            by_label.setdefault(titles.fold(t["label"]), []).append(t.get("genre"))
        for a in titles.normalize_artist(t.get("artist") or ""):
            by_artist.setdefault(a, []).append(t.get("genre"))
    web = Web(tokens, offline=not use_network)
    elements = []
    targets = [t for t in tracks if not only_missing or not t.get("genre")]
    for i, t in enumerate(targets):
        if progress:
            progress(i, len(targets))
        votes = []          # (genre, poids 0-100, source)
        label_found = None
        info = audiofile.probe(t["path"]) if t.get("path") and os.path.isfile(t["path"]) else {"tags": {}}
        tags = info.get("tags", {})
        if tags.get("genre") and canon(tags["genre"]) not in ("other", "unknown", "genre"):
            votes.append((canon(tags["genre"]), 88, "tag du fichier"))
        label_found = tags.get("label") or t.get("label")
        fs = folder_signals(t.get("path"))
        label_found = label_found or fs.get("label")
        catalog = tags.get("catalog") or fs.get("catalog")
        url = tags.get("bandcamp_url")
        if use_network and url:
            btags, blabel = web.bandcamp_tags(url)
            for bt in btags[:3]:
                if canon(bt) not in BANDCAMP_NOISE:
                    votes.append((canon(bt), 90, "Bandcamp (tags de l'artiste)"))
                    break
            label_found = label_found or blabel
        if label_found:
            g, share, n = majority(by_label.get(titles.fold(label_found), []))
            if g and n >= 3 and share >= 0.7:
                votes.append((g, int(60 + 35 * share * min(n, 10) / 10.0),
                              "label %s : %d/%d morceaux en %s" % (label_found, int(share * n), n, g)))
        for a in titles.normalize_artist(t.get("artist") or ""):
            g, share, n = majority(by_artist.get(a, []))
            if g and n >= 3 and share >= 0.7:
                votes.append((g, int(50 + 30 * share * min(n, 10) / 10.0),
                              "artiste %s : %d/%d en %s" % (a, int(share * n), n, g)))
        if use_network and (not votes or max(v[1] for v in votes) < AUTO):
            res = None
            if catalog:
                res = web.discogs(catno=catalog)
                for r in (res or [])[:1]:
                    for s in (r.get("style") or [])[:1]:
                        votes.append((canon(s), 87, "Discogs (catalogue %s)" % catalog))
                    if r.get("label") and not label_found:
                        label_found = r["label"][0]
            if not res and t.get("artist") and t.get("title"):
                res = web.discogs(artist=t["artist"], track=titles.normalize_title(t["title"])[0])
                for r in (res or [])[:1]:
                    for s in (r.get("style") or [])[:1]:
                        votes.append((canon(s), 72, "Discogs (artiste + titre)"))
            if not votes and t.get("artist") and t.get("title"):
                u = web.bandcamp_search(t["artist"], titles.normalize_title(t["title"])[0])
                if u:
                    btags, _ = web.bandcamp_tags(u)
                    for bt in btags[:3]:
                        if canon(bt) not in BANDCAMP_NOISE:
                            votes.append((canon(bt), 65, "Bandcamp (recherche)"))
                            break
            if not votes and t.get("artist") and t.get("title"):
                for g in web.musicbrainz(t["artist"], t["title"])[:1]:
                    votes.append((canon(g), 55, "MusicBrainz"))
        el = _decide(t, votes, vocab, label_found)
        if el:
            elements.append(el)
    web.save()
    return elements


def _decide(t, votes, vocab, label):
    agg = {}
    for g, w, src in votes:
        a = agg.setdefault(g, {"poids": 0, "sources": []})
        a["poids"] = max(a["poids"], w) + (5 if a["sources"] else 0)  # accord de sources : bonus
        a["sources"].append(src)
    el = {"cle": t["id"], "titre": t["title"], "artiste": t["artist"], "genre_actuel": t.get("genre") or "",
          "label_actuel": t.get("label") or "", "statut": "propose", "choix": False}
    if label and not t.get("label"):
        el["label_propose"] = label
    if not agg:
        el.update(action="non_identifie", confiance=0, genre_propose=None, sources=[])
        return el
    g, a = max(agg.items(), key=lambda kv: kv[1]["poids"])
    conf = min(99, a["poids"])
    if len(agg) > 1:
        conf -= 10  # sources en désaccord
        el["desaccord"] = {k: v["sources"] for k, v in agg.items() if k != g}
    if conf < REVIEW:
        el.update(action="non_identifie", confiance=conf, genre_propose=None, sources=a["sources"],
                  indice=spell(g, vocab))
        return el
    el.update(action="genre", genre_propose=spell(g, vocab), confiance=conf, sources=a["sources"],
              choix=conf > AUTO, niveau="automatique" if conf > AUTO else "a_valider")
    return el


def build_plan(lib, use_network=False, tokens=None, only_missing=True, progress=None):
    els = propose(lib, use_network, tokens, only_missing, progress)
    resume = {"examines": len(els), "automatiques": sum(1 for e in els if e.get("niveau") == "automatique"),
              "a_valider": sum(1 for e in els if e.get("niveau") == "a_valider"),
              "non_identifies": sum(1 for e in els if e["action"] == "non_identifie"),
              "labels_trouves": sum(1 for e in els if e.get("label_propose")),
              "reseau": use_network}
    return plan.new("genres", els, {"reseau": use_network, "seulement_vides": only_missing}, resume,
                    lib.get("source"))
