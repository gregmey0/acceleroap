"""Travail à plusieurs sur une étude, chacun sur son ordinateur.

Ce qui est partagé est ce que les investigateurs décident : réglages, règles d'analyse, fiche des
participants, journées exclues, plages retirées. Il tient dans un petit fichier,
`acceleroap_equipe.json`, placé dans un dossier commun : un dossier Nextcloud partagé en écriture
entre les investigateurs, ou un dossier du réseau. La base, elle, n'est pas partagée : chacun la
calcule à partir des mêmes archives, avec les mêmes réglages, donc obtient les mêmes résultats.

Fusion : l'étude est vue comme une liste de valeurs (« fiche/ABC123/groupe », « exclusion/… »).
`.equipe.json`, à côté de la base, garde l'état de la dernière synchronisation. Une valeur qui a
changé d'un seul côté est reprise de l'autre. Si elle a changé des deux côtés, la valeur partagée
l'emporte et le désaccord est signalé. L'écriture échoue si quelqu'un a écrit entre-temps ; on relit
alors et on recommence : aucune modification n'est écrasée sans être vue.

Le fichier contient la fiche des participants (données personnelles) : le dossier ne doit être
ouvert qu'aux investigateurs de l'étude.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import platform
import random
import shutil
import sqlite3
import time
import urllib.parse
import uuid
from contextlib import nullcontext
from pathlib import Path

import pandas as pd

from . import __version__, etude, fiche

FILE = "acceleroap_equipe.json"
STATE = ".equipe.json"
FORMAT = 1
JOURNAL_MAX = 400
SHARED = {"titre": "Nom de l'étude", "debut": "Début du recueil", "fin": "Fin du recueil",
          "seulement_fiche": "Seulement les participants de la fiche", "axivity_emplacement": "Emplacement habituel des capteurs",
          "telephones": "Réglages des téléphones"}
PARAM_LABEL = {"port_min_h": "Durée de port minimale (h)", "periode_mode": "Période analysée", "periode_debut": "Période, de",
               "periode_fin": "Période, à", "jeu_enmo": "Seuils d'intensité", "classification_s": "Tranches de classement (s)",
               "bout_mvpa_min": "Durée minimale de MVPA (min)", "sed_long_min": "Période sédentaire longue (min)",
               "regle_pose": "Téléphone posé non compté"}
CELLS = [k for k in fiche.KEYS if fiche.KIND[k] != "calc" and k != "participant"]


class TeamError(ValueError):
    """Problème de partage : message à montrer tel quel."""


class Changed(Exception):
    """Quelqu'un a écrit entre la lecture et l'écriture."""


def _again(action, tries: int = 40):
    """Windows refuse un instant de lire ou de remplacer un fichier qu'un autre programme a ouvert."""
    for i in range(tries):
        try:
            return action()
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.05)


# --------------------------------------------------------------------------- dossier commun
class Dav:
    """Dossier Nextcloud, par WebDAV."""

    def __init__(self, url: str, user: str, password: str):
        from .nextcloud import normalize_url
        self.url = normalize_url(url).rstrip("/") + "/"
        self.user, self.password = user, password

    def _call(self, name: str, method: str = "GET", data: bytes | None = None, headers: dict | None = None):
        from .nextcloud import _request
        return _request(self.url + name, self.user, self.password, method, data, headers)

    def create(self) -> None:
        from .nextcloud import NextcloudError
        try:
            self._call("", "MKCOL").close()
        except NextcloudError as e:
            if e.code == 405:                 # le dossier existe déjà
                return
            if e.code in (403, 409):
                raise TeamError("Le dossier d'équipe n'a pas pu être créé à cette adresse. Créez-le dans Nextcloud, puis réessayez.") from e
            raise

    def read(self) -> tuple[bytes, str] | None:
        from .nextcloud import NextcloudError
        try:
            with self._call(FILE, headers={"Cache-Control": "no-cache"}) as r:
                tag = r.headers.get("ETag") or r.headers.get("OC-ETag") or ""
                return r.read(), tag.removeprefix("W/").replace("-gzip", "")
        except NextcloudError as e:
            if e.code == 404:
                return None
            if e.code == 403:
                raise TeamError("Accès refusé au dossier d'équipe : a-t-il été partagé avec votre compte ?") from e
            raise

    def write(self, data: bytes, tag: str | None) -> None:
        from .nextcloud import NextcloudError
        cond = {"If-None-Match": "*"} if tag is None else {"If-Match": tag} if tag else {}
        try:
            self._call(FILE, "PUT", data, {"Content-Type": "application/json", **cond}).close()
        except NextcloudError as e:
            if e.code in (412, 423):
                raise Changed from e
            if e.code in (404, 409):
                raise TeamError("Le dossier d'équipe est introuvable à cette adresse.") from e
            if e.code == 403:
                raise TeamError("Vous pouvez lire le dossier d'équipe, mais pas y écrire : demandez à son propriétaire "
                                "de le partager avec le droit de modification.") from e
            raise


class Folder:
    """Dossier du réseau, ou synchronisé par un autre logiciel."""

    def __init__(self, path: str):
        self.path = Path(path)

    def create(self) -> None:
        try:
            self.path.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise TeamError(f"Le dossier d'équipe n'a pas pu être créé ({e.strerror or e}).") from e

    def read(self) -> tuple[bytes, str] | None:
        if not self.path.is_dir():
            raise TeamError(f"Dossier d'équipe introuvable : {self.path}")
        try:
            data = _again((self.path / FILE).read_bytes)
        except FileNotFoundError:
            return None
        except PermissionError as e:
            raise TeamError("Vous n'avez pas le droit de lire le dossier d'équipe.") from e
        return data, hashlib.sha1(data).hexdigest()

    def write(self, data: bytes, tag: str | None) -> None:
        lock, end = self.path / (FILE + ".verrou"), time.monotonic() + 10
        while True:
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY))
                break
            except FileExistsError:
                try:
                    if time.time() - lock.stat().st_mtime > 30:        # laissé par un arrêt brutal
                        lock.unlink(missing_ok=True)
                except OSError:
                    pass
                if time.monotonic() > end:
                    raise TeamError("Le dossier d'équipe est occupé. Réessayez dans un instant.") from None
                time.sleep(0.1)
            except PermissionError as e:      # refus réel, ou verrou en cours d'effacement (Windows)
                if time.monotonic() > end - 8:
                    raise TeamError("Vous n'avez pas le droit d'écrire dans le dossier d'équipe.") from e
                time.sleep(0.1)
        try:
            now = self.read()
            if (now[1] if now else None) != tag:
                raise Changed
            tmp = self.path / f"{FILE}.{uuid.uuid4().hex[:8]}.part"
            tmp.write_bytes(data)
            _again(lambda: os.replace(tmp, self.path / FILE))
        finally:
            _again(lambda: lock.unlink(missing_ok=True))


def is_web(address: str) -> bool:
    return address.lower().startswith(("http://", "https://"))


def store(address: str, user: str = "", password: str = ""):
    address = address.strip()
    if not address:
        raise TeamError("Indiquez le dossier d'équipe.")
    if not is_web(address):
        if not Path(address).is_absolute():
            raise TeamError("Indiquez une adresse WebDAV (https://…) ou le chemin complet d'un dossier.")
        return Folder(address)
    if not address.lower().startswith("https://") and not os.environ.get("ACCELEROAP_HTTP_TEST"):
        raise TeamError("L'adresse du dossier d'équipe doit commencer par https:// pour protéger le mot de passe.")
    if not user:
        raise TeamError("Indiquez votre identifiant Nextcloud.")
    return Dav(address, user, password)


def load(st) -> tuple[dict, str] | None:
    for left in (2, 1, 0):                    # un fichier en cours d'écriture ailleurs se lit au second essai
        got = st.read()
        if got is None:
            return None
        try:
            doc = json.loads(got[0].decode("utf-8"))
            if not isinstance(doc["donnees"], dict) or not isinstance(doc["format"], int):
                raise ValueError("contenu inattendu")
            break
        except (ValueError, KeyError, TypeError) as e:
            if not left:
                raise TeamError("Le fichier partagé de l'équipe est illisible. Il n'a pas été modifié.") from e
            time.sleep(0.4)
    if doc["format"] > FORMAT:
        raise TeamError("Cette étude est partagée par une version plus récente du logiciel : mettez le vôtre à jour.")
    return doc, got[1]


def dump(doc: dict) -> bytes:
    return json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=True).encode("utf-8")


# --------------------------------------------------------------------------- étude ↔ liste de valeurs
def _mine(key: str) -> bool:
    """Valeurs que cette version sait lire ; les autres sont laissées telles quelles."""
    kind, _, rest = key.partition("/")
    return {"reglage": rest in SHARED, "parametre": rest in etude.PARAMS}.get(kind, kind in ("fiche", "exclusion", "retrait"))


def collect(db: Path) -> dict:
    s, out = etude.load_study(db), {}
    for k in SHARED:
        if s[k]:
            out[f"reglage/{k}"] = s[k]
    for k, v in etude.read_params(db).items():
        out[f"parametre/{k}"] = v
    for r in fiche.load_register(etude.register_path(db)).to_dict(orient="records"):
        code = r.pop("participant")
        if not code:
            continue
        out[f"fiche/{code}"] = 1
        for k, v in r.items():
            if v and fiche.KIND.get(k) != "calc":
                out[f"fiche/{code}/{k}"] = v
    if db.exists():
        con = sqlite3.connect(db)
        try:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "exclusions" in tables:
                for p, src, d, m in con.execute("SELECT participant, source, date, motif FROM exclusions"):
                    out[f"exclusion/{p}|{src}|{d}"] = m
            if "retraits" in tables:
                for p, d, a, z in con.execute("SELECT participant, date, debut, fin FROM retraits"):
                    out[f"retrait/{p}|{d}|{a}|{z}"] = 1
        finally:
            con.close()
    return out


def apply(db: Path, before: dict, after: dict) -> None:
    """Écrit dans l'étude locale les valeurs qui diffèrent entre `before` et `after`."""
    diff = {k for k in {*before, *after} if _mine(k) and before.get(k) != after.get(k)}
    regl = {k[8:]: after.get(k, "") for k in diff if k.startswith("reglage/")}
    if regl:
        etude.save_study(db, regl)
    par = {k[10:]: after[k] for k in diff if k.startswith("parametre/") and k in after}
    if par:
        etude.write_params(db, par)
    if any(k.startswith("fiche/") for k in diff):
        path = etude.register_path(db)
        cols = [c for c in fiche.load_register(path).columns if c not in fiche.KEYS]
        rows: dict[str, dict] = {}
        for k, v in after.items():
            if k.startswith("fiche/"):
                _, code, *col = k.split("/", 2)
                r = rows.setdefault(code, {"participant": code})
                if col:
                    r[col[0]] = v
                    if col[0] not in fiche.KEYS and col[0] not in cols:
                        cols.append(col[0])
        if path.exists():
            shutil.copy2(path, path.with_suffix(".sauvegarde.csv"))
        fiche.save_register(pd.DataFrame(list(rows.values()), columns=fiche.KEYS + cols).fillna(""), path)
    marks = [k for k in diff if k.startswith(("exclusion/", "retrait/"))]
    if marks:
        from .base import _prepare
        now = dt.datetime.now().isoformat(timespec="seconds")
        con = sqlite3.connect(db, timeout=20)
        try:
            _prepare(con, lambda *_: None)
            for k in marks:
                kind, _, rest = k.partition("/")
                f = rest.split("|")
                if kind == "exclusion":
                    con.execute("DELETE FROM exclusions WHERE participant=? AND source=? AND date=?", f)
                    if k in after:
                        con.execute("INSERT INTO exclusions VALUES (?,?,?,?,?)", (*f, after[k], now))
                else:
                    con.execute("DELETE FROM retraits WHERE participant=? AND date=? AND debut=? AND fin=?", (f[0], f[1], int(f[2]), int(f[3])))
                    if k in after:
                        con.execute("INSERT INTO retraits VALUES (?,?,?,?,?)", (f[0], f[1], int(f[2]), int(f[3]), now))
            con.commit()
        finally:
            con.close()


def _row(items: dict, code: str) -> dict:
    head = f"fiche/{code}"
    return {k: v for k, v in items.items() if k == head or k.startswith(head + "/")}


def merge(local: dict, base: dict, remote: dict) -> tuple[dict, list[str]]:
    """Fusion à trois : (résultat, clés en désaccord, tranchées en faveur du partage)."""
    out, clash = {}, []
    codes = {k.split("/")[1] for d in (local, base, remote) for k in d if k.startswith("fiche/")}
    settled: set[str] = set()
    for code in codes:                        # une personne retirée d'un côté et modifiée de l'autre est gardée
        lo, ba, re_ = _row(local, code), _row(base, code), _row(remote, code)
        if ba and (not lo or not re_):
            keep = lo or re_
            if keep and keep != ba:
                out.update(keep)
            settled |= {*lo, *ba, *re_}
    for k in {*local, *base, *remote} - settled:
        a, b, c = local.get(k), base.get(k), remote.get(k)
        if not _mine(k) or a == b or a == c:
            v = c
        elif c == b:
            v = a
        else:
            v = c
            clash.append(k)
        if v is not None:
            out[k] = v
    return out, sorted(clash)


# --------------------------------------------------------------------------- mots pour le journal
def _day(iso: str) -> str:
    try:
        return dt.date.fromisoformat(iso).strftime("%d/%m/%Y")
    except ValueError:
        return iso


def _moment(text: str) -> str:
    from .recueil import parse_moment
    try:
        d = parse_moment(text)
    except ValueError:
        return text
    return d.strftime("%d/%m/%Y") + (d.strftime(" à %H:%M") if (d.hour, d.minute) != (0, 0) else "")


def _value(k: str, v) -> str:
    if v is None:
        return "aucune" if k in ("debut", "fin") else "non" if k == "seulement_fiche" else "vide"
    return {True: "oui", False: "non"}.get(v, str(v)) if isinstance(v, bool) else "oui" if k == "seulement_fiche" else \
        _moment(v) if k in ("debut", "fin") else f"{v:g}".replace(".", ",") if isinstance(v, float) else str(v)


def describe(before: dict, after: dict) -> list[str]:
    """Modifications en clair, sans aucune valeur de la fiche."""
    out, diff = [], sorted(k for k in {*before, *after} if before.get(k) != after.get(k))
    for k in diff:
        kind, _, rest = k.partition("/")
        if kind == "reglage" and rest in SHARED:
            out.append(SHARED[rest] + (" modifiés" if rest == "telephones" else f" : {_value(rest, after.get(k))}"))
        elif kind == "parametre":
            out.append(f"{PARAM_LABEL.get(rest, rest)} : {_value(rest, before.get(k))} → {_value(rest, after.get(k))}" if k in before
                       else f"{PARAM_LABEL.get(rest, rest)} : {_value(rest, after.get(k))}")
        elif kind == "exclusion":
            p, _, d = rest.split("|")
            what = f"Journée du {_day(d)} de {p}" if d else f"Participant {p}"
            out.append(f"{what} {'exclue' if d else 'exclu'} : {after[k]}" if k in after else f"{what} {'réintégrée' if d else 'réintégré'}")
        elif kind == "retrait":
            p, d, a, z = rest.split("|")
            hm = [f"{int(x) // 60:02d}:{int(x) % 60:02d}" for x in (a, z)]
            out.append(f"Plage {hm[0]}–{hm[1]} du {_day(d)} de {p} {'retirée' if k in after else 'rétablie'} de la comparaison")
    codes = sorted({k.split("/")[1] for k in diff if k.startswith("fiche/")})
    new = [c for c in codes if f"fiche/{c}" not in before]
    gone = [c for c in codes if f"fiche/{c}" not in after]
    for label, group in (("ajoutés à la fiche", new), ("retirés de la fiche", gone), ("modifiés dans la fiche", [c for c in codes if c not in new + gone])):
        if group:
            one = len(group) == 1
            out.append(f"{len(group)} participant{'' if one else 's'} {label.replace('és ', 'é ') if one else label} : " + ", ".join(group[:8]) + (" …" if len(group) > 8 else ""))
    return out


# --------------------------------------------------------------------------- synchronisation
def state_file(db: Path) -> Path:
    return Path(db).parent / STATE


def load_state(db: Path) -> dict:
    try:
        return json.loads(_again(lambda: state_file(db).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def member(s: dict) -> str:
    return s["nom"] or s["utilisateur"] or os.environ.get("USERNAME") or os.environ.get("USER") or "Investigateur"


def _hash(db: Path) -> str:
    from .base import _params_hash
    return _params_hash(etude.study_config(db))


def sync(db: str | Path, st, first: bool = False, lock=None) -> dict:
    """Échange les modifications avec le dossier commun. `first` : premier partage de l'étude. `lock` protège
    l'écriture locale, pas l'échange : on peut continuer à travailler pendant ce temps.

    Renvoie {recu, envoye, desaccords, recalcul} : des phrases à montrer, et si la base est à recalculer.
    """
    db = Path(db)
    s = etude.load_study(db)
    me, poste = member(s), platform.node() or "ordinateur"
    for attempt in range(30):                 # à chaque tour, au moins un des ordinateurs réussit
        base = load_state(db).get("donnees", {})
        local, got = collect(db), load(st)
        if got is None:
            if not first or base:
                raise TeamError("Le fichier partagé n'est plus dans le dossier d'équipe. Vos données sont intactes. Vérifiez l'adresse, "
                                "ou arrêtez le partage puis partagez de nouveau l'étude.")
            doc, tag = {"format": FORMAT, "etude_id": s["equipe_id"], "depot": etude.depot_name(s), "source": s["source"],
                        "donnees": {}, "membres": {}, "journal": []}, None
        else:
            doc, tag = got
            if doc.get("etude_id") != s["equipe_id"]:
                raise TeamError("Le dossier d'équipe contient une autre étude que celle-ci. Rien n'a été échangé.")
        remote = doc["donnees"]
        after, clash = merge(local, base, remote)
        sent = describe(remote, after)
        now = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        who = f"{me}@{poste}"
        old = doc["membres"].get(who) or {}
        card = {"nom": me, "poste": poste, "version": __version__}
        seen = old.get("vu_le")
        stale = not seen or dt.datetime.fromisoformat(now) - dt.datetime.fromisoformat(seen) > dt.timedelta(minutes=10)
        if after != remote or stale or {k: old.get(k) for k in card} != card:
            new = {**doc, "donnees": after, "membres": {**doc["membres"], who: {**card, "vu_le": now}}}
            if tag is None:
                sent = ["Étude partagée avec l'équipe"]
            elif who not in doc["membres"]:
                sent = [f"{me} rejoint l'étude"] + sent
            new["journal"] = (doc["journal"] + [{"le": now, "qui": me, "poste": poste, "quoi": q} for q in sent])[-JOURNAL_MAX:]
            try:
                st.write(dump(new), tag)
            except Changed:
                time.sleep(random.uniform(0.05, 0.15) * min(attempt + 1, 6))
                continue
            doc = new
        else:
            sent = []
        with lock or nullcontext():
            if collect(db) != local:          # modifié ici pendant l'échange : on reprend avec cette modification
                continue
            old_hash = _hash(db)
            apply(db, local, after)
            state = {"donnees": after, "le": now, "membres": doc["membres"], "journal": doc["journal"][-120:]}
            tmp = state_file(db).with_suffix(".tmp")
            tmp.write_text(json.dumps(state, ensure_ascii=False), encoding="utf-8")
            _again(lambda: os.replace(tmp, state_file(db)))
        return {"recu": describe(local, after), "envoye": sent,
                "desaccords": [describe({}, {k: after.get(k, "")})[0] if not k.startswith("fiche/") else
                               f"Fiche de {k.split('/')[1]}, {fiche.LABEL.get(k.split('/')[-1], k.split('/')[-1])}" for k in clash],
                "recalcul": _hash(db) != old_hash}
    raise TeamError("Le dossier d'équipe est très sollicité. Réessayez dans un instant.")


def check_register(db: Path) -> None:
    if etude.register_path(db).suffix.lower() in (".xlsx", ".xls"):
        raise TeamError("La fiche des participants est un fichier Excel. Pour la partager, enregistrez-la en CSV ou videz son chemin "
                        "dans Réglages, afin d'utiliser participants.csv.")


def suggest(s: dict) -> str:
    """Adresse proposée : un dossier frère du dépôt."""
    if s["source"] == "nextcloud" and s["webdav"]:
        return s["webdav"].rstrip("/") + "_equipe"
    return ""


def share(db: str | Path, address: str, nom: str, password: str) -> dict:
    """Ouvre l'étude à l'équipe : crée le dossier commun et y dépose les réglages actuels."""
    db = Path(db)
    check_register(db)
    s = etude.load_study(db)
    st = store(address, s["utilisateur"], password)
    st.create()
    got = load(st)
    ident = s["equipe_id"] or uuid.uuid4().hex
    if got and got[0].get("etude_id") != ident:
        raise TeamError(f"Ce dossier contient déjà l'étude partagée « {got[0]['donnees'].get('reglage/titre') or 'sans nom'} ». Pour y travailler, "
                        "utilisez « Rejoindre une étude partagée ». Sinon, choisissez un autre dossier.")
    state_file(db).unlink(missing_ok=True)
    etude.save_study(db, {"equipe": address, "equipe_id": ident, "nom": nom})
    try:
        return sync(db, st, first=True)
    except Exception:
        etude.save_study(db, {"equipe": "", "equipe_id": s["equipe_id"]})
        raise


def leave(db: str | Path) -> None:
    """Arrête le partage sur cet ordinateur ; le dossier commun et les autres continuent. L'identifiant
    est gardé : partager de nouveau au même endroit reprend la même étude."""
    etude.save_study(db, {"equipe": ""})
    state_file(Path(db)).unlink(missing_ok=True)


def guess_depot(address: str, name: str) -> str:
    """Adresse probable du dépôt pour un collègue : à côté du dossier d'équipe, dans SES fichiers."""
    if not name or not is_web(address):
        return ""
    return address.rstrip("/").rsplit("/", 1)[0] + "/" + urllib.parse.quote(name)


def join(address: str, user: str, password: str, nom: str, folder: Path) -> Path:
    """Crée sur cet ordinateur une étude déjà partagée par un collègue."""
    st = store(address, user, password)
    got = load(st)
    if got is None:
        raise TeamError("Aucune étude partagée à cette adresse. Vérifiez-la avec votre collègue : c'est l'adresse du dossier d'équipe, "
                        "telle qu'elle apparaît dans vos fichiers Nextcloud.")
    doc = got[0]
    folder.mkdir(parents=True, exist_ok=True)
    db = folder / etude.DB_NAME
    if db.exists():
        raise TeamError("Ce dossier contient déjà une étude. Choisissez-en un autre.")
    etude.save_study(db, {"titre": doc["donnees"].get("reglage/titre", ""), "source": doc.get("source") or "nextcloud",
                          "webdav": guess_depot(address, doc.get("depot", "")), "utilisateur": user,
                          "equipe": address, "equipe_id": doc["etude_id"], "nom": nom})
    from .base import _prepare
    con = sqlite3.connect(db)
    try:
        _prepare(con, lambda *_: None)
        con.commit()
    finally:
        con.close()
    # à l'arrivée, rien n'est à envoyer : les valeurs partagées remplacent les valeurs par défaut
    state = state_file(db)
    state.write_text(json.dumps({"donnees": collect(db)}, ensure_ascii=False), encoding="utf-8")
    try:
        sync(db, st)
    except Exception:
        for f in (db, state, etude.study_file(db)):
            f.unlink(missing_ok=True)
        raise
    return db


def view(db: str | Path) -> dict:
    """Pour la page « Équipe »."""
    s, state = etude.load_study(db), load_state(Path(db))
    return {"adresse": s["equipe"], "nom": member(s), "propose": suggest(s), "le": state.get("le"),
            "membres": sorted(state.get("membres", {}).values(), key=lambda m: m.get("vu_le", ""), reverse=True),
            "journal": state.get("journal", [])[::-1]}
