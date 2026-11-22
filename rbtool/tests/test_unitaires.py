"""Tests unitaires : titres, en-têtes audio, ANLZ, compatibilité CDJ,
grilles, gains. python3 -m unittest discover -s tests"""

import os
import random
import struct
import unittest

from fixtures import Env, ffmpeg_encode, has_ffmpeg, write_wav

from rbt import anlz, audiofile, audioproc, gridcheck, loudness, titles


class Titres(unittest.TestCase):
    def test_cas_reels(self):
        cas = {
            "Xtal (Original Mix)": ("xtal", []),
            "Burial – Archangel [320kbps]": ("burial archangel", []),
            "Archangel_final_copy2": ("archangel", []),
            "PREMIERE: Artist [HES007]": ("artist", []),
            "Xtal - Radio Edit": ("xtal", ["edit", "radio"]),
            "Track (Bicep Remix)": ("track", ["par:bicep", "remix"]),
            "Song 2": ("song 2", []),
            "Café Del Mar": ("cafe del mar", []),
        }
        for t, want in cas.items():
            self.assertEqual(titles.normalize_title(t), want, t)

    def test_artistes(self):
        self.assertEqual(titles.normalize_artist("Joy Orbison feat. Boddika"), ["boddika", "joy orbison"])
        self.assertEqual(titles.normalize_artist("Ben UFO & Pearson Sound"), ["ben ufo", "pearson sound"])


class EnTetes(unittest.TestCase):
    def setUp(self):
        self.env = Env()

    def tearDown(self):
        self.env.cleanup()

    def test_wav_classique_et_extensible(self):
        a = write_wav(os.path.join(self.env.vol, "a.wav"), seconds=1)
        b = write_wav(os.path.join(self.env.vol, "b.wav"), seconds=1, bits=24, extensible=True, extra_chunk=True)
        ia, ib = audiofile.probe(a), audiofile.probe(b)
        self.assertEqual((ia["codec"], ia["bit_depth"], ia["sample_rate"], ia["extensible"]), ("pcm", 16, 44100, False))
        self.assertAlmostEqual(ia["duration"], 1.0, places=3)
        self.assertEqual((ib["codec"], ib["bit_depth"], ib["extensible"]), ("pcm", 24, True))
        self.assertEqual(ib["tags"].get("title"), "Titre")
        self.assertEqual(audiofile.cdj_compat(ia)[0], "universel")
        self.assertEqual(audiofile.cdj_compat(ib)[0], "risque")

    def test_reecriture_entete_bit_exacte(self):
        b = write_wav(os.path.join(self.env.vol, "b.wav"), seconds=1, bits=24, extensible=True, extra_chunk=True)
        out = os.path.join(self.env.vol, "b2.wav")
        audioproc.rewrite_wav_header(b, out)
        i = audiofile.probe(out)
        self.assertEqual((i["wav_format_tag"], i["extensible"], i["bit_depth"], i["chunks"]), (1, False, 24, ["fmt ", "data"]))
        self.assertTrue(audioproc.pcm_data_equal(b, out))
        self.assertEqual(audiofile.cdj_compat(i)[0], "universel")
        import wave
        with wave.open(out) as w:  # le module wave standard doit le relire
            self.assertEqual(w.getsampwidth(), 3)

    def test_compat_hi_res_et_flottant(self):
        self.assertEqual(audiofile.cdj_compat({"format": "wav", "codec": "pcm", "sample_rate": 96000,
                                               "bit_depth": 24, "channels": 2})[0], "recent")
        self.assertEqual(audiofile.cdj_compat({"format": "wav", "codec": "float", "sample_rate": 44100,
                                               "bit_depth": 32, "channels": 2})[0], "illisible")
        self.assertEqual(audiofile.cdj_compat({"format": "flac", "codec": "flac", "sample_rate": 44100,
                                               "bit_depth": 16, "channels": 2})[0], "recent")

    @unittest.skipUnless(has_ffmpeg(), "ffmpeg absent")
    def test_formats_ffmpeg(self):
        src = write_wav(os.path.join(self.env.vol, "s.wav"), seconds=3)
        mp3 = ffmpeg_encode(src, os.path.join(self.env.vol, "s.mp3"),
                            ["-c:a", "libmp3lame", "-b:a", "192k", "-metadata", "genre=Techno",
                             "-metadata", "comment=https://artiste.bandcamp.com/track/x",
                             "-metadata", "publisher=Hessle Audio"])
        flac = ffmpeg_encode(src, os.path.join(self.env.vol, "s.flac"), ["-metadata", "genre=House"])
        aiff = ffmpeg_encode(src, os.path.join(self.env.vol, "s.aiff"), [])
        m4a = ffmpeg_encode(src, os.path.join(self.env.vol, "s.m4a"), ["-c:a", "aac", "-b:a", "128k",
                                                                        "-metadata", "genre=Dub"])
        w24 = ffmpeg_encode(src, os.path.join(self.env.vol, "s24.wav"), ["-c:a", "pcm_s24le"])
        im = audiofile.probe(mp3)
        self.assertEqual((im["format"], im["sample_rate"], im["tags"].get("genre"), im["tags"].get("label")),
                         ("mp3", 44100, "Techno", "Hessle Audio"))
        self.assertIn("bandcamp_url", im["tags"])
        self.assertIsNotNone(im["encoder_delay"])
        self.assertAlmostEqual(im["duration"], 3.0, delta=0.06)
        fi = audiofile.probe(flac)
        self.assertEqual((fi["format"], fi["bit_depth"], fi["tags"].get("genre")), ("flac", 16, "House"))
        self.assertAlmostEqual(fi["duration"], 3.0, places=3)
        ai = audiofile.probe(aiff)
        self.assertEqual((ai["format"], ai["sample_rate"], ai["bit_depth"]), ("aiff", 44100, 16))
        self.assertAlmostEqual(ai["duration"], 3.0, places=3)
        mi = audiofile.probe(m4a)
        self.assertEqual((mi["format"], mi["codec"], mi["tags"].get("genre")), ("m4a", "aac", "Dub"))
        # ffmpeg écrit WAVE_FORMAT_EXTENSIBLE en 24 bits : la raison de notre écrivain maison
        self.assertTrue(audiofile.probe(w24)["extensible"])

    @unittest.skipUnless(has_ffmpeg(), "ffmpeg absent")
    def test_transcodage_pcm_classique(self):
        src = write_wav(os.path.join(self.env.vol, "s.wav"), seconds=2, bits=24)
        flac = ffmpeg_encode(src, os.path.join(self.env.vol, "s.flac"), [])
        out = os.path.join(self.env.vol, "o.wav")
        r = audioproc.transcode_to_wav(flac, out)
        i = audiofile.probe(out)
        self.assertEqual((i["extensible"], i["bit_depth"], i["sample_rate"]), (False, 24, 44100))
        self.assertEqual(r["frames"], 88200)
        self.assertTrue(audioproc.pcm_data_equal(src, out))  # FLAC -> WAV : sans perte, bit à bit


class Anlz(unittest.TestCase):
    def test_aller_retour_et_chemin(self):
        beats = [((i % 4) + 1, 12800, 30 + int(i * 468.75)) for i in range(640)]
        data = anlz.make_test_file("/Volumes/MUSIQUE/a.mp3", beats, cues=[(1, 1000), (2, 5000)])
        a = anlz.AnlzFile.parse(data)
        self.assertEqual(a.build(), data)
        self.assertEqual(a.get_path(), "/Volumes/MUSIQUE/a.mp3")
        self.assertEqual(len(a.get_beatgrid()), 640)
        a.set_path("/Volumes/MUSIQUE/Dossier é/a.wav")
        b = anlz.AnlzFile.parse(a.build())
        self.assertEqual(b.get_path(), "/Volumes/MUSIQUE/Dossier é/a.wav")
        self.assertEqual(b.get_beatgrid(), a.get_beatgrid())
        self.assertEqual(struct.unpack(">I", b.build()[8:12])[0], len(b.build()))

    def test_translation(self):
        beats = [((i % 4) + 1, 12800, 30 + i * 469) for i in range(16)]
        a = anlz.AnlzFile.parse(anlz.make_test_file("/x.mp3", beats, cues=[(1, 1000)]))
        a.shift_times(-25)
        g = a.get_beatgrid()
        self.assertEqual([x[2] for x in g], [5 + i * 469 for i in range(16)])
        self.assertEqual([c["time"] for c in a.get_cues()], [975])
        with self.assertRaises(anlz.AnlzError):
            a.shift_times(-100)

    def test_contre_pyrekordbox(self):
        try:
            from pyrekordbox.anlz import AnlzFile as PyAnlz
        except Exception:
            self.skipTest("pyrekordbox absent")
        import tempfile
        beats = [((i % 4) + 1, 12400, 100 + i * 484) for i in range(32)]
        a = anlz.AnlzFile.parse(anlz.make_test_file("/Volumes/K/t.mp3", beats, cues=[(1, 1234), (2, 5678)]))
        a.set_path("/Volumes/K/t é.wav")
        a.shift_times(12)
        with tempfile.NamedTemporaryFile(suffix=".DAT", delete=False) as f:
            f.write(a.build())
        p = PyAnlz.parse_file(f.name)
        self.assertEqual(p.get_tag("PPTH").content.path, "/Volumes/K/t é.wav")
        q = p.get_tag("PQTZ")
        self.assertEqual(list(q.content.entries[i].time for i in range(32)), [112 + i * 484 for i in range(32)])
        self.assertEqual([e.time for e in p.get_tag("PCOB").content.entries], [1246, 5690])
        os.unlink(f.name)


class Grilles(unittest.TestCase):
    def base(self, n=640, step=468.75, start=30):
        return [[(i % 4) + 1, 12800, int(round(start + i * step))] for i in range(n)]

    def test_verdicts(self):
        g = self.base()
        self.assertEqual(gridcheck.compare(g, g)["verdict"], "IDENTIQUE")
        sh = [[b, t, ms + 24] for b, t, ms in g]
        r = gridcheck.compare(g, sh)
        self.assertEqual((r["verdict"], r["correction_ms"]), ("DECALAGE CONSTANT", -24))
        down = [[(b % 4) + 1, t, ms] for b, t, ms in g]
        self.assertEqual(gridcheck.compare(g, down)["verdict"], "DOWNBEAT DEPLACE")
        stretch = self.base(step=468.75 * 1.0004)
        self.assertEqual(gridcheck.compare(g, stretch)["verdict"], "GRILLE DEFORMEE")
        self.assertEqual(gridcheck.compare(g, self.base(n=641))["verdict"], "GRILLE RECALCULEE")


class Gains(unittest.TestCase):
    def test_20000_cas(self):
        rnd = random.Random(7)
        for _ in range(20000):
            lufs = rnd.uniform(-25, -4)
            peak = rnd.uniform(lufs + 3, 1.5)
            tgt = rnd.uniform(-14, -7)
            g, st, _ = loudness.compute_gain(lufs, peak, tgt, -1.0)
            if g > 0:
                self.assertLessEqual(peak + g, -1.0 + 1e-6)       # jamais d'écrêtage
                self.assertGreater(tgt - lufs, 0)                   # jamais de mauvais sens
            if tgt - lufs > 0:
                self.assertGreaterEqual(g, 0)                       # un morceau qui monte ne descend pas
            if g < 0:
                self.assertAlmostEqual(g, round(tgt - lufs, 2), places=6)  # atténuation exacte
            if g:
                self.assertGreaterEqual(abs(g), loudness.MIN_GAIN)


if __name__ == "__main__":
    unittest.main()
