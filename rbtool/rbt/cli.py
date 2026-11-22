"""Ligne de commande : python3 rbt.py <commande> ...  (aide : -h)"""

import argparse
import json
import os
import sys

from . import compat, config, fsutil, library, plan


def _out(obj, as_json):
    if as_json:
        print(json.dumps(obj, ensure_ascii=False, indent=2))
    return obj


def _lib(args):
    cfg = config.load()
    if getattr(args, "xml", None):
        cfg["xml"] = args.xml
    if getattr(args, "db", None):
        cfg["master_db"] = args.db
    lib, notes = library.load(cfg, prefer=getattr(args, "source", None))
    for n in notes:
        print("note :", n, file=sys.stderr)
    return cfg, lib


def _roots(cfg, args):
    roots = getattr(args, "racine", None) or [cfg.get("dossier_musique") or cfg.get("volume")]
    roots = [r for r in roots if r]
    if not roots:
        sys.exit("indiquez --racine /Volumes/MA_CLE (ou « volume » dans data/config.json)")
    return roots


def _show_plan(p):
    print("Plan %s (%s) — %d éléments, %d cochés" % (p["id"], p["type"], len(p["elements"]),
                                                     sum(1 for e in p["elements"] if e.get("choix"))))
    for k, v in (p.get("resume") or {}).items():
        print("  %s : %s" % (k, v))
    print("Fichier : %s" % plan.path_of(p["id"]))
    print("À relire, puis : python3 rbt.py plan valider %s" % p["id"])


def cmd_doctor(a):
    from . import doctor
    d = doctor.run(a.volume or [], network=not a.hors_ligne)
    txt = doctor.format_text(d)
    print(txt)
    out = os.path.join(config.data_dir(), "rapports", "diagnostic-%s.txt" % config.machine_id().split(" ")[0])
    fsutil.atomic_write_bytes(out, (txt + "\n").encode("utf-8"))
    fsutil.atomic_write_json(out.replace(".txt", ".json"), d)
    print("\nÉcrit : %s" % out)


def cmd_config(a):
    cfg = config.load()
    for kv in a.reglage or []:
        k, v = kv.split("=", 1)
        try:
            v = json.loads(v)
        except ValueError:
            pass
        cfg[k] = v
    if a.reglage:
        config.save(cfg)
    print(json.dumps(cfg, ensure_ascii=False, indent=2))


def cmd_lire(a):
    cfg, lib = _lib(a)
    library.mark_existence(lib)
    print("%d morceaux lus depuis %s ; %d manquants. Instantané : %s" % (
        len(lib["tracks"]), lib["source"], sum(1 for t in lib["tracks"] if not t["exists"]),
        library.snapshot_path()))


def cmd_recon(a):
    from . import recon
    cfg, lib = _lib(a)
    r = recon.run(lib, probe_files=not a.sans_fichiers, limit=a.limite)
    print(recon.format_text(r))
    out = os.path.join(config.data_dir(), "rapports", "recon.json")
    fsutil.atomic_write_json(out, r)
    print("\nÉcrit : %s" % out)


def cmd_chercher(a):
    from . import search
    from .index import FileIndex
    cfg, lib = _lib(a)
    library.mark_existence(lib)
    idx = None
    if cfg.get("volume") or a.racine:
        idx = FileIndex.get(_roots(cfg, a))
    res, n = search.Searcher(lib, idx).search(" ".join(a.requete), limit=a.limite)
    if a.json:
        return _out(res, True)
    for t in res:
        flag = "MANQUANT " if t.get("exists") is False else ("HORS RB  " if t.get("hors_rb") else "")
        print("%s%s — %s  [%s]  %s" % (flag, t.get("artist"), t.get("title"), t.get("genre") or "", t.get("path")))
        for p in t.get("emplacements_connus", [])[1:]:
            print("          était aussi : %s" % p)
    print("%d résultat(s)" % n)


def cmd_fiches(a):
    from . import fiches
    cfg, lib = _lib(a)
    if a.vers_xml:
        allf = [fiches.load(t["id"]) for t in lib["tracks"]]
        allf = [f for f in allf if f]
        print("XML écrit :", fiches.fiches_vers_xml(allf, a.vers_xml), "(%d morceaux)" % len(allf))
        return
    n = fiches.refresh_all(lib, cfg, beside=a.a_cote or cfg.get("fiches_a_cote"),
                           progress=lambda i, n: print("  %d/%d" % (i, n), file=sys.stderr))
    print("%d fiches à jour dans %s" % (n, os.path.join(config.data_dir(), "fiches")))


def cmd_relocaliser(a):
    from . import relocate
    cfg, lib = _lib(a)
    p = relocate.build_plan(lib, _roots(cfg, a), refresh_index=a.reindexer)
    plan.save(p)
    _show_plan(p)


def cmd_doublons(a):
    from . import duplicates
    cfg, lib = _lib(a)
    p = duplicates.build_plan(lib, acoustic=a.acoustique, min_score=a.score_min)
    plan.save(p)
    _show_plan(p)


def cmd_convertir(a):
    from . import convert
    cfg, lib = _lib(a)
    if a.seulement:
        ids = set(a.seulement.split(","))
        lib["tracks"] = [t for t in lib["tracks"] if t["id"] in ids]
    p = convert.build_plan(lib, a.profil or cfg.get("profil_conversion", "universel"),
                           [x.strip().lstrip(".") for x in (a.forcer or "").split(",") if x.strip()], cfg,
                           calibration=a.etalonnage)
    plan.save(p)
    _show_plan(p)


def cmd_loudness(a):
    from . import loudness
    cfg, lib = _lib(a)
    p = loudness.build_plan(lib, a.cible or cfg.get("cible_lufs", "auto"), cfg.get("plafond_dbtp", -1.0),
                            a.limite, progress=lambda i, t: print("  %d %s" % (i, t["title"]), file=sys.stderr))
    plan.save(p)
    _show_plan(p)


def cmd_genres(a):
    from . import genres
    cfg, lib = _lib(a)
    net = a.reseau and compat.network_ok()
    if a.reseau and not net:
        print("réseau indisponible : signaux locaux seulement", file=sys.stderr)
    p = genres.build_plan(lib, net, cfg.get("jetons"), only_missing=not a.tous)
    plan.save(p)
    _show_plan(p)


def cmd_grille(a):
    from . import gridcheck
    if a.action == "photo":
        s = gridcheck.save_snapshot(a.fichiers[0], a.sortie or "grille.json")
        print("%d temps photographiés -> %s" % (len(s["grille"]), a.sortie or "grille.json"))
    elif a.action == "comparer":
        r = gridcheck.compare(fsutil.read_json(a.fichiers[0]), fsutil.read_json(a.fichiers[1]))
        print(json.dumps(r, ensure_ascii=False, indent=2))
    elif a.action == "decalage":
        from . import audioproc
        for mode in ("ffmpeg", "brut"):
            ms = audioproc.measure_offset_ms(a.fichiers[0], a.fichiers[1], gapless_ref=mode)
            print("décodage %-6s de la source : décalage du second fichier %+.2f ms" % (mode, ms))


def cmd_plan(a):
    if a.action == "liste":
        for p in plan.list_plans():
            print("%-40s %-15s %4d/%-4d %s %s" % (p["id"], p["type"], p["choisis"], p["n"],
                                                 "VALIDÉ" if p["valide"] else "à valider", p["machine"]))
        return
    p = plan.load(a.id)
    if a.action == "voir":
        _show_plan(p)
        for e in p["elements"][:a.limite]:
            print(" [%s] %s %s — %s" % ("x" if e.get("choix") else " ", e.get("confiance", ""), e.get("action"),
                                         e.get("titre") or e.get("cle")))
    elif a.action == "valider":
        plan.validate(p)
        plan.save(p)
        print("Plan validé (%d éléments cochés). Exécution : python3 rbt.py executer %s"
              % (sum(1 for e in p["elements"] if e.get("choix")), p["id"]))
    elif a.action in ("cocher", "decocher"):
        plan.set_choice(p, a.cles.split(","), a.action == "cocher")
        plan.save(p)
        print("Modifié ; le plan doit être revalidé.")


def cmd_executer(a):
    from . import execute
    p = plan.load(a.id)
    r = execute.Runner(p, appliquer=a.appliquer, log=print).run()
    ok = sum(1 for e in r["elements"] if e.get("ok"))
    print("%s : %d réussis, %d erreurs" % (r["mode"], ok, len(r["erreurs"])))
    for e in r["erreurs"]:
        print("  ERREUR", e)
    if r["mode"] == "repetition":
        print("Rien n'a été modifié. Copie de base modifiée : %s" % (r.get("base") or {}).get("copy"))
        print("Pour appliquer : python3 rbt.py executer %s --appliquer" % p["id"])
    print("Rapport : %s" % r["rapport"])


def cmd_journal(a):
    from . import journal
    for e in journal.entries()[-a.limite:]:
        print("%s  %s  %-12s %s%s" % (e.get("id"), e.get("le"), e.get("action"), e.get("description"),
                                      "   [annulé]" if e.get("annule_par") else ""))


def cmd_annuler(a):
    from . import execute
    r = execute.undo(a.id, appliquer=a.appliquer)
    for s in r["etapes"]:
        print(" -", s)
    if r["mode"] == "repetition":
        print("Rien n'a été fait. Pour annuler réellement : python3 rbt.py annuler %s --appliquer" % a.id)


def cmd_serveur(a):
    from . import server
    server.serve(a.port, open_browser=not a.sans_navigateur)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="rbt", description="RB Toolkit — maintenance de bibliothèque Rekordbox")
    ap.add_argument("--db", help="chemin de master.db (sinon config ou détection)")
    ap.add_argument("--xml", help="export XML de Rekordbox (repli sans sqlcipher3)")
    ap.add_argument("--source", choices=["db", "xml"], help="forcer la source")
    sub = ap.add_subparsers(dest="cmd")

    s = sub.add_parser("doctor", help="diagnostic d'environnement")
    s.add_argument("--volume", action="append")
    s.add_argument("--hors-ligne", action="store_true")
    s.set_defaults(f=cmd_doctor)

    s = sub.add_parser("config", help="voir/modifier data/config.json (cle=valeur)")
    s.add_argument("reglage", nargs="*")
    s.set_defaults(f=cmd_config)

    s = sub.add_parser("lire", help="lire la collection et enregistrer l'instantané")
    s.set_defaults(f=cmd_lire)

    s = sub.add_parser("recon", help="audit de la collection")
    s.add_argument("--sans-fichiers", action="store_true")
    s.add_argument("--limite", type=int)
    s.set_defaults(f=cmd_recon)

    s = sub.add_parser("chercher", help="recherche instantanée (manquant, genre:, bpm:120-125, ext:, hors:rb)")
    s.add_argument("requete", nargs="*")
    s.add_argument("--racine", action="append")
    s.add_argument("--limite", type=int, default=50)
    s.add_argument("--json", action="store_true")
    s.set_defaults(f=cmd_chercher)

    s = sub.add_parser("fiches", help="mettre à jour les fiches de morceau")
    s.add_argument("--a-cote", action="store_true", help="écrire aussi <audio>.rbt.json")
    s.add_argument("--vers-xml", help="reconstruire un rekordbox.xml depuis les fiches")
    s.set_defaults(f=cmd_fiches)

    s = sub.add_parser("relocaliser", help="plan de relocalisation des manquants")
    s.add_argument("--racine", action="append")
    s.add_argument("--reindexer", action="store_true")
    s.set_defaults(f=cmd_relocaliser)

    s = sub.add_parser("doublons", help="plan de doublons")
    s.add_argument("--acoustique", action="store_true", help="niveau 3 (fpcalc)")
    s.add_argument("--score-min", type=int, default=50)
    s.set_defaults(f=cmd_doublons)

    s = sub.add_parser("convertir", help="plan de conversion CDJ")
    s.add_argument("--profil", choices=["universel", "legacy", "aiff", "archive"])
    s.add_argument("--forcer", help="extensions à convertir même si lisibles, ex. mp3,flac")
    s.add_argument("--seulement", help="ContentID séparés par des virgules")
    s.add_argument("--etalonnage", action="store_true", help="test : autoriser MP3/AAC non étalonnés (10 max)")
    s.set_defaults(f=cmd_convertir)

    s = sub.add_parser("loudness", help="plan de normalisation")
    s.add_argument("--cible", help="LUFS, ou auto (médiane)")
    s.add_argument("--limite", type=int, help="nombre max de nouvelles mesures")
    s.set_defaults(f=cmd_loudness)

    s = sub.add_parser("genres", help="plan d'enrichissement des genres")
    s.add_argument("--reseau", action="store_true")
    s.add_argument("--tous", action="store_true", help="aussi les morceaux qui ont déjà un genre")
    s.set_defaults(f=cmd_genres)

    s = sub.add_parser("grille", help="photo/comparer/decalage")
    s.add_argument("action", choices=["photo", "comparer", "decalage"])
    s.add_argument("fichiers", nargs="+")
    s.add_argument("-o", "--sortie")
    s.set_defaults(f=cmd_grille)

    s = sub.add_parser("plan", help="liste/voir/valider/cocher/decocher")
    s.add_argument("action", choices=["liste", "voir", "valider", "cocher", "decocher"])
    s.add_argument("id", nargs="?")
    s.add_argument("cles", nargs="?")
    s.add_argument("--limite", type=int, default=40)
    s.set_defaults(f=cmd_plan)

    s = sub.add_parser("executer", help="exécuter un plan validé (répétition par défaut)")
    s.add_argument("id")
    s.add_argument("--appliquer", action="store_true")
    s.set_defaults(f=cmd_executer)

    s = sub.add_parser("journal", help="historique")
    s.add_argument("--limite", type=int, default=30)
    s.set_defaults(f=cmd_journal)

    s = sub.add_parser("annuler", help="annuler une action du journal")
    s.add_argument("id")
    s.add_argument("--appliquer", action="store_true")
    s.set_defaults(f=cmd_annuler)

    s = sub.add_parser("serveur", help="interface web locale")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--sans-navigateur", action="store_true")
    s.set_defaults(f=cmd_serveur)

    a = ap.parse_args(argv)
    if not getattr(a, "f", None):
        ap.print_help()
        return 1
    if not compat.python_ok():
        sys.exit("Python 3.9 minimum")
    a.f(a)
    return 0
