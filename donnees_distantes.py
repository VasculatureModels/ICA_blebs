"""
Données d'entrée lues dans un dossier Nextcloud (UNCloud de Nantes Université) au lieu du dépôt GitHub.

Auteurs : Fakhrielddine Bader, Florent Autrusseau (04/12/2026, demande de Romain : les images ne doivent pas être
téléchargeables depuis GitHub).

Principe
  - Les playlists (listes de noms) restent dans le dépôt ; les fichiers qu'elles citent (images, segmentations,
    volumes complets de FULL, annotations de la formation) sont rangés sur UNCloud, sous le MÊME chemin relatif que
    dans le dépôt : images/…, images_full/…, formation/JB/…
  - Un fichier présent en local est lu en local (PC de calcul, comme avant). Sinon, s'il est sous le dossier de
    l'application, il est téléchargé une fois depuis UNCloud dans un cache du serveur (hors du dépôt), puis lu.
  - Ce module ne fait que lire : il n'écrit jamais sur UNCloud.

Configuration : secrets Streamlit (« Settings » > « Secrets » sur Streamlit Cloud, .streamlit/secrets.toml en local,
jamais dans le dépôt) :

    [donnees]
    url = "https://uncloud.univ-nantes.fr"
    share_token = "jeton-du-lien"            # lien de partage du dossier, en LECTURE SEULE : .../s/<jeton>
    share_password = "mot-de-passe-du-lien"  # conseillé
    folder = ""                              # sous-dossier dans le partage (vide : la racine du partage)

    # variante : compte dédié
    # [donnees]
    # url = "https://uncloud.univ-nantes.fr"
    # user = "compte.dedie"
    # password = "mot-de-passe-d-application"
    # folder = "ICA_blebs_donnees"

Sans section [donnees], l'application lit tout en local, comme avant.
Cache : BLEB_DATA_CACHE (dossier), sinon <dossier temporaire du système>/ica_blebs_donnees. Il n'est jamais dans le dépôt.
"""

from __future__ import annotations

import hashlib
import os
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from results_tools import _nc_endpoint, _nc_error, _section

TIMEOUT = (15, 300)            # (connexion, lecture) en secondes : un volume complet peut faire plusieurs dizaines de Mo
CHUNK = 1 << 20


class DonneesIntrouvables(FileNotFoundError):
    """Fichier absent en local et sur UNCloud (ou UNCloud injoignable)."""


class DonneesDistantes:
    def __init__(self, cfg: dict, local_root, cache_dir=None, session=None):
        self.cfg = cfg
        self.local_root = Path(local_root).resolve()
        self.folder = str(cfg.get("folder", "")).strip("/")
        self.base, self.auth = _nc_endpoint(cfg)
        key = hashlib.sha256(f"{self.base}|{self.folder}|{self.auth[0]}".encode()).hexdigest()[:12]
        self.cache = Path(cache_dir or Path(tempfile.gettempdir()) / "ica_blebs_donnees") / key
        self._session = session

    # -- configuration -----------------------------------------------------------------------------------------
    @classmethod
    def from_secrets(cls, st, local_root, cache_dir=None) -> "DonneesDistantes | None":
        cfg = _section(st, "donnees")
        if cfg and cfg.get("url") and (cfg.get("share_token") or (cfg.get("user") and cfg.get("password"))):
            return cls(cfg, local_root, cache_dir or os.environ.get("BLEB_DATA_CACHE") or None)
        return None

    @property
    def session(self):
        if self._session is None:
            import requests

            self._session = requests.Session()
        return self._session

    def describe(self) -> str:
        """Description sans secret, pour les messages."""
        host = urlparse(str(self.cfg["url"])).netloc
        mode = "lien de partage" if self.cfg.get("share_token") else "compte"
        return f"{host} ({mode}{', dossier ' + self.folder if self.folder else ''})"

    # -- chemins ------------------------------------------------------------------------------------------------
    def relative(self, path) -> str | None:
        """Chemin relatif au dossier de l'application (None si le fichier est ailleurs : jamais demandé à UNCloud)."""
        try:
            rel = Path(os.path.abspath(path)).relative_to(self.local_root)
        except ValueError:
            return None
        parts = rel.parts
        if not parts or any(p in ("..", "") for p in parts):
            return None
        return rel.as_posix()

    def _url(self, rel: str) -> str:
        parts = [p for p in f"{self.folder}/{rel}".split("/") if p]
        return self.base + "/" + "/".join(quote(p, safe="") for p in parts)

    # -- lecture ------------------------------------------------------------------------------------------------
    def fetch(self, path) -> str:
        """Chemin local lisible du fichier : le fichier lui-même s'il existe, sinon sa copie téléchargée."""
        if Path(path).is_file():
            return str(path)
        rel = self.relative(path)
        if rel is None:
            raise DonneesIntrouvables(f"fichier introuvable (hors du dossier de l'application) : {Path(path).name}")
        target = self.cache / rel
        if target.is_file():
            return str(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            r = self.session.get(self._url(rel), auth=self.auth, stream=True, timeout=TIMEOUT)
        except Exception as e:                      # réseau : message sans adresse ni identifiant
            raise DonneesIntrouvables(f"UNCloud injoignable pour {rel} ({type(e).__name__})") from None
        if r.status_code != 200:
            raise DonneesIntrouvables(f"{rel} : {_nc_error(r.status_code)} sur {self.describe()}")
        expected = r.headers.get("Content-Length")
        fd, tmp = tempfile.mkstemp(dir=target.parent, prefix=".part_")
        n = 0
        try:
            with os.fdopen(fd, "wb") as f:
                try:
                    for chunk in r.iter_content(CHUNK):
                        f.write(chunk)
                        n += len(chunk)
                except Exception as e:              # connexion coupée pendant le téléchargement
                    raise DonneesIntrouvables(f"{rel} : téléchargement incomplet ({type(e).__name__})") from None
            if expected is not None and int(expected) != n:
                raise DonneesIntrouvables(f"{rel} : téléchargement incomplet ({n} octets sur {expected})")
            os.replace(tmp, target)                 # atomique : jamais de fichier à moitié écrit dans le cache
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return str(target)

    def listdir(self, path) -> list[tuple[str, bool]]:
        """Contenu d'un dossier : [(nom, est_un_dossier)], en local s'il existe, sinon sur UNCloud (PROPFIND)."""
        if Path(path).is_dir():
            return sorted((p.name, p.is_dir()) for p in Path(path).iterdir())
        rel = self.relative(path)
        if rel is None:
            return []
        url = self._url(rel).rstrip("/") + "/"
        try:
            r = self.session.request("PROPFIND", url, auth=self.auth, headers={"Depth": "1"}, timeout=TIMEOUT)
        except Exception as e:
            raise DonneesIntrouvables(f"UNCloud injoignable pour {rel}/ ({type(e).__name__})") from None
        if r.status_code == 404:
            return []
        if r.status_code != 207:
            raise DonneesIntrouvables(f"{rel}/ : {_nc_error(r.status_code)} sur {self.describe()}")
        own = urlparse(url).path.rstrip("/")
        out = []
        for resp in ET.fromstring(r.content).findall("{DAV:}response"):
            href = urlparse(resp.findtext("{DAV:}href", "")).path.rstrip("/")
            if href == own or not href:
                continue
            is_dir = resp.find(".//{DAV:}resourcetype/{DAV:}collection") is not None
            out.append((unquote(href.rsplit("/", 1)[-1]), is_dir))
        return sorted(out)
