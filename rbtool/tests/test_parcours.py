"""Parcours complets sur une bibliothèque simulée : recherche,
relocalisation, conversion, doublons, genres, loudness, fiches, journal et
annulation. Vérifie à chaque écriture que ContentID, cues, grille et
playlists sont intacts."""

import os
import shutil
import unittest

from fixtures import build_scenario, has_ffmpeg

from rbt import (anlz, audiofile, audioproc, config, convert, duplicates, execute, fiches, genres,
                 journal, library, plan, rbdb, relocate, search)
from rbt.index import FileIndex


@unittest.skipUnless(has_ffmpeg(), "ffmpeg requis pour fabriquer les fichiers de test")
class Parcours(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.env = build_scenario()
        cls.cfg = config.load()

    @classmethod
    def tearDownClass(cls):
        cls.env.cleanup()

    def lib(self):
        lib, _ = library.load(self.cfg)
        return lib

    def validate_and_run(self, p, appliquer, only=None):
        if only is not None:
            for el in p["elements"]:
                el["choix"] = el["cle"] in only
        plan.validate(p)
        plan.save(p)
        return execute.Runner(p, self.cfg, appliquer=appliquer).run()

    def content(self, cid, cols="FolderPath, FileNameL, FileType, FileSize, rb_local_usn"):
        return self.env.q("SELECT %s FROM djmdContent WHERE ID=?" % cols, (cid,))[0]

    def invariants(self, cid):
        """Ce qui ne doit jamais changer : cues, playlists, My Tags, BPM, grille."""
        e = self.env
        return (e.q("SELECT InMsec, OutMsec, Kind FROM djmdCue WHERE ContentID=? ORDER BY InMsec", (cid,)),
                e.q("SELECT PlaylistID, TrackNo FROM djmdSongPlaylist WHERE ContentID=? ORDER BY PlaylistID", (cid,)),
                e.q("SELECT MyTagID FROM djmdSongMyTag WHERE ContentID=?", (cid,)),
                e.q("SELECT BPM, Length, KeyID, Rating, Commnt FROM djmdContent WHERE ID=?", (cid,)),
                anlz.AnlzFile.load(e.anlz_path(cid)).get_beatgrid())

    # ------------------------------------------------------------------ tests
    def test_1_recherche(self):
        lib = self.lib()
        library.mark_existence(lib)
        s = search.Searcher(lib, FileIndex.scan([self.env.music]))
        res, _ = s.search("aphex xtal")
        self.assertEqual({r["id"] for r in res}, {"101", "104", "105"})
        res, n = s.search("manquant")
        self.assertEqual({r["id"] for r in res}, {"120", "121", "122", "130", "140"})
        lost = [r for r in res if r["id"] == "130"][0]
        self.assertIn("/Volumes/ANCIENNE/Musique/Mystery.wav", lost["emplacements_connus"])
        res, _ = s.search("label:hessle")
        self.assertEqual(len(res), 4)
        res, _ = s.search("hors:rb")
        self.assertTrue(any(r["path"].endswith("fichier_sans_rapport.wav") for r in res))

    def test_2_relocalisation(self):
        p = relocate.build_plan(self.lib(), [self.env.music], refresh_index=True)
        els = {e["cle"]: e for e in p["elements"]}
        # plus longue fin commune : « Musique » est partagé, la règle porte sur le volume
        self.assertEqual(p["resume"]["regles"][0], {"de": "/Volumes/ANCIENNE", "vers": self.env.vol, "morceaux": 3})
        for cid in ("120", "121", "122"):
            self.assertTrue(els[cid]["choix"], els[cid])
        self.assertTrue(els["130"]["nouveau"].endswith("fichier_sans_rapport.wav"))
        self.assertIn("même taille à l'octet", els["130"]["raisons"])
        self.assertEqual(els["140"]["verdict"], "decalage")       # mp3 -> wav : à vérifier
        self.assertFalse(els["140"]["choix"])
        els["130"]["choix"] = True
        before = {c: self.invariants(c) for c in ("120", "130")}
        usn0 = self.env.q("SELECT int_1 FROM agentRegistry")[0][0]
        # répétition : rien ne bouge
        r = self.validate_and_run(p, False)
        self.assertEqual(r["erreurs"], [])
        self.assertTrue(self.content("120")[0].startswith("/Volumes/ANCIENNE"))
        # application
        r = self.validate_and_run(p, True)
        self.assertEqual(r["erreurs"], [])
        self.assertEqual(self.content("120")[0], os.path.join(self.env.music, "Old/Lost1.wav"))
        self.assertEqual(self.content("130")[1], "fichier_sans_rapport.wav")
        self.assertGreater(self.env.q("SELECT int_1 FROM agentRegistry")[0][0], usn0)
        self.assertGreater(self.content("130")[4], 1)
        for c in ("120", "130"):
            self.assertEqual(self.invariants(c), before[c])
        self.assertEqual(anlz.AnlzFile.load(self.env.anlz_path("130")).get_path(), self.content("130")[0])
        self.assertTrue(os.path.isfile(r["base"]["snapshot"]))
        # annulation de l'un d'eux
        entry = [j for j in journal.entries() if "Mystery" in j["description"]][-1]
        execute.undo(entry["id"], self.cfg, appliquer=True)
        self.assertEqual(self.content("130")[0], "/Volumes/ANCIENNE/Musique/Mystery.wav")
        # l'ANLZ revient à sa sauvegarde (le chemin qu'il portait avant)
        self.assertEqual(anlz.AnlzFile.load(self.env.anlz_path("130")).get_path(),
                         os.path.join(self.env.music, "Divers/fichier_sans_rapport.wav"))
        self.assertTrue(journal.find(entry["id"])["annule_par"])

    def test_3_conversion(self):
        p = convert.build_plan(self.lib(), "universel", cfg=self.cfg)
        els = {e["cle"]: e for e in p["elements"]}
        self.assertEqual(els["102"]["action"], "entete")
        self.assertEqual(els["101"]["action"], "convertir")
        self.assertNotIn("103", els)                               # MP3 : déjà lisible partout
        self.assertEqual(els["101"]["apres"], {"format": "wav", "bits": 24, "frequence": 44100})
        flac = els["101"]["source"]
        before = {c: self.invariants(c) for c in ("101", "102")}
        orig_102 = els["102"]["source"]
        r = self.validate_and_run(p, True, only={"101", "102"})
        self.assertEqual(r["erreurs"], [])
        # 102 : même chemin, en-tête classique, échantillons identiques
        i = audiofile.probe(orig_102)
        self.assertEqual((i["extensible"], i["chunks"]), (False, ["fmt ", "data"]))
        q = [x for x in os.listdir(os.path.join(self.env.vol, ".rbtool-quarantaine")) if x != "manifeste.jsonl"]
        self.assertTrue(q)
        # 101 : FLAC -> WAV, FileType appris de la base (11), original en quarantaine
        wav = os.path.splitext(flac)[0] + ".wav"
        self.assertTrue(os.path.isfile(wav) and not os.path.exists(flac))
        row = self.content("101")
        self.assertEqual((row[0], row[1], row[2]), (wav, "Xtal.wav", 11))
        self.assertEqual(audiofile.probe(wav)["bit_depth"], 24)
        for c in ("101", "102"):
            self.assertEqual(self.invariants(c), before[c])
        self.assertEqual(anlz.AnlzFile.load(self.env.anlz_path("101")).get_path(), wav)
        # annulation : le FLAC revient, le WAV part en quarantaine, la base est restaurée
        entry = [j for j in journal.entries() if "Xtal.flac" in j["description"]][-1]
        execute.undo(entry["id"], self.cfg, appliquer=True)
        self.assertTrue(os.path.isfile(flac) and not os.path.exists(wav))
        self.assertEqual(self.content("101")[:3], (flac, "Xtal.flac", 5))
        self.assertEqual(anlz.AnlzFile.load(self.env.anlz_path("101")).get_path(), flac)
        self.assertEqual(self.invariants("101"), before["101"])

    def test_4_doublons(self):
        p = duplicates.build_plan(self.lib())
        groups = [e for e in p["elements"] if {"101", "104"} <= set(e["cle"].split("+"))]
        self.assertEqual(len(groups), 1)
        g = groups[0]
        self.assertNotIn("105", g["cle"])                          # radio edit : jamais un doublon
        self.assertFalse(g["choix"])                               # jamais coché d'office
        self.assertGreaterEqual(g["confiance"], 80)
        self.assertEqual(g["gagnant"]["id"], "101")
        loser_file = [x["chemin"] for x in g["perdants"]][0]
        r = self.validate_and_run(p, True, only={g["cle"]})
        self.assertEqual(r["erreurs"], [])
        # l'entrée de playlist « Set B » position 3 appartient maintenant au gagnant
        self.assertIn(3, [x[0] for x in self.env.q(
            "SELECT TrackNo FROM djmdSongPlaylist WHERE ContentID='101'")])
        self.assertFalse(os.path.exists(loser_file))
        self.assertEqual(len(self.env.q("SELECT ID FROM djmdContent WHERE ID='104'")), 1)  # rien supprimé

    def test_5_genres(self):
        p = genres.build_plan(self.lib())
        els = {e["cle"]: e for e in p["elements"]}
        self.assertEqual(els["103"]["genre_propose"], "Techno")
        # 3 morceaux du label seulement : proposé, mais à valider à la main
        self.assertEqual(els["103"]["niveau"], "a_valider")
        self.assertIn("label Hessle Audio", els["103"]["sources"][0])
        self.assertEqual(els["102"]["action"], "non_identifie")   # aucun signal : on laisse vide
        r = self.validate_and_run(p, True, only={"103"})
        self.assertEqual(r["erreurs"], [])
        g = self.env.q("SELECT g.Name FROM djmdContent c JOIN djmdGenre g ON g.ID=c.GenreID WHERE c.ID='103'")
        self.assertEqual(g[0][0], "Techno")
        self.assertEqual(len(self.env.q("SELECT ID FROM djmdGenre WHERE Name='Techno'")), 1)  # réutilisé

    def test_6_loudness(self):
        from rbt import loudness
        lib = self.lib()
        lib["tracks"] = [t for t in lib["tracks"] if t["id"] in ("110", "111", "112")]
        p = loudness.build_plan(lib, target=-30, ceiling=-1.0)
        self.assertTrue(p["elements"])
        el = p["elements"][0]
        self.assertLess(el["gain_db"], 0)
        dur0 = audiofile.probe(el["chemin"])["duration"]
        r = self.validate_and_run(p, True, only={el["cle"]})
        self.assertEqual(r["erreurs"], [])
        m = audioproc.measure_loudness(el["chemin"])
        self.assertAlmostEqual(m["lufs"], -30, delta=0.6)
        self.assertAlmostEqual(audiofile.probe(el["chemin"])["duration"], dur0, places=4)

    def test_7_fiches_et_xml(self):
        from rbt import rbxml
        lib = self.lib()
        n = fiches.refresh_all(lib, self.cfg)
        self.assertEqual(n, len(lib["tracks"]))
        f = fiches.load("101")
        self.assertEqual(len(f["rekordbox"]["cues"]), 2)
        self.assertTrue(f["rekordbox"]["grille"])
        out = os.path.join(self.env.root, "secours.xml")
        fiches.fiches_vers_xml([fiches.load(t["id"]) for t in lib["tracks"]], out)
        tracks, cues, _, _ = rbxml.read_xml(out)
        x = [t for t in tracks if t["title"] == "Xtal"][0]
        self.assertEqual([c["InMsec"] for c in cues[x["id"]]], [1000, 2500])
        self.assertTrue(x["grid_markers"])

    def test_8_garde_fous(self):
        p = convert.build_plan(self.lib(), "universel", cfg=self.cfg)
        with self.assertRaises(PermissionError):
            execute.Runner(p, self.cfg, appliquer=True).run()      # non validé
        plan.validate(p)
        p["elements"][0]["choix"] = not p["elements"][0]["choix"]
        self.assertFalse(plan.is_valid(p))                         # modifié après validation
        db = config.master_db_path(self.cfg)
        sess = rbdb.WriteSession(db, config.data_dir(), config.staging_dir(), check_running=False)
        with self.assertRaises(rbdb.DbError):
            with sess as s:
                s.update_content("101", {"BPM": 12000}, rbdb.FILE_COLUMNS)
        many = plan.new("genres", [{"cle": str(i), "action": "genre", "choix": True, "statut": "propose"}
                                   for i in range(11)])
        plan.validate(many)
        with self.assertRaises(execute.Refus):
            execute.Runner(many, self.cfg, appliquer=True).run()   # > 10 avant validation de l'écriture

    def test_10_etalonnage_mp3(self):
        lib = self.lib()
        lib["tracks"] = [t for t in lib["tracks"] if t["id"] == "103"]
        p = convert.build_plan(lib, "universel", ["mp3"], self.cfg)
        self.assertEqual(p["elements"][0]["statut"], "bloque")       # non étalonné : bloqué
        p = convert.build_plan(lib, "universel", ["mp3"], self.cfg, calibration=True)
        el = p["elements"][0]
        self.assertEqual((el["action"], el["statut"]), ("convertir_compresse", "propose"))
        r = self.validate_and_run(p, False, only={"103"})
        self.assertEqual(r["erreurs"], [])
        self.assertEqual(self.content("103")[0].endswith(".mp3"), True)  # répétition : rien ne bouge

    def test_11_api_interface(self):
        from rbt import server
        server._reset()
        t = server.act_tableau({})
        self.assertEqual(t["manquants"], 5)
        pls = server.act_playlists({})
        names = {p["nom"]: p for p in pls}
        self.assertEqual(names["Set A"]["morceaux"], 2)
        pl = server.act_playlist({"id": [names["Set A"]["id"]]})
        self.assertEqual([m["position"] for m in pl["morceaux"]], [1, 2])
        m = server.act_morceau({"id": ["101"]})
        self.assertEqual(len(m["cues"]), 2)
        self.assertTrue(m["grille"]["n"] > 0)
        self.assertIn("cdj", m)
        c = server.act_collection({"q": ["sans:genre"], "tri": ["title"]})
        self.assertTrue(all(not x["genre"] for x in c["morceaux"]))
        c = server.act_collection({"q": ['playlist:"set a"']})
        self.assertEqual(c["total"], 2)
        r = server.act_reglages({})
        self.assertEqual({d["cle"] for d in r["schema"]}, set(config.DEFAULTS))
        with self.assertRaises(ValueError):
            server.post_config({"inconnu": 1})
        caps = server.act_capacites({})
        self.assertTrue(caps["base_accessible"])

    def test_9_recon_xml_et_decalage(self):
        from rbt import recon
        lib = self.lib()
        r = recon.run(lib)
        self.assertEqual(r["filetype"][".wav"], 11)
        self.assertNotIn("risque", r["cdj"])  # le WAV EXTENSIBLE a été réparé au test 3
        # repli niveau 0 : lecture d'un export XML
        out = os.path.join(self.env.root, "export.xml")
        fiches.refresh_all(lib, self.cfg)
        fiches.fiches_vers_xml([fiches.load(t["id"]) for t in lib["tracks"]], out)
        xl = library.load_from_xml(out)
        self.assertEqual(len(xl["tracks"]), len(lib["tracks"]))
        self.assertTrue(recon.run(xl, probe_files=False)["morceaux"])
        # mesure du décalage MP3 : décodage avec et sans le retard d'encodeur
        mp3 = os.path.join(self.env.music, "Hessle/Track A.mp3")
        info = audiofile.probe(mp3)
        ms = audioproc.measure_offset_ms(mp3, mp3, gapless_ref="ffmpeg", gapless_other="brut")
        expected = (info["encoder_delay"] + 529) * 1000.0 / 44100
        self.assertAlmostEqual(ms, expected, delta=1.0)


if __name__ == "__main__":
    unittest.main()
