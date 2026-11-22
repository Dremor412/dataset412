"""Audit de la collection (lecture seule).

Les trois chiffres qui commandent la suite :
  - la correspondance extension -> FileType (avant toute écriture) ;
  - la part de MP3/AAC (l'étalonnage est-il une formalité ?) ;
  - les fréquences d'échantillonnage.
Plus : lisibilité CDJ fichier par fichier (dont les WAV EXTENSIBLE),
champs MPEG des cues des morceaux WAV natifs (ce que Rekordbox y met), état
de l'analyse, provenances, doublons probables, morceaux manquants.
"""

import os

from . import audiofile, duplicates


def run(lib, probe_files=True, limit=None):
    tracks = lib["tracks"]
    r = {"source": lib.get("source"), "morceaux": len(tracks),
         "filetype": lib.get("filetype_map"), "filetype_detail": lib.get("filetype_counts")}
    ext, rates, depths, cdj, prov = {}, {}, {}, {}, {}
    missing, cues_total, unanalysed, examples = 0, 0, 0, {}
    playlists = set()
    mytags = set()
    for t in tracks:
        e = os.path.splitext(t.get("path") or "")[1].lower() or "?"
        ext[e] = ext.get(e, 0) + 1
        cues_total += len(t.get("cues") or [])
        for p in t.get("playlists") or []:
            playlists.add(p["playlist"])
        mytags.update(t.get("mytags") or [])
        if not t.get("analysed") and lib.get("source") == "master.db":
            unanalysed += 1
        pl = (t.get("path") or "").lower()
        src = "soulseek" if "soulseek" in pl or "slsk" in pl else \
            "bandcamp" if "bandcamp" in pl or "bandcamp.com" in (t.get("comment") or "").lower() else \
            "soundcloud" if "soundcloud" in pl or "soundcloud" in (t.get("comment") or "").lower() else "autre"
        prov[src] = prov.get(src, 0) + 1
    probed = 0
    for t in tracks:
        if not t.get("path") or not os.path.isfile(t["path"]):
            missing += 1
            continue
        if not probe_files or (limit and probed >= limit):
            continue
        info = audiofile.probe(t["path"])
        probed += 1
        rates[str(info.get("sample_rate"))] = rates.get(str(info.get("sample_rate")), 0) + 1
        depths[str(info.get("bit_depth"))] = depths.get(str(info.get("bit_depth")), 0) + 1
        lvl, why = audiofile.cdj_compat(info)
        t["cdj"] = lvl
        cdj[lvl] = cdj.get(lvl, 0) + 1
        if lvl != "universel" and len(examples.setdefault(lvl, [])) < 10:
            examples[lvl].append({"chemin": t["path"], "raisons": why})
    lossy = sum(v for k, v in ext.items() if k in (".mp3", ".m4a", ".aac"))
    # Que met Rekordbox dans les champs MPEG des cues d'un WAV natif ?
    mpeg_wav = {"cues": 0, "InMpegFrame_non_nul": 0, "InMpegAbs_non_nul": 0}
    for t in tracks:
        if (t.get("path") or "").lower().endswith(".wav"):
            for c in t.get("cues") or []:
                mpeg_wav["cues"] += 1
                if c.get("InMpegFrame"):
                    mpeg_wav["InMpegFrame_non_nul"] += 1
                if c.get("InMpegAbs"):
                    mpeg_wav["InMpegAbs_non_nul"] += 1
    groups = duplicates.find_groups(lib)
    r.update(extensions=ext, part_compressee=round(100.0 * lossy / max(1, len(tracks)), 1),
             frequences=rates, profondeurs=depths, cdj=cdj, exemples_cdj=examples,
             fichiers_examines=probed, manquants=missing, cues=cues_total,
             playlists=len(playlists), mytags=sorted(mytags), non_analyses=unanalysed,
             provenances=prov, champs_mpeg_wav=mpeg_wav,
             doublons_probables=len(groups),
             sans_genre=sum(1 for t in tracks if not t.get("genre")),
             sans_label=sum(1 for t in tracks if not t.get("label")))
    return r


def format_text(r):
    L = ["Audit de la collection (%s) — %d morceaux" % (r["source"], r["morceaux"]), "=" * 60]
    L.append("Extensions : %s" % r["extensions"])
    L.append("Part MP3/AAC : %s %%" % r["part_compressee"])
    L.append("Fréquences : %s" % r["frequences"])
    L.append("Profondeurs : %s" % r["profondeurs"])
    if r.get("filetype"):
        L.append("Correspondance FileType (apprise de la base) : %s" % r["filetype"])
        multi = {k: v for k, v in (r.get("filetype_detail") or {}).items() if len(v) > 1}
        if multi:
            L.append("  ATTENTION codes multiples pour une extension : %s" % multi)
    L.append("Lisibilité CDJ : %s" % r["cdj"])
    for lvl, ex in r["exemples_cdj"].items():
        L.append("  %s, exemples :" % lvl)
        for e in ex[:5]:
            L.append("    %s — %s" % (e["chemin"], "; ".join(e["raisons"])))
    L.append("Cues : %d   Playlists : %d   My Tags : %d" % (r["cues"], r["playlists"], len(r["mytags"])))
    L.append("Champs MPEG des cues de WAV natifs : %s" % r["champs_mpeg_wav"])
    L.append("Manquants : %d   Non analysés : %d" % (r["manquants"], r["non_analyses"]))
    L.append("Sans genre : %d   Sans label : %d" % (r["sans_genre"], r["sans_label"]))
    L.append("Provenances : %s" % r["provenances"])
    L.append("Groupes de doublons probables : %d" % r["doublons_probables"])
    return "\n".join(L)
