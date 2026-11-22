"""Serveur local (bibliothèque standard) pour l'interface web.

- n'écoute que sur 127.0.0.1 ;
- refuse un en-tête Host étranger (protection contre le DNS rebinding) ;
- toute requête POST exige le jeton de session injecté dans la page ;
- les traitements longs tournent en tâche de fond avec journal en continu.
"""

import json
import os
import secrets
import threading
import time
import traceback
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from urllib.parse import parse_qs, urlparse

from . import __version__, compat, config, journal, library, plan, quarantine

TOKEN = secrets.token_hex(16)
WEB = os.path.join(config.app_root(), "web")
STATE = {"lib": None, "searcher": None, "index": None, "tasks": {}, "lock": threading.Lock()}


class Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True


# --------------------------------------------------------------- tâches de fond

def start_task(name, fn):
    tid = "%s-%d" % (name, int(time.time() * 1000))
    task = {"id": tid, "nom": name, "etat": "en_cours", "log": [], "resultat": None, "debut": time.time()}
    STATE["tasks"][tid] = task

    def log(*a):
        task["log"].append(" ".join(str(x) for x in a))
        del task["log"][:-300]

    def run():
        try:
            task["resultat"] = fn(log)
            task["etat"] = "termine"
        except Exception as e:
            task["etat"] = "erreur"
            task["erreur"] = str(e)
            log("ERREUR :", e)
            log(traceback.format_exc()[-1500:])
        task["fin"] = time.time()
    threading.Thread(target=run, daemon=True).start()
    return task


def _lib():
    if STATE["lib"] is None:
        STATE["lib"], _ = library.load(config.load())
        library.mark_existence(STATE["lib"])
    return STATE["lib"]


def _searcher():
    from . import search
    from .index import FileIndex
    if STATE["searcher"] is None:
        cfg = config.load()
        root = cfg.get("dossier_musique") or cfg.get("volume")
        idx = FileIndex.cached([root]) if root else None
        STATE["searcher"] = search.Searcher(_lib(), idx)
    return STATE["searcher"]


def _reset():
    STATE["lib"] = STATE["searcher"] = None


# ------------------------------------------------------------------- actions

def act_etat(q):
    cfg = config.load()
    caps = compat.capability_level()
    db = config.master_db_path(cfg)
    lib_info = None
    try:
        lib = _lib()
        lib_info = {"source": lib["source"], "lu_le": lib.get("lu_le"), "machine": lib.get("machine"),
                    "morceaux": len(lib["tracks"]),
                    "manquants": sum(1 for t in lib["tracks"] if t.get("exists") is False)}
    except Exception as e:
        lib_info = {"erreur": str(e)}
    return {"version": __version__, "machine": config.machine_id(), "capacites": caps, "config": cfg,
            "master_db": db, "rekordbox_ouvert": compat.rekordbox_running(), "bibliotheque": lib_info,
            "data": config.data_dir()}


def act_chercher(q):
    res, n = _searcher().search(q.get("q", [""])[0], limit=int(q.get("limite", ["150"])[0]))
    return {"resultats": res, "total": n}


def act_plans(q):
    return plan.list_plans()


def act_plan(q):
    return plan.load(q["id"][0])


def act_journal(q):
    return list(reversed(journal.entries()))[:300]


def act_quarantaine(q):
    cfg = config.load()
    return quarantine.listing(cfg.get("volume") or "/") if cfg.get("volume") else []


def act_taches(q):
    return sorted(STATE["tasks"].values(), key=lambda t: -t["debut"])[:20]


def post_lire(body):
    def fn(log):
        from .index import FileIndex
        _reset()
        cfg = config.load()
        lib, notes = library.load(cfg)
        for n in notes:
            log(n)
        library.mark_existence(lib)
        STATE["lib"] = lib
        root = cfg.get("dossier_musique") or cfg.get("volume")
        if root and os.path.isdir(root):
            log("indexation de", root)
            FileIndex.scan([root], progress=lambda i: log("  %d fichiers" % i))
        log("%d morceaux, source %s" % (len(lib["tracks"]), lib["source"]))
        return {"morceaux": len(lib["tracks"])}
    return start_task("lecture", fn)


def post_preparer(body):
    kind = body["type"]
    opts = body.get("options") or {}

    def fn(log):
        cfg = config.load()
        lib = _lib()
        if kind == "relocalisation":
            from . import relocate
            root = opts.get("racine") or cfg.get("dossier_musique") or cfg.get("volume")
            p = relocate.build_plan(lib, [root], refresh_index=bool(opts.get("reindexer")))
        elif kind == "conversion":
            from . import convert
            p = convert.build_plan(lib, opts.get("profil") or cfg.get("profil_conversion", "universel"),
                                   [x.strip() for x in (opts.get("forcer") or "").split(",") if x.strip()], cfg)
        elif kind == "doublons":
            from . import duplicates
            p = duplicates.build_plan(lib, acoustic=bool(opts.get("acoustique")),
                                      min_score=int(opts.get("score_min") or 50))
        elif kind == "genres":
            from . import genres
            net = bool(opts.get("reseau")) and compat.network_ok()
            p = genres.build_plan(lib, net, cfg.get("jetons"), only_missing=not opts.get("tous"),
                                  progress=lambda i, n: (i % 50 == 0) and log("  %d/%d" % (i, n)))
        elif kind == "loudness":
            from . import loudness
            lim = opts.get("limite")
            p = loudness.build_plan(lib, opts.get("cible") or cfg.get("cible_lufs", "auto"),
                                    cfg.get("plafond_dbtp", -1.0), int(lim) if lim else None,
                                    progress=lambda i, t: log("  mesuré %d : %s" % (i, t["title"])))
        elif kind == "fiches":
            from . import fiches
            n = fiches.refresh_all(lib, cfg, beside=cfg.get("fiches_a_cote"),
                                   progress=lambda i, n: log("  %d/%d" % (i, n)))
            return {"fiches": n}
        else:
            raise ValueError("type inconnu")
        plan.save(p)
        log("plan %s : %s" % (p["id"], p["resume"]))
        return {"plan": p["id"]}
    return start_task("plan-" + kind, fn)


def post_choix(body):
    p = plan.load(body["id"])
    plan.set_choice(p, body["cles"], body["choix"])
    plan.save(p)
    return {"ok": True}


def post_valider(body):
    p = plan.load(body["id"])
    plan.validate(p)
    plan.save(p)
    return {"ok": True, "validation": p["validation"]}


def post_executer(body):
    def fn(log):
        from . import execute
        p = plan.load(body["id"])
        r = execute.Runner(p, appliquer=bool(body.get("appliquer")), log=log).run()
        for e in r["erreurs"]:
            log("erreur :", e)
        if r["mode"] == "appliquer":
            _reset()
        return r
    return start_task("execution", fn)


def post_annuler(body):
    from . import execute
    r = execute.undo(body["id"], appliquer=bool(body.get("appliquer")))
    if body.get("appliquer"):
        _reset()
    return r


def post_config(body):
    cfg = config.load()
    for k, v in body.items():
        if k in config.DEFAULTS:
            cfg[k] = v
    config.save(cfg)
    _reset()
    return cfg


def post_quarantaine(body):
    if body.get("action") == "restaurer":
        quarantine.restore(body["quarantaine"], body["origine"])
        return {"ok": True}
    if body.get("action") == "supprimer":
        quarantine.purge(body["quarantaine"], body.get("confirmation", ""))
        return {"ok": True}
    raise ValueError("action inconnue")


GETS = {"/api/etat": act_etat, "/api/chercher": act_chercher, "/api/plans": act_plans, "/api/plan": act_plan,
        "/api/journal": act_journal, "/api/quarantaine": act_quarantaine, "/api/taches": act_taches}
POSTS = {"/api/lire": post_lire, "/api/preparer": post_preparer, "/api/choix": post_choix,
         "/api/valider": post_valider, "/api/executer": post_executer, "/api/annuler": post_annuler,
         "/api/config": post_config, "/api/quarantaine": post_quarantaine}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _host_ok(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("127.0.0.1", "localhost")

    def _send(self, code, obj=None, raw=None, ctype="application/json; charset=utf-8"):
        data = raw if raw is not None else json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"erreur": "hôte refusé"})
        u = urlparse(self.path)
        if u.path in ("/", "/index.html"):
            with open(os.path.join(WEB, "index.html"), "rb") as f:
                html = f.read().replace(b"__RBT_TOKEN__", TOKEN.encode())
            return self._send(200, raw=html, ctype="text/html; charset=utf-8")
        fn = GETS.get(u.path)
        if not fn:
            return self._send(404, {"erreur": "introuvable"})
        try:
            self._send(200, fn(parse_qs(u.query)))
        except Exception as e:
            self._send(500, {"erreur": str(e)})

    def do_POST(self):
        if not self._host_ok() or self.headers.get("X-RBT-Token") != TOKEN:
            return self._send(403, {"erreur": "jeton ou hôte refusé"})
        fn = POSTS.get(urlparse(self.path).path)
        if not fn:
            return self._send(404, {"erreur": "introuvable"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(n) or b"{}")
            self._send(200, fn(body))
        except Exception as e:
            self._send(500, {"erreur": str(e)})


def serve(port=8765, open_browser=True):
    httpd = Server(("127.0.0.1", port), Handler)
    url = "http://127.0.0.1:%d/" % port
    print("RB Toolkit sur %s  (Ctrl+C pour arrêter)" % url)
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
