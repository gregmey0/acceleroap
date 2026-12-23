"""Récupération directe des archives déposées sur Nextcloud (WebDAV).

L'outil se connecte avec votre compte (identifiant + « mot de passe
d'application » Nextcloud), liste le dossier de dépôt, télécharge les archives
nouvelles ou modifiées dans une copie locale, puis la base est mise à jour à
partir de cette copie. Les archives restent aussi sur Nextcloud (double copie).

Adresse WebDAV du dossier : dans Nextcloud, Fichiers > Paramètres des fichiers
(en bas à gauche) > WebDAV, puis ajoutez le nom du dossier, par exemple
https://cloud.univ-avignon.fr/remote.php/dav/files/<identifiant>/AcceleroAP_depot

Plusieurs investigateurs : partagez le dossier de dépôt (partage interne, lecture
seule suffit) ; chacun utilise SA propre adresse WebDAV (elle contient son
identifiant), le chemin du dossier tel qu'il apparaît dans SES fichiers, et son
propre mot de passe d'application. L'outil ne fait que lire le dépôt.
"""
from __future__ import annotations

import base64
import getpass
import json
import os
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

PROPFIND_BODY = (
    '<?xml version="1.0" encoding="utf-8"?>'
    '<d:propfind xmlns:d="DAV:"><d:prop>'
    "<d:getetag/><d:getcontentlength/><d:getlastmodified/><d:resourcetype/>"
    "</d:prop></d:propfind>"
)
NS = {"d": "DAV:"}
STATE = ".acceleroap_etags.json"


class NextcloudError(RuntimeError):
    code = 0                 # code HTTP, 0 si le serveur n'a pas répondu


def get_password(user: str) -> str:
    pw = os.environ.get("ACCELEROAP_MDP")
    if pw:
        return pw
    return getpass.getpass(f"Mot de passe d'application Nextcloud pour {user} : ")


def normalize_url(url: str) -> str:
    """Adresse WebDAV utilisable telle quelle, même si le chemin contient des espaces ou des
    accents (« Partagés avec moi/… ») ; une adresse déjà encodée (%20) reste identique."""
    p = urllib.parse.urlsplit(url.strip())
    path = urllib.parse.quote(urllib.parse.unquote(p.path), safe="/")
    return urllib.parse.urlunsplit((p.scheme, p.netloc, path, p.query, ""))


def _request(url: str, user: str, password: str, method: str = "GET", data: bytes | None = None,
             headers: dict | None = None, timeout: int = 60):
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    h = {"Authorization": f"Basic {token}"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except urllib.error.HTTPError as e:
        if method not in ("GET", "PROPFIND") or e.code not in (401, 403, 404):
            err = NextcloudError("identifiant ou mot de passe d'application refusé par Nextcloud" if e.code == 401
                                 else f"erreur {e.code} du serveur Nextcloud")
            err.code = e.code
            raise err from e
        try:
            _explain(e, url)
        except NextcloudError as err:
            err.code = e.code
            raise
    except urllib.error.URLError as e:
        raise NextcloudError(f"serveur injoignable ({e.reason})") from e


def _explain(e: urllib.error.HTTPError, url: str) -> None:
    """Refus de lecture : dire quoi vérifier."""
    if e.code == 403:
        raise NextcloudError("accès refusé à ce dossier : le dossier de dépôt a-t-il été partagé avec ce compte ?") from e
    if e.code == 401:
        raise NextcloudError("identifiant ou mot de passe d'application refusé par Nextcloud") from e
    if e.code == 404:
        raise NextcloudError(
            f"dossier introuvable : {urllib.parse.unquote(url)} — utilisez l'adresse WebDAV affichée "
            "dans VOS paramètres de fichiers Nextcloud (elle contient votre identifiant), suivie du "
            "chemin du dossier tel qu'il apparaît dans vos fichiers") from e
    raise NextcloudError(f"erreur {e.code} du serveur Nextcloud") from e


def list_zips(webdav_url: str, user: str, password: str) -> list[dict]:
    """Liste les archives .zip des téléphones (premier niveau). Les fichiers des capteurs, lourds,
    ne sont pas téléchargés : ils s'ajoutent par participant dans la page « Analyse comparative »."""
    url = normalize_url(webdav_url).rstrip("/") + "/"
    with _request(url, user, password, "PROPFIND", PROPFIND_BODY.encode(),
                  {"Depth": "1", "Content-Type": "application/xml; charset=utf-8"}) as r:
        root = ET.fromstring(r.read())
    out = []
    for resp in root.findall("d:response", NS):
        href = resp.findtext("d:href", default="", namespaces=NS)
        name = urllib.parse.unquote(href.rstrip("/").split("/")[-1])
        if not name.lower().endswith(".zip"):
            continue
        prop = resp.find("d:propstat/d:prop", NS)
        if prop is None or prop.find("d:resourcetype/d:collection", NS) is not None:
            continue
        out.append({
            "nom": name,
            "etag": (prop.findtext("d:getetag", default="", namespaces=NS) or "").strip('"'),
            "taille": int(prop.findtext("d:getcontentlength", default="0", namespaces=NS) or 0),
        })
    return out


def sync_folder(webdav_url: str, user: str, password: str, local_dir: str | Path,
                log=print, progress=None, cancelled=None, keep=lambda name: True) -> int:
    """Télécharge dans `local_dir` les archives nouvelles ou modifiées. Renvoie leur nombre.
    `keep(nom)` faux : archive hors de l'étude, laissée sur Nextcloud."""
    step, stop = progress or (lambda *a: None), cancelled or (lambda: False)
    local = Path(local_dir)
    local.mkdir(parents=True, exist_ok=True)
    state_path = local / STATE
    state = json.loads(state_path.read_text()) if state_path.exists() else {}
    every = list_zips(webdav_url, user, password)
    files = [f for f in every if keep(f["nom"])]
    n_new = 0
    base = normalize_url(webdav_url).rstrip("/") + "/"
    for i, f in enumerate(files):
        if stop():
            break
        step(i, len(files), f"Archives Nextcloud : {i + 1} sur {len(files)}")
        if Path(f["nom"]).name != f["nom"] or f["nom"] in (".", ".."):
            continue                                   # nom inattendu : jamais hors du dossier local
        dest = local / f["nom"]
        if dest.exists() and state.get(f["nom"]) == f["etag"] and dest.stat().st_size == f["taille"]:
            continue
        tmp = dest.with_suffix(dest.suffix + ".part")
        with _request(base + urllib.parse.quote(f["nom"]), user, password, timeout=300) as r, \
                open(tmp, "wb") as fh:
            while True:
                block = r.read(1 << 20)
                if not block:
                    break
                fh.write(block)
        tmp.replace(dest)
        state[f["nom"]] = f["etag"]
        n_new += 1
        state_path.write_text(json.dumps(state, indent=1))   # reprise possible après une coupure
    log(f"Nextcloud : {len(every)} archive(s) dans le dépôt, {n_new} téléchargée(s)"
        + (f", {len(every) - len(files)} hors de l'étude" if len(files) < len(every) else ""))
    return n_new
