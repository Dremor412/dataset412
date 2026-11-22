"""Exécution des plans validés, et annulation.

Deux modes :
  repetition (défaut)  tout est fait sur des copies : audio converti dans le
                       staging, base modifiée sur une copie, ANLZ modifiés
                       en copie. Rien ne bouge sur la clé ni dans Rekordbox.
                       Le rapport dit ce qui se passerait.
  appliquer            fait réellement les opérations, journalise chaque
                       morceau avec son opération inverse.

Ordre des opérations en mode appliquer, pour un lot :
  1. fichiers : staging -> contrôle -> copie à côté de la cible ->
     original en quarantaine -> renommage final (chaque étape réversible) ;
  2. base : une seule session (instantané, copie, contrôle d'intégrité,
     remplacement) ; si elle échoue, les fichiers du lot sont remis en place ;
  3. ANLZ : sauvegarde puis réécriture atomique (PPTH, translation éventuelle).

Garde-fou du premier usage : tant que config.ecriture_validee est faux
(test d'écriture de l'étape 4 non fait), le mode appliquer est limité à
10 morceaux par plan.
"""

import os
import shutil
import time

from . import (anlz, audiofile, audioproc, compat, config, fsutil, journal, plan,
               quarantine, rbdb)

TEST_LIMIT = 10


class Refus(RuntimeError):
    pass


def _check_running():
    return os.environ.get("RBT_SANS_VERIF_RB") != "1"


class Runner(object):
    def __init__(self, pl, cfg=None, appliquer=False, log=None):
        self.plan = pl
        self.cfg = cfg or config.load()
        self.appliquer = appliquer
        self.log = log or (lambda *a: None)
        self.stage = os.path.join(config.staging_dir(), pl["id"] + time.strftime("-%H%M%S"))
        os.makedirs(self.stage, exist_ok=True)
        self.report = {"plan": pl["id"], "mode": "appliquer" if appliquer else "repetition",
                       "debut": time.strftime("%Y-%m-%d %H:%M:%S"), "elements": [], "erreurs": []}
        self.file_undo = []     # pile d'opérations fichier pour retour arrière du lot

    # --------------------------------------------------------------- entrée
    def run(self):
        caps = compat.capability_level()
        db = config.master_db_path(self.cfg)
        db_ok = caps["sqlcipher3"] or bool(db and os.path.isfile(db) and not rbdb.is_encrypted(db))
        level = (2 if caps.get("audio") else 1) if db_ok else 0
        plan.require_executable(self.plan, level)
        chosen = [e for e in self.plan["elements"] if e.get("choix") and e.get("statut") != "bloque"]
        if self.appliquer and not self.cfg.get("ecriture_validee") and len(chosen) > TEST_LIMIT:
            raise Refus("écriture non encore validée (étape 4) : %d morceaux au plus par plan, %d choisis"
                        % (TEST_LIMIT, len(chosen)))
        if not chosen:
            raise Refus("aucun élément choisi")
        handler = getattr(self, "_run_" + self.plan["type"])
        handler(chosen)
        self.report["fin"] = time.strftime("%Y-%m-%d %H:%M:%S")
        self.plan.setdefault("execution", []).append(
            {"le": self.report["fin"], "mode": self.report["mode"], "machine": config.machine_id(),
             "ok": sum(1 for e in self.report["elements"] if e.get("ok")),
             "erreurs": len(self.report["erreurs"]), "staging": self.stage})
        plan.save(self.plan)
        rp = os.path.join(config.data_dir(), "rapports", "%s-%s.json" % (self.plan["id"], self.report["mode"]))
        fsutil.atomic_write_json(rp, self.report)
        self.report["rapport"] = rp
        return self.report

    # -------------------------------------------------------- base de données
    def _session(self):
        db = config.master_db_path(self.cfg)
        if not db:
            raise Refus("master.db introuvable : l'exécution demande la base Rekordbox (niveau 1)")
        return rbdb.WriteSession(db, config.data_dir(), self.stage, appliquer=self.appliquer,
                                 check_running=_check_running())

    def _anlz_paths(self, conn, content_id):
        r = conn.execute("SELECT AnalysisDataPath FROM djmdContent WHERE ID=?", (content_id,)).fetchone()
        root = config.anlz_root(self.cfg)
        if not r or not r[0] or not root:
            return []
        stem = os.path.splitext(os.path.join(root, r[0].lstrip("/")))[0]
        return [p for p in (stem + ".DAT", stem + ".EXT", stem + ".2EX") if os.path.isfile(p)]

    def _rewrite_anlz(self, paths, new_audio_path, shift_ms=0):
        """Sauvegarde puis réécrit PPTH (+ translation). Renvoie les inverses."""
        inv = []
        bdir = os.path.join(config.data_dir(), "anlz_sauvegardes", self.plan["id"])
        for p in paths:
            a = anlz.AnlzFile.load(p)
            if a.tag("PPTH"):
                a.set_path(new_audio_path)
            if shift_ms:
                a.shift_times(shift_ms)
            data = a.build()
            anlz.AnlzFile.parse(data)  # relecture de contrôle
            rel = os.path.relpath(p, config.anlz_root(self.cfg))
            backup = os.path.join(bdir, rel)
            if self.appliquer:
                os.makedirs(os.path.dirname(backup), exist_ok=True)
                if not os.path.exists(backup):
                    shutil.copy2(p, backup)
                fsutil.atomic_write_bytes(p, data)
                inv.append({"type": "anlz", "sauvegarde": backup, "original": p})
            else:
                out = os.path.join(self.stage, "anlz", rel)
                fsutil.atomic_write_bytes(out, data)
                inv.append({"type": "anlz_copie", "copie": out})
        return inv

    @staticmethod
    def _file_columns(path, learned=None):
        info = audiofile.probe(path)
        ext = os.path.splitext(path)[1].lower()
        ftype, _how = rbdb.filetype_for(ext, learned)
        cols = {"FolderPath": path, "FileNameL": os.path.basename(path),
                "FileSize": os.path.getsize(path)}
        if ftype is not None:
            cols["FileType"] = ftype
        if info.get("bitrate"):
            cols["BitRate"] = int(info["bitrate"])
        if info.get("bit_depth"):
            cols["BitDepth"] = int(info["bit_depth"])
        if info.get("sample_rate"):
            cols["SampleRate"] = int(info["sample_rate"])
        return cols

    def _learned(self, conn):
        mapping, _ = rbdb.filetype_mapping(conn)
        return mapping

    # ------------------------------------------------------ opérations fichier
    def _place(self, staged, final, original, reason):
        """Met le fichier staged à la place final ; original -> quarantaine.
        Renvoie les opérations inverses (journal)."""
        inv = []
        tmp = os.path.join(os.path.dirname(final), ".rbt-%s.tmp" % os.getpid())
        shutil.copyfile(staged, tmp)
        with open(tmp, "rb") as f:
            os.fsync(f.fileno())
        if os.path.getsize(tmp) != os.path.getsize(staged):
            raise audioproc.AudioError("copie vers la clé incomplète")
        q = quarantine.put(original, reason, self.plan["id"])
        self.file_undo.append(("restore", q, original))
        inv.append({"type": "renommer", "de": original, "vers": q})
        os.rename(tmp, final)
        self.file_undo.append(("unplace", final, None))
        inv.insert(0, {"type": "retirer", "chemin": final})
        return inv

    def _rollback_files(self):
        for kind, a, b in reversed(self.file_undo):
            try:
                if kind == "restore":
                    if os.path.exists(b):
                        quarantine.put(b, "retour arrière (lot interrompu)", self.plan["id"])
                    quarantine.restore(a, b)
                elif kind == "unplace" and os.path.exists(a):
                    quarantine.put(a, "retour arrière (lot interrompu)", self.plan["id"])
            except OSError as e:
                self.report["erreurs"].append("retour arrière impossible pour %s : %s" % (a, e))
        self.file_undo = []

    def _finish(self, session_cm_result, items):
        """Journalise chaque élément réussi."""
        for it in items:
            el, inv, desc = it["el"], it["inverse"], it["desc"]
            if self.appliquer:
                e = journal.record(self.plan["type"], desc, inv, self.plan["id"],
                                   {"cle": el["cle"], "db": session_cm_result.get("snapshot")})
                it["journal"] = e["id"]
            self.report["elements"].append({"cle": el["cle"], "ok": True, "description": desc,
                                            "journal": it.get("journal"), "details": it.get("details")})

    def _batch(self, chosen, per_item):
        """Cadre commun : session base + éléments + retour arrière."""
        items = []
        sess = self._session()
        try:
            with sess as s:
                learned = self._learned(s.conn)
                for el in chosen:
                    n0, f0 = len(s.ops), len(self.file_undo)
                    s.conn.execute("SAVEPOINT element")
                    try:
                        r = per_item(s, el, learned)
                        s.conn.execute("RELEASE element")
                        if r:
                            r["db_ops"] = s.ops[n0:]
                            items.append(r)
                    except (audioproc.AudioError, anlz.AnlzError, rbdb.DbError, OSError) as e:
                        # L'élément raté est défait entièrement : base et fichiers.
                        s.conn.execute("ROLLBACK TO element")
                        s.conn.execute("RELEASE element")
                        del s.ops[n0:]
                        if self.appliquer and len(self.file_undo) > f0:
                            keep = self.file_undo[:f0]
                            self.file_undo = self.file_undo[f0:]
                            self._rollback_files()
                            self.file_undo = keep
                        self.report["erreurs"].append("%s : %s" % (el.get("titre") or el["cle"], e))
                        self.report["elements"].append({"cle": el["cle"], "ok": False, "erreur": str(e)})
        except Exception:
            if self.appliquer:
                self._rollback_files()
            raise
        self.report["base"] = sess.result
        # ANLZ après succès de la base
        for it in items:
            for (paths, newp, shift) in it.get("anlz", []):
                try:
                    it["inverse"].extend(self._rewrite_anlz(paths, newp, shift))
                except (anlz.AnlzError, OSError) as e:
                    self.report["erreurs"].append("ANLZ %s : %s" % (it["el"]["cle"], e))
            # inverse base : les valeurs « avant » des opérations de cet élément
            it["inverse"].append({"type": "db_lignes", "ops": it.get("db_ops", [])})
        self._finish(sess.result, items)

    # ------------------------------------------------------------ par type
    def _run_relocalisation(self, chosen):
        def item(s, el, learned):
            new = el.get("nouveau")
            if not new or not os.path.isfile(new):
                raise OSError("fichier candidat absent : %s" % new)
            cols = self._file_columns(new, learned)
            s.update_content(el["cle"], cols, rbdb.FILE_COLUMNS)
            desc = "Relié « %s » : %s -> %s" % (el.get("titre"), el.get("ancien"), new)
            if el.get("verdict") == "reanalyse":
                desc += " (à ré-analyser dans Rekordbox)"
            return {"el": el, "inverse": [], "desc": desc,
                    "anlz": [(self._anlz_paths(s.conn, el["cle"]), new, 0)]}
        self._batch(chosen, item)

    def _run_conversion(self, chosen):
        prof = self.plan["parametres"].get("profil", "universel")
        offsets = self.cfg.get("decalages_ms") or {}
        gapless = self.cfg.get("mode_gapless") or {}

        def item(s, el, learned):
            src = el["source"]
            if not os.path.isfile(src):
                raise OSError("source absente : %s" % src)
            staged = os.path.join(self.stage, "audio", el["cle"] + os.path.splitext(el["cible"])[1])
            os.makedirs(os.path.dirname(staged), exist_ok=True)
            info = audiofile.probe(src)
            shift = 0
            if el["action"] == "entete":
                audioproc.rewrite_wav_header(src, staged)
                if not audioproc.pcm_data_equal(src, staged):
                    raise audioproc.AudioError("échantillons différents après réécriture d'en-tête")
            elif el["action"] in ("convertir", "convertir_compresse"):
                if el["action"] == "convertir_compresse":
                    codec = info.get("codec")
                    if not (self.cfg.get("decalage_mesure") or {}).get(codec) and \
                            not self.plan["parametres"].get("etalonnage"):
                        raise audioproc.AudioError("étalonnage %s non fait" % codec)
                    shift = int(offsets.get(codec, 0))
                fmt, bits, rate = el["apres"]["format"], el["apres"]["bits"], el["apres"]["frequence"]
                if fmt == "wav":
                    audioproc.transcode_to_wav(src, staged, bits=bits, rate=rate,
                                               gapless=gapless.get(info.get("codec"), "ffmpeg"))
                elif fmt == "aiff":
                    audioproc.transcode_generic(src, staged, "aiff",
                                                ["-c:a", "pcm_s24be" if bits == 24 else "pcm_s16be",
                                                 "-ar", str(rate)])
                else:
                    audioproc.transcode_generic(src, staged, "flac", ["-compression_level", "8"])
            else:
                return None
            out = audiofile.probe(staged)
            lvl, why = audiofile.cdj_compat(out)
            if fmt_ok(el, out, lvl) is not True:
                raise audioproc.AudioError("contrôle de sortie : %s %s" % (lvl, why))
            d0, d1 = info.get("duration"), out.get("duration")
            if info.get("lossless") and d0 and d1 and abs(d0 - d1) > 0.002:
                raise audioproc.AudioError("durée modifiée : %.4f s -> %.4f s" % (d0, d1))
            details = {"duree_avant": d0, "duree_apres": d1, "staging": staged, "decalage_ms": shift}
            final = el["cible"]
            inv = []
            if self.appliquer:
                inv = self._place(staged, final, src, "remplacé par conversion (%s)" % prof)
                cols = self._file_columns(final, learned)
            else:
                cols = self._file_columns(staged, learned)
                cols["FolderPath"], cols["FileNameL"] = final, os.path.basename(final)
            s.update_content(el["cle"], cols, rbdb.FILE_COLUMNS)
            if shift:
                s.shift_cues(el["cle"], shift)
            desc = "Converti « %s » : %s -> %s" % (el.get("titre"), os.path.basename(src), os.path.basename(final))
            if el["action"] == "entete":
                desc = "En-tête WAV réparé « %s » (échantillons identiques)" % el.get("titre")
            return {"el": el, "inverse": inv, "desc": desc, "details": details,
                    "anlz": [(self._anlz_paths(s.conn, el["cle"]), final, shift)]}

        def fmt_ok(el, out, lvl):
            want = el["apres"]["format"]
            if out.get("format") != want:
                return False
            if want == "wav" and (out.get("extensible") or out.get("codec") != "pcm"):
                return False
            return lvl in ("universel", "recent") if want == "flac" else lvl == "universel"
        self._batch(chosen, item)

    def _run_loudness(self, chosen):
        def item(s, el, learned):
            src = el["chemin"]
            info = audiofile.probe(src)
            ext = os.path.splitext(src)[1].lower()
            staged = os.path.join(self.stage, "audio", el["cle"] + ext)
            os.makedirs(os.path.dirname(staged), exist_ok=True)
            if info.get("format") == "wav":
                audioproc.transcode_to_wav(src, staged, bits=info.get("bit_depth") if info.get("bit_depth") in (16, 24) else 24,
                                           gain_db=el["gain_db"])
            elif info.get("format") in ("aiff", "flac"):
                bits = 24 if (info.get("bit_depth") or 16) > 16 else 16
                codec = {"aiff": "pcm_s%dbe" % bits, "flac": "flac"}[info["format"]]
                audioproc.transcode_generic(src, staged, info["format"],
                                            ["-af", "volume=%.4fdB:precision=double" % el["gain_db"],
                                             "-c:a", codec, "-dither_method", "triangular"])
            else:
                raise audioproc.AudioError("source compressée : convertir d'abord")
            m = audioproc.measure_loudness(staged)
            ceiling = self.plan["parametres"].get("plafond_dbtp", -1.0)
            if m["peak_dbtp"] is not None and m["peak_dbtp"] > ceiling + 0.3:
                raise audioproc.AudioError("crête %.2f dBTP au-dessus du plafond après gain" % m["peak_dbtp"])
            d0, d1 = info.get("duration"), audiofile.probe(staged).get("duration")
            if d0 and d1 and abs(d0 - d1) > 0.002:
                raise audioproc.AudioError("durée modifiée")
            inv = []
            if self.appliquer:
                inv = self._place(staged, src, src, "remplacé par gain %+.1f dB" % el["gain_db"])
                s.update_content(el["cle"], {"FileSize": os.path.getsize(src)}, rbdb.FILE_COLUMNS)
            else:
                s.update_content(el["cle"], {"FileSize": os.path.getsize(staged)}, rbdb.FILE_COLUMNS)
            return {"el": el, "inverse": inv,
                    "desc": "Gain %+.1f dB sur « %s » (%.1f -> %.1f LUFS)" % (el["gain_db"], el.get("titre"),
                                                                             el["lufs"], m["lufs"]),
                    "details": {"apres": m}}
        self._batch(chosen, item)

    def _run_genres(self, chosen):
        def item(s, el, learned):
            if el["action"] != "genre" and not el.get("label_propose"):
                return None
            parts = []
            if el["action"] == "genre" and el.get("genre_propose"):
                s.set_genre(el["cle"], el["genre_propose"])
                parts.append("genre « %s »" % el["genre_propose"])
            if el.get("label_propose") and el.get("ecrire_label", True):
                s.set_label(el["cle"], el["label_propose"])
                parts.append("label « %s »" % el["label_propose"])
            return {"el": el, "inverse": [], "desc": "« %s » : %s" % (el.get("titre"), ", ".join(parts))}
        self._batch(chosen, item)

    def _run_doublons(self, chosen):
        def item(s, el, learned):
            win = el["gagnant"]["id"]
            inv = []
            moved = 0
            for lo in el["perdants"]:
                op = s.remap_playlist_entries(lo["id"], win)
                moved += len(op["deplacees"])
                if lo.get("present") and os.path.isfile(lo["chemin"]):
                    if self.appliquer:
                        q = quarantine.put(lo["chemin"], "doublon de %s" % el["gagnant"]["chemin"], self.plan["id"])
                        self.file_undo.append(("restore", q, lo["chemin"]))
                        inv.append({"type": "renommer", "de": lo["chemin"], "vers": q})
            return {"el": el, "inverse": inv,
                    "desc": "Doublon « %s » : %d entrée(s) de playlist reportées sur le gagnant, "
                            "%d fichier(s) en quarantaine" % (el["gagnant"]["titre"], moved,
                                                              sum(1 for i in inv if i["type"] == "renommer"))}
        self._batch(chosen, item)


# ------------------------------------------------------------------ annulation

def undo(entry_id, cfg=None, appliquer=False):
    """Annule une action du journal. En répétition, décrit seulement."""
    cfg = cfg or config.load()
    e = journal.find(entry_id)
    if not e:
        raise Refus("action %s introuvable" % entry_id)
    if e.get("annule_par"):
        raise Refus("déjà annulée par %s" % e["annule_par"])
    steps = list(reversed(e.get("inverse") or []))
    desc = []
    db_ops = [op for st in steps if st["type"] == "db_lignes" for op in st["ops"]]
    if not appliquer:
        for st in steps:
            desc.append(_describe(st))
        return {"mode": "repetition", "etapes": desc}
    stage = os.path.join(config.staging_dir(), "annulation-" + entry_id)
    os.makedirs(stage, exist_ok=True)
    # 1. base
    if db_ops:
        sess = rbdb.WriteSession(config.master_db_path(cfg), config.data_dir(), stage, appliquer=True,
                                 check_running=_check_running())
        with sess as s:
            for op in reversed(db_ops):
                if op["op"] == "update_content":
                    s.update_content(op["id"], op["avant"], rbdb.FILE_COLUMNS + rbdb.GENRE_COLUMNS)
                elif op["op"] == "shift_cues":
                    s.shift_cues(op["id"], -op["delta_ms"])
                elif op["op"] == "remap_playlists":
                    for ent in op["deplacees"]:
                        s.conn.execute("UPDATE djmdSongPlaylist SET ContentID=? WHERE ID=?", (op["de"], ent["entry"]))
                        s._touch("djmdSongPlaylist", "ID", ent["entry"])
        desc.append("base restaurée (%d opérations)" % len(db_ops))
    # 2. fichiers et ANLZ
    for st in steps:
        if st["type"] == "retirer" and os.path.exists(st["chemin"]):
            quarantine.put(st["chemin"], "annulation %s" % entry_id)
            desc.append(_describe(st))
        elif st["type"] == "renommer":
            if os.path.exists(st["vers"]):
                quarantine.restore(st["vers"], st["de"])
                desc.append(_describe(st))
        elif st["type"] == "anlz":
            cur_backup = st["original"] + ".rbt-avant-annulation"
            if os.path.exists(st["original"]) and not os.path.exists(cur_backup):
                shutil.copy2(st["original"], cur_backup)
            fsutil.atomic_write_bytes(st["original"], open(st["sauvegarde"], "rb").read())
            desc.append(_describe(st))
    journal.record("annulation", "Annulation de : %s" % e["description"],
                   [{"type": "aucune", "raison": "rejouer le plan d'origine pour refaire"}],
                   e.get("plan"), {"annule": entry_id})
    return {"mode": "appliquer", "etapes": desc}


def _describe(st):
    t = st["type"]
    if t == "renommer":
        return "remettre %s depuis la quarantaine" % st["de"]
    if t == "retirer":
        return "mettre %s en quarantaine" % st["chemin"]
    if t == "anlz":
        return "restaurer l'analyse %s" % os.path.basename(st["original"])
    if t == "db_lignes":
        return "remettre %d valeur(s) en base" % len(st["ops"])
    return t
