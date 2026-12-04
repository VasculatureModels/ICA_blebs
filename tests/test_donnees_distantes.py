"""Tests du chargement des données d'entrée depuis UNCloud (Nextcloud, WebDAV) : donnees_distantes.py et application.

Auteurs : Fakhrielddine Bader, Florent Autrusseau (04/12/2026).

Un faux serveur Nextcloud tourne en local (http.server) : lien de partage (/public.php/webdav, identifiant = jeton du
lien) et compte (/remote.php/dav/files/<compte>), avec mot de passe, GET et PROPFIND. Aucune connexion extérieure.
Vérifie : fichier local lu en local sans requête ; fichier absent téléchargé une fois puis lu dans le cache ; refus et
pannes sans fuite du mot de passe ; jamais de requête pour un fichier hors du dossier de l'application ;
téléchargement incomplet rejeté ; liste d'un dossier (noms accentués) ; application complète (passation, formation,
FULL) avec les images seulement sur le serveur ; serveur injoignable.

Lancement (dossier du dépôt) : python tests/test_donnees_distantes.py
"""
import base64
import csv
import http.server
import os
import shutil
import sys
import tempfile
import threading
import traceback
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_app_mpr as T                                         # noqa: E402
from donnees_distantes import DonneesDistantes, DonneesIntrouvables   # noqa: E402

TOKEN, SHARE_PW, USER, USER_PW = "AbCdEf123", "mdp-du-lien", "compte.ica", "mdp-application"


class FakeNextcloud:
    """Serveur WebDAV minimal façon Nextcloud, servant le dossier `root`."""

    def __init__(self, root: Path):
        self.root = Path(root)
        self.requests = []
        self.truncate = False
        srv = self

        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _target(self):
                path = unquote(urlparse(self.path).path)
                for prefix, cred in (("/public.php/webdav", (TOKEN, SHARE_PW)),
                                     (f"/remote.php/dav/files/{USER}", (USER, USER_PW))):
                    if path.startswith(prefix):
                        auth = self.headers.get("Authorization", "")
                        ok = auth == "Basic " + base64.b64encode(f"{cred[0]}:{cred[1]}".encode()).decode()
                        return (srv.root / path[len(prefix):].lstrip("/")) if ok else "401"
                return None

            def do_GET(self):
                srv.requests.append(("GET", self.path))
                t = self._target()
                if t == "401":
                    return self._send(401)
                if t is None or not t.is_file():
                    return self._send(404)
                data = t.read_bytes()
                self.send_response(200)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data[: len(data) // 2] if srv.truncate else data)

            def do_PROPFIND(self):
                srv.requests.append(("PROPFIND", self.path))
                t = self._target()
                if t == "401":
                    return self._send(401)
                if t is None or not t.is_dir():
                    return self._send(404)
                own = urlparse(self.path).path.rstrip("/")
                items = [(own + "/", True)] + [(own + "/" + quote(p.name) + ("/" if p.is_dir() else ""), p.is_dir())
                                               for p in sorted(t.iterdir())]
                body = '<?xml version="1.0"?><d:multistatus xmlns:d="DAV:">' + "".join(
                    f"<d:response><d:href>{h}</d:href><d:propstat><d:prop><d:resourcetype>"
                    f"{'<d:collection/>' if d else ''}</d:resourcetype></d:prop></d:propstat></d:response>"
                    for h, d in items) + "</d:multistatus>"
                data = body.encode()
                self.send_response(207)
                self.send_header("Content-Type", "application/xml")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def _send(self, code):
                self.send_response(code)
                self.send_header("Content-Length", "0")
                self.end_headers()

        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def gets(self):
        return [p for m, p in self.requests if m == "GET"]


def share_cfg(srv, **kw):
    return {"url": srv.url, "share_token": TOKEN, "share_password": SHARE_PW, **kw}


# --------------------------------------------------------------------------- #
# Module
# --------------------------------------------------------------------------- #
def test_local_first_then_download_once_into_the_cache():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        local, server, cache = tmp / "app", tmp / "serveur", tmp / "cache"
        (local / "images").mkdir(parents=True)
        (server / "images").mkdir(parents=True)
        (local / "images" / "local.nii.gz").write_bytes(b"local")
        (server / "images" / "distant.nii.gz").write_bytes(b"\x00\x01distant" * 1000)
        srv = FakeNextcloud(server)
        try:
            d = DonneesDistantes(share_cfg(srv), local, cache)
            assert d.fetch(local / "images" / "local.nii.gz") == str(local / "images" / "local.nii.gz")
            assert srv.requests == []                                           # fichier local : aucune requête
            got = d.fetch(local / "images" / "distant.nii.gz")
            assert Path(got).read_bytes() == (server / "images" / "distant.nii.gz").read_bytes()
            assert cache in Path(got).parents and local not in Path(got).parents   # cache hors du dépôt
            assert d.fetch(local / "images" / "distant.nii.gz") == got and len(srv.gets()) == 1   # une seule fois
            assert not (local / "images" / "distant.nii.gz").exists()          # rien n'est écrit dans le dépôt
        finally:
            srv.close()


def test_refusals_and_failures_never_leak_the_password():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        local, server = tmp / "app", tmp / "serveur"
        (server / "images").mkdir(parents=True)
        local.mkdir()
        (server / "images" / "a.nii.gz").write_bytes(b"x" * 5000)
        srv = FakeNextcloud(server)
        try:
            bad = DonneesDistantes(share_cfg(srv, share_password="faux"), local, tmp / "c1")
            for call, arg in ((bad.fetch, local / "images" / "a.nii.gz"), (bad.listdir, local / "images")):
                try:
                    call(arg)
                    raise AssertionError("pas de refus")
                except DonneesIntrouvables as e:
                    assert "401" in str(e) and "faux" not in str(e) and SHARE_PW not in str(e) and TOKEN not in str(e), e
            ok = DonneesDistantes(share_cfg(srv), local, tmp / "c2")
            n = len(srv.requests)
            for outside in (tmp / "ailleurs.nii.gz", local / ".." / "autre" / "images" / "a.nii.gz"):
                try:
                    ok.fetch(outside)
                    raise AssertionError("pas de refus")
                except DonneesIntrouvables:
                    pass
            assert len(srv.requests) == n                                       # hors du dossier : jamais demandé
            try:
                ok.fetch(local / "images" / "absent.nii.gz")
                raise AssertionError("pas de refus")
            except DonneesIntrouvables as e:
                assert "404" in str(e) and "absent.nii.gz" in str(e)
            srv.truncate = True                                                 # téléchargement coupé
            try:
                ok.fetch(local / "images" / "a.nii.gz")
                raise AssertionError("pas de refus")
            except DonneesIntrouvables as e:
                assert "incomplet" in str(e)
            assert not list((tmp / "c2").rglob("a.nii.gz")) and not list((tmp / "c2").rglob(".part_*"))
        finally:
            srv.close()
        down = DonneesDistantes(share_cfg(srv), local, tmp / "c3")             # serveur arrêté
        try:
            down.fetch(local / "images" / "a.nii.gz")
            raise AssertionError("pas de refus")
        except DonneesIntrouvables as e:
            assert "injoignable" in str(e) and SHARE_PW not in str(e)


def test_listdir_and_account_mode_with_folder():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        local, server = tmp / "app", tmp / "serveur"
        local.mkdir()
        exp = server / "ICA données" / "formation" / "Expert é"
        exp.mkdir(parents=True)
        (exp / "cas 1_corrige.nii.gz").write_bytes(b"1")
        (server / "ICA données" / "formation" / "VL").mkdir()
        srv = FakeNextcloud(server)
        try:
            d = DonneesDistantes({"url": srv.url, "user": USER, "password": USER_PW, "folder": "ICA données"}, local, tmp / "c")
            assert d.listdir(local / "formation") == [("Expert é", True), ("VL", True)]
            assert d.listdir(local / "formation" / "Expert é") == [("cas 1_corrige.nii.gz", False)]
            assert Path(d.fetch(local / "formation" / "Expert é" / "cas 1_corrige.nii.gz")).read_bytes() == b"1"
            assert d.listdir(local / "rien") == []
            assert "compte" in d.describe() and USER_PW not in d.describe()
        finally:
            srv.close()


# --------------------------------------------------------------------------- #
# Application
# --------------------------------------------------------------------------- #
def remote_app(w, srv, observer="obs", start=True):
    """Application avec la section [donnees] des secrets ; les images ne sont que sur le serveur."""
    from streamlit.testing.v1 import AppTest
    os.environ["BLEB_DATA_CACHE"] = str(w.root.parent / (w.root.name + "_cache"))   # cache neuf, propre au test
    at = AppTest.from_file(T.APP, default_timeout=120)
    at.secrets["donnees"] = share_cfg(srv)
    at.run()
    assert not at.exception, at.exception
    if observer:
        at.sidebar.text_input[0].set_value(observer).run()
        if start:
            T.button(at, "Démarrer le test").click().run()
            assert not at.exception, at.exception
    return at


def test_app_session_with_images_only_on_uncloud():
    with T.Workdir(["A__ICA_1"], two_blebs=True) as w:
        os.environ["BLEB_PLAYLIST_DIR"] = str(w.root)
        server = w.root.parent / (w.root.name + "_serveur")
        server.mkdir()
        shutil.move(str(w.root / "images"), str(server / "images"))                # images seulement sur le serveur
        srv = FakeNextcloud(server)
        try:
            at = remote_app(w, srv)
            assert any("Images lues sur 127.0.0.1" in c.value for c in at.sidebar.caption), [c.value for c in at.sidebar.caption]
            assert "Phase 1/2" in T.phase(at) and not at.error, [e.value for e in at.error]
            T.answer(at, 2)
            assert "Phase 2/2" in T.phase(at)
            T.save(at, {"4": "supprime"})
            assert any("Merci" in t.value for t in at.title)
            rows = w.rows()
            assert all(r["segmentation"].startswith(str(w.root / "images")) for r in rows), rows   # chemin de la playlist, pas du cache
            seg = next(r for r in rows if r["phase"] == "segmentation")
            assert seg["export_nifti"] == "ok" and Path(seg["fichier_correction_nifti"]).is_file(), seg
            assert all(r["irm"].startswith(str(w.root / "images")) for r in rows), rows
            assert not (w.root / "images").exists()                                # rien n'est recopié dans le dépôt
            gets = srv.gets(); assert len(gets) == len(set(gets)), gets                 # chaque fichier téléchargé une seule fois
        finally:
            srv.close()
            shutil.rmtree(server, ignore_errors=True)
            shutil.rmtree(os.environ.pop("BLEB_DATA_CACHE", ""), ignore_errors=True)


def test_app_formation_and_full_from_uncloud_then_server_down():
    with T.StudyWorkdir({"JB": ["C1__ICA_1"], "GG": ["G1__ICA_1"], "VL": ["V1__ICA_1"]}) as w:
        server = w.root.parent / (w.root.name + "_serveur")
        server.mkdir()
        T.write_formation(w.root)                                                  # formation/ et images_full/ distants
        (w.root / "images_full").mkdir()
        lines = []
        for c in ("F1__ICA_1", "F2__ICA_1"):
            lines += [ln.replace("images/", "images_full/") for ln in T.write_case(w.root / "images_full", c)]
        (w.root / "playlist_FULL.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")   # la playlist reste locale
        for d in ("formation", "images_full"):
            shutil.move(str(w.root / d), str(server / d))
        old = os.environ.get("BLEB_FORMATION_DIR")
        os.environ.pop("BLEB_FORMATION_DIR", None)
        srv = FakeNextcloud(server)
        try:
            # formation : la liste des experts et des cas vient du serveur
            os.environ["BLEB_FORMATION_DIR"] = str(w.root / "formation")
            at = remote_app(w, srv, observer=None)
            T.button(at, "Formation").click().run()
            at.session_state["_test_viewer_value"] = None
            at.run()
            assert not at.exception and not at.error, [e.value for e in at.error]
            args = at.session_state["_test_viewer_args"]
            assert args["case_title"] == "Cas 1 / 3" and args["panes"][0]["subtitle"] == "0 bleb", args
            # FULL : volumes complets téléchargés au besoin
            at = remote_app(w, srv, observer="FULL")
            assert "Cas 1 / 2" in T.phase(at) and not at.error, [e.value for e in at.error]
            T.answer(at, 0)
            T.answer(at, 0)
            assert any("Merci" in t.value for t in at.title)
            assert not (w.root / "images_full").exists() and not (w.root / "formation").exists()
        finally:
            srv.close()
            if old is None:
                os.environ.pop("BLEB_FORMATION_DIR", None)
            else:
                os.environ["BLEB_FORMATION_DIR"] = old
        # serveur arrêté, cache vide : messages clairs, pas d'exception, pas de mot de passe affiché
        import streamlit as st
        from streamlit.testing.v1 import AppTest
        shutil.rmtree(os.environ["BLEB_DATA_CACHE"], ignore_errors=True)
        st.cache_resource.clear()   # les volumes déjà préparés restent en mémoire du processus (voulu en production) :
        st.cache_data.clear()       # sans ce nettoyage, le cas tiré peut sortir du cache et le test devient aléatoire
        os.environ["BLEB_FORMATION_DIR"] = str(w.root / "formation")
        try:
            at = AppTest.from_file(T.APP, default_timeout=120)
            at.secrets["donnees"] = share_cfg(srv)
            at.run()
            T.button(at, "Formation").click().run()
            assert not at.exception, at.exception
            msgs = [e.value for e in at.error]
            assert any("inaccessibles" in m and "injoignable" in m for m in msgs) and not any(SHARE_PW in m for m in msgs), msgs
            at = AppTest.from_file(T.APP, default_timeout=120)
            at.secrets["donnees"] = share_cfg(srv)
            at.run()
            at.sidebar.text_input[0].set_value("FULL").run()
            T.button(at, "Démarrer le test").click().run()
            assert not at.exception, at.exception
            msgs = [e.value for e in at.error]
            assert any("Impossible de charger" in m and "injoignable" in m for m in msgs), msgs
        finally:
            os.environ.pop("BLEB_FORMATION_DIR", None)
            shutil.rmtree(os.environ.pop("BLEB_DATA_CACHE"), ignore_errors=True)
            shutil.rmtree(server, ignore_errors=True)


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    ok = fail = 0
    for t in tests:
        try:
            t()
            ok += 1
            print(f"OK    {t.__name__}")
        except Exception:
            fail += 1
            print(f"FAIL  {t.__name__}")
            traceback.print_exc()
    print(f"RESUME : {ok} OK, {fail} FAIL")
    return 1 if fail else 0


if __name__ == "__main__":
    sys.exit(main())
