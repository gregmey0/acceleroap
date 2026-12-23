"""Logiciel AccéléroAP : serveur local et fenêtre.

Le logiciel est une page affichée dans sa propre fenêtre (Edge ou Chrome en mode application ;
à défaut, le navigateur habituel). Elle dialogue avec ce petit serveur, qui n'écoute que sur
cet ordinateur (127.0.0.1) et exige un jeton tiré au hasard à chaque lancement : ni le réseau
ni un autre site ouvert dans le navigateur ne peuvent lire les données.

Le programme s'arrête quand la fenêtre est fermée (et que l'analyse en cours est terminée).
Le mot de passe Nextcloud n'est jamais écrit : il reste en mémoire le temps d'un lancement.
"""
from __future__ import annotations

import hmac
import http.server
import json
import os
import queue
import secrets
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pandas as pd

from . import __version__, capteurs, classes, codeqr, equipe, etude, fiche
from .base import Cancelled, export_results, read_tables, set_exclusion, study_payload, update_database, upgrade
from .nextcloud import NextcloudError
from .recueil import parse_moment, window

MAX_BODY = 5_000_000


class ApiError(ValueError):
    """Erreur à montrer telle quelle à l'utilisateur."""


def open_path(p: str | Path) -> None:
    """Ouvre un fichier ou un dossier avec le logiciel par défaut du système."""
    p = str(p)
    if sys.platform.startswith("win"):
        os.startfile(p)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", p],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# --------------------------------------------------------------------------- travail en cours
class Job:
    def __init__(self, name: str):
        self.name, self.lines, self.done, self.total, self.text = name, [], 0, 0, "Préparation"
        self.running, self.error, self.cancel, self.result = True, "", False, None

    def log(self, msg="") -> None:
        self.lines.append(str(msg))

    def progress(self, done, total, text) -> None:
        self.done, self.total, self.text = done, total, text

    def view(self) -> dict:
        return {"nom": self.name, "en_cours": self.running, "fait": self.done, "total": self.total, "texte": self.text,
                "journal": self.lines[-200:], "erreur": self.error, "annule": self.cancel, "resultat": self.result}


# --------------------------------------------------------------------------- application
class Study:
    """État du logiciel : étude ouverte, travail en cours, fenêtres de choix de fichiers."""

    def __init__(self):
        self.db: Path | None = None
        self.password = os.environ.get("ACCELEROAP_MDP", "")
        self.job: Job | None = None
        self.lock = threading.Lock()
        self.dialogs: queue.Queue = queue.Queue()
        self.has_dialogs = False
        self.clients = 0
        self.last_client = time.monotonic()
        self.force_stop = False
        self.later: threading.Timer | None = None
        self.checked: Path | None = None      # base dont le format a été vérifié
        self.upgrade_lock = threading.Lock()
        self.edit_lock = threading.RLock()    # une seule écriture à la fois dans l'étude (fiche, exclusions, équipe)
        self.team: dict = {"n": 0}            # dernier échange avec l'équipe, suivi par la page
        self.team_timer: threading.Timer | None = None
        etude.load_prefs()                    # reprend l'étude réglée dans la version 1 ; l'étude se choisit à l'écran

    # ---- lecture
    def need(self) -> Path:
        if self.db is None:
            raise ApiError("Aucune étude ouverte.")
        return self.db

    def register_path(self) -> Path:
        return etude.register_path(self.need())

    def ready(self) -> None:
        """Une base de la version 1 est mise à niveau dès l'ouverture, après une copie de sauvegarde."""
        with self.upgrade_lock:
            if self.db is None or self.checked == self.db:
                return
            try:
                upgrade(self.db)
            except (OSError, sqlite3.Error, ValueError) as e:
                raise ApiError(f"Cette étude n'a pas pu être ouverte ou mise à niveau ({e}). Elle n'a pas été "
                               "modifiée. Fermez les autres logiciels qui l'utilisent (Nextcloud, OneDrive, "
                               "DB Browser), puis relancez. Vous pouvez aussi en ouvrir une autre avec « Changer d'étude ».") from e
            self.checked = self.db

    def state(self) -> dict:
        try:
            self.ready()
        except ApiError:
            pass                              # expliqué à la lecture des données
        out = {"version": __version__, "etude": None, "travail": self.job.view() if self.job else None,
               "dialogues": self.has_dialogs, "dossier_conseille": str(etude.documents()),
               "equipe": self.team}
        if self.db is None:
            out["etudes"] = etude.known_studies()
        else:
            s = etude.load_study(self.db)
            info = {}
            if self.db.exists():
                con = sqlite3.connect(self.db)
                try:
                    info = dict(con.execute("SELECT cle, valeur FROM infos"))
                except sqlite3.Error:
                    pass
                finally:
                    con.close()
            out["etude"] = {**s, "chemin": str(self.db), "dossier_etude": str(self.db.parent),
                            "maj": info.get("derniere_mise_a_jour"), "mdp_connu": bool(self.password),
                            "parametres": etude.read_params(self.db), "fiche": str(self.register_path()),
                            "excel": self.db.with_suffix(".xlsx").exists(),
                            "a_recalculer": info.get("a_recalculer") == "1"}
        return out

    def data(self) -> dict | None:
        db = self.need()
        if not db.exists():
            return None
        self.ready()
        con = sqlite3.connect(db)
        try:
            cfg = etude.study_config(db)
            t = read_tables(con, cfg)
        finally:
            con.close()
        if t["jours"].empty:
            return None
        return study_payload(t, cfg, self.register_path(), etude.study_title(db))

    # ---- étude
    def open_study(self, path: str) -> None:
        db = Path(path)
        if db.is_dir():
            found = sorted(db.glob("*.sqlite"))
            if not found:
                raise ApiError("Ce dossier ne contient pas d'étude AccéléroAP (fichier .sqlite).")
            db = found[0]
        if not db.exists() or db.suffix.lower() != ".sqlite":
            raise ApiError(f"Étude introuvable : {path}")
        self._switch(db)

    def _switch(self, db: Path | None) -> None:
        """Change d'étude ; le mot de passe est oublié si le compte n'est plus le même."""
        self.idle("Attendez la fin de l'analyse en cours avant de changer d'étude.")
        self.flush()
        before = etude.load_study(self.db)["utilisateur"] if self.db else ""
        self.db = db.resolve() if db else None
        self.job, self.team = None, {"n": self.team["n"]}
        if self.db:
            etude.remember(self.db)
            now = etude.load_study(self.db)["utilisateur"]
            if before and now and now != before:
                self.password = os.environ.get("ACCELEROAP_MDP", "")

    def idle(self, message: str) -> None:
        if self.job and self.job.running:
            raise ApiError(message)

    def close_study(self) -> None:
        self._switch(None)

    def new_study(self, titre: str, dossier: str, modele: str = "", reglages: dict | None = None) -> None:
        """`modele` : étude dont on reprend les règles d'analyse et les réglages des téléphones."""
        self.idle("Attendez la fin de l'analyse en cours avant de créer une étude.")
        titre, folder = titre.strip(), Path(dossier.strip())
        if not titre:
            raise ApiError("Donnez un nom à l'étude.")
        if not dossier.strip() or not folder.is_absolute():
            raise ApiError("Choisissez le dossier où ranger l'étude.")
        folder.mkdir(parents=True, exist_ok=True)
        db = folder / etude.DB_NAME
        if db.exists():
            raise ApiError("Ce dossier contient déjà une étude. Ouvrez-la, ou choisissez un autre dossier.")
        keep = {}
        if modele:
            m = Path(modele)
            keep = {k: v for k, v in etude.load_study(m).items() if k in ("source", "utilisateur", "axivity_emplacement", "telephones", "nom")}
            if etude.params_file(m).exists():
                shutil.copy2(etude.params_file(m), folder / "parametres.toml")
        etude.save_study(db, {"source": "nextcloud", **keep, **(reglages or {}), "titre": titre})   # Nextcloud : origine habituelle
        con = sqlite3.connect(db)
        try:
            from .base import _prepare
            _prepare(con, lambda *_: None)
            con.commit()
        finally:
            con.close()
        self._switch(db)

    def reset(self, debut: str, garder_fiche: bool) -> dict:
        """Remet l'étude à zéro ; l'ancienne version reste ouvrable."""
        self.idle("Une analyse est en cours. Attendez qu'elle se termine.")
        self.ready()
        self.flush()
        with self.edit_lock:
            try:
                old = etude.reset_study(self.need(), debut, garder_fiche)
            except ValueError as e:
                raise ApiError(str(e)) from e
            except OSError as e:
                raise ApiError(f"La remise à zéro n'a pas pu se faire : {e}.") from e
        self.job = None
        self.share_later(0)
        return {"ancienne": str(old)}

    # ---- équipe
    def team_store(self):
        s = etude.load_study(self.need())
        if not s["equipe"]:
            return None
        if equipe.is_web(s["equipe"]) and not self.password:
            raise ApiError("MOT_DE_PASSE")
        return equipe.store(s["equipe"], s["utilisateur"], self.password)

    def team_sync(self, log=lambda *_: None, analyse: bool = False) -> dict | None:
        """Échange avec l'équipe ; None si l'étude n'est pas partagée. `analyse` : la base est recalculée juste après."""
        db, st = self.need(), self.team_store()
        if st is None:
            return None
        self.team = {**self.team, "en_cours": True}
        try:
            r = equipe.sync(db, st, lock=self.edit_lock)
        except (equipe.TeamError, NextcloudError, OSError) as e:
            self.team = {"n": self.team["n"] + 1, "erreur": str(e)}
            if getattr(e, "code", 0) == 401:
                self.password = ""            # redemandé au prochain essai
            raise
        for title, key in (("Reçu de l'équipe", "recu"), ("Envoyé à l'équipe", "envoye"), ("Désaccord, valeur partagée gardée", "desaccords")):
            for t in r[key]:
                log(f"{title} : {t}")
        self.team = {"n": self.team["n"] + 1, "erreur": "", "le": time.strftime("%H:%M"), **r, "recalcul": r["recalcul"] and not analyse}
        return r

    def share_later(self, delay_s: float = 1.2) -> None:
        """Après une modification : l'envoie à l'équipe en arrière-plan. Sans mot de passe, elle partira à la
        prochaine actualisation."""
        if self.db is None or not etude.load_study(self.db)["equipe"]:
            return
        if self.team_timer:
            self.team_timer.cancel()
        db = self.db

        def run():
            if self.db != db:
                return
            if self.job and self.job.running:
                return self.share_later(3)
            try:
                r = self.team_sync()
                if r and r["recu"]:
                    self.rewrite_outputs()
            except Exception:  # noqa: BLE001 — l'erreur est dans self.team, montrée par la page
                pass
        self.team_timer = threading.Timer(delay_s, run)
        self.team_timer.daemon = True
        self.team_timer.start()

    # ---- travaux
    def start(self, name: str, target) -> None:
        with self.lock:
            if self.job and self.job.running:
                raise ApiError("Une analyse est déjà en cours.")
            job = self.job = Job(name)

        def run():
            try:
                job.result = target(job)
            except Cancelled:
                job.log("Analyse arrêtée : ce qui était déjà calculé est gardé.")
            except (ValueError, RuntimeError, SystemExit, OSError) as e:
                job.error = str(e) or type(e).__name__
                job.log("Problème : " + job.error)
            except Exception as e:  # noqa: BLE001
                job.error = f"{type(e).__name__} : {e}"
                job.log(traceback.format_exc())
            finally:
                job.running = False
        threading.Thread(target=run, daemon=True, name="analyse").start()

    def refresh(self, password: str | None, full: bool) -> None:
        db, s = self.need(), etude.load_study(self.need())
        self.ready()
        if password:
            self.password = password
        if s["source"] == "nextcloud":
            if not s["webdav"] or not s["utilisateur"]:
                raise ApiError("Indiquez l'adresse WebDAV et votre identifiant dans Réglages.")
            if not s["webdav"].lower().startswith("https://") and not os.environ.get("ACCELEROAP_HTTP_TEST"):
                raise ApiError("L'adresse WebDAV doit commencer par https:// pour protéger le mot de passe.")
            if not self.password:
                raise ApiError("MOT_DE_PASSE")
        elif not s["dossier"] or not Path(s["dossier"]).is_dir():
            raise ApiError("Choisissez le dossier des archives dans Réglages.")

        def work(job: Job):
            if s["equipe"]:
                job.progress(0, 0, "Échange avec l'équipe")
                try:
                    self.team_sync(job.log, analyse=True)
                except (equipe.TeamError, NextcloudError, ApiError, OSError) as e:
                    job.log(f"Échange avec l'équipe impossible : {e} L'analyse continue avec vos réglages.")
            cfg = etude.study_config(db)       # après l'échange : l'équipe a pu changer les règles
            depot = Path(s["dossier"]) if s["source"] != "nextcloud" else db.parent / "archives_recues"
            if s["source"] == "nextcloud":
                from .nextcloud import sync_folder
                job.progress(0, 0, "Récupération des archives sur Nextcloud")
                try:
                    sync_folder(s["webdav"], s["utilisateur"], self.password, depot, log=job.log,
                                progress=job.progress, cancelled=lambda: job.cancel, keep=window(cfg).archive)
                except NextcloudError as e:
                    if "refusé par Nextcloud" in str(e):
                        self.password = ""
                    raise
            return update_database(depot, db, cfg, full=full, log=job.log, progress=job.progress, cancelled=lambda: job.cancel)
        self.start("Mise à jour", work)

    def pair(self, body: dict) -> None:
        """Ajoute les fichiers de capteur d'un participant : il entre dans l'étude de validation."""
        db, cfg = self.need(), etude.study_config(self.need())
        try:
            corr = float(str(body.get("correction_s") or 0).replace(",", "."))
        except ValueError as e:
            raise ApiError("La correction de l'horloge est un nombre de secondes, par exemple -7 ou 3600.") from e
        pid, paths = str(body.get("participant") or ""), [str(p) for p in body.get("fichiers") or []]

        def work(job: Job):
            r = capteurs.add(db, cfg, pid, paths, str(body.get("emplacement") or ""), corr, log=job.log, step=job.progress,
                             remplacer=bool(body.get("remplacer")))
            job.progress(1, 1, "Écriture des résultats")
            self.rewrite_outputs()
            return {"apparie": r}
        self.start(f"Appariement de {pid}", work)

    def demo(self) -> None:
        import tempfile
        root = Path(tempfile.gettempdir()) / "AcceleroAP_demonstration"
        self.flush()

        def work(job: Job):
            from .demo import build
            shutil.rmtree(root, ignore_errors=True)
            job.log("Création de données simulées et analyse…")
            self.db = build(root, log=job.log, progress=job.progress, cancelled=lambda: job.cancel)
            return {"demo": True}
        self.start("Démonstration", work)

    def rewrite_outputs(self) -> None:
        """Réécrit Excel, page de résultats et bilans après une exclusion ou un changement de fiche."""
        db = self.need()
        con = sqlite3.connect(db)
        try:
            export_results(con, db.parent, db, etude.study_config(db), lambda *_: None, titre=etude.study_title(db))
        finally:
            con.close()

    def rewrite_later(self, delay_s: float = 2.0) -> None:
        """Même chose, un peu plus tard et en arrière-plan : plusieurs retouches de suite n'écrivent qu'une fois."""
        if self.later:
            self.later.cancel()

        def run():
            try:
                self.rewrite_outputs()
            except Exception:  # noqa: BLE001 — les fichiers seront réécrits à la prochaine mise à jour
                pass
        self.later = threading.Timer(delay_s, run)
        self.later.start()

    def flush(self) -> None:
        """Écrit tout de suite ce qui attendait (avant de changer d'étude)."""
        if self.later and self.later.is_alive():
            self.later.cancel()
            try:
                self.rewrite_outputs()
            except Exception:  # noqa: BLE001
                pass
        self.later = None

    # ---- choix de fichiers (fenêtre du système)
    def ask_path(self, kind: str, initial: str = "") -> str:
        if not self.has_dialogs:
            raise ApiError("Collez le chemin dans le champ : la fenêtre de choix n'est pas disponible ici.")
        box: queue.Queue = queue.Queue()
        self.dialogs.put((kind, initial, box))
        return box.get(timeout=1800)


# --------------------------------------------------------------------------- routes
def _register_view(st: Study) -> dict:
    df = fiche.load_register(st.register_path())
    extra = [c for c in df.columns if c not in fiche.KEYS]
    w = window({"recueil": {k: v for k, v in etude.study_config(st.need())["recueil"].items() if k != "codes"}})
    codes = sorted(fiche.codes_in_results(st.need().parent, w))
    return {"colonnes": [{"k": k, "label": lab, "type": kind} for k, lab, kind in fiche.COLUMNS]
            + [{"k": c, "label": c, "type": "text", "libre": True} for c in extra],
            "lignes": df.to_dict(orient="records"), "codes_donnees": codes, "chemin": str(st.register_path())}


def _save_register(st: Study, body: dict) -> dict:
    rows = body.get("lignes") or []
    known = fiche.codes_in_results(st.need().parent)
    errors, seen = [], set()
    for r in rows:
        code = fiche.normalize_code(r.get("participant", ""))
        for e in fiche.validate_row(r, seen, strict_code=code not in known):
            errors.append({"participant": code, "message": e})
        seen.add(code)
    if errors:
        return {"erreurs": errors}
    cols = [c for c in body.get("libres") or [] if c and c not in fiche.KEYS]
    df = pd.DataFrame(rows, columns=fiche.KEYS + cols).fillna("")
    path = st.register_path()
    if path.suffix.lower() in (".xlsx", ".xls"):
        raise ApiError("La fiche est un fichier Excel : modifiez-la dans Excel, ou videz son chemin dans Réglages pour utiliser participants.csv.")
    with st.edit_lock:
        if path.exists():
            shutil.copy2(path, path.with_suffix(".sauvegarde.csv"))
        fiche.save_register(df, path)
    return {"ok": True}


def _new_codes(st: Study, n: int) -> list[str]:
    """Codes d'anonymat tirés au hasard, sans les lettres et chiffres qui se confondent."""
    used = set(fiche.codes_in_results(st.need().parent)) | set(fiche.load_register(st.register_path())["participant"])
    out: list[str] = []
    while len(out) < n:
        c = "".join(secrets.choice("ABCDEFGHJKLMNPRTUVWXYZ") for _ in range(3)) + "".join(secrets.choice("23456789") for _ in range(3))
        if c not in used:
            used.add(c)
            out.append(c)
    return out


def _qr(body: dict) -> dict:
    base = {k: body.get(k) for k in ("u", "p", "e", "h", "w", "o", "r", "j", "l", "k")}
    out = []
    for code in body.get("codes") or [""]:
        cfg = {**base, "c": code}
        errs = codeqr.check(cfg)
        if errs:
            return {"erreurs": sorted(set(errs))}
        text = codeqr.encode(cfg)
        out.append({"code": code, "texte": text, "svg": codeqr.svg(text)})
    return {"codes": out}


def handle(st: Study, route: str, body: dict) -> dict | None:
    if route == "etat":
        return st.state()
    if route == "donnees":
        return st.data()
    if route == "travail":
        return st.job.view() if st.job else None
    if route == "etude/ouvrir":
        st.open_study(body["chemin"])
        return st.state()
    if route == "etude/nouvelle":
        st.new_study(body.get("titre", ""), body.get("dossier", ""), body.get("modele", ""), body.get("reglages"))
        return st.state()
    if route == "etude/fermer":
        st.close_study()
        return st.state()
    if route == "etude/oublier":
        etude.forget(body["chemin"])
        return st.state()
    if route == "etude/remise_a_zero":
        return st.reset(body.get("debut", ""), bool(body.get("garder_fiche", True)))
    if route == "etude/anciennes":
        return {"versions": etude.old_versions(st.need())}
    if route == "etude/telephones":            # réglages des codes QR, sans les mots de passe
        keep = {k: v for k, v in (body.get("reglages") or {}).items() if k not in ("p", "k")}
        with st.edit_lock:
            etude.save_study(st.need(), {"telephones": json.dumps(keep, ensure_ascii=False, sort_keys=True)})
        st.share_later()
        return {"ok": True}
    if route == "equipe":
        return equipe.view(st.need())
    if route == "equipe/partager":
        address = body.get("adresse", "").strip()
        if equipe.is_web(address):
            st.password = body.get("mdp") or st.password
            if not st.password:
                raise ApiError("MOT_DE_PASSE")
        with st.edit_lock:
            equipe.share(st.need(), address, body.get("nom", "").strip(), st.password)
        st.team = {"n": st.team["n"] + 1, "erreur": "", "le": time.strftime("%H:%M")}
        return equipe.view(st.need())
    if route == "equipe/synchroniser":
        st.idle("Une analyse est en cours : l'échange se fera avec elle.")
        st.password = body.get("mdp") or st.password
        r = st.team_sync()
        if r and r["recu"]:
            st.rewrite_outputs()
        return {**(r or {}), "equipe": equipe.view(st.need())}
    if route == "equipe/quitter":
        equipe.leave(st.need())
        st.team = {"n": st.team["n"] + 1}
        return equipe.view(st.need())
    if route == "equipe/rejoindre":
        folder = Path(body.get("dossier", "").strip())
        if not body.get("dossier", "").strip() or not folder.is_absolute():
            raise ApiError("Choisissez le dossier où ranger l'étude sur cet ordinateur.")
        st.idle("Attendez la fin de l'analyse en cours.")
        db = equipe.join(body.get("adresse", "").strip(), body.get("utilisateur", "").strip(), body.get("mdp", ""),
                         body.get("nom", "").strip(), folder)
        st._switch(db)
        st.password = body.get("mdp") or st.password
        return st.state()
    if route == "etude/reglages":
        db, new = st.need(), body.get("etude") or {}
        try:
            if new.get("debut"):
                parse_moment(new["debut"])
            if new.get("fin") and new.get("debut") and new["fin"] < parse_moment(new["debut"]).date().isoformat():
                raise ApiError("La fin du recueil est avant son début.")
        except ApiError:
            raise
        except ValueError as e:
            raise ApiError("Début du recueil : date illisible.") from e
        with st.edit_lock:
            if body.get("parametres"):
                try:
                    etude.write_params(db, body["parametres"])
                except (ValueError, TypeError) as e:
                    raise ApiError(f"Réglage refusé : {e}") from e
            etude.save_study(db, new)
        if any(k in new for k in ("fin", "seulement_fiche")):
            st.rewrite_later()
        st.share_later()
        return st.state()
    if route == "actualiser":
        st.refresh(body.get("mdp"), bool(body.get("complet")))
        return st.job.view()
    if route == "demonstration":
        st.demo()
        return st.job.view()
    if route == "annuler":
        if st.job:
            st.job.cancel = True
        return {"ok": True}
    if route == "parcourir":
        r = st.ask_path(body.get("type", "dossier"), body.get("depart", ""))
        return {"chemin": r, "chemins": [p for p in r.split("|") if p]}
    if route == "participants":
        return _register_view(st)
    if route == "participants/enregistrer":
        r = _save_register(st, body)
        if r.get("ok"):
            st.rewrite_outputs()
            st.share_later()
        return r
    if route == "participants/codes":
        return {"codes": _new_codes(st, max(1, min(200, int(body.get("nombre", 1)))))}
    if route == "exclusion":
        with st.edit_lock:
            set_exclusion(st.need(), body["participant"], body["source"], body.get("date", ""), body.get("motif"))
        st.rewrite_outputs()
        st.share_later()
        return {"ok": True}
    if route == "capteur/ajouter":
        st.pair(body)
        return st.job.view()
    if route == "capteur/fichiers":
        con = sqlite3.connect(st.need())
        try:
            return {"capteurs": capteurs.pairs(con)}
        finally:
            con.close()
    if route == "capteur/retirer":
        if st.job and st.job.running:
            raise ApiError("Une analyse est en cours. Attendez qu'elle se termine.")
        capteurs.remove(st.need(), body["participant"])
        st.rewrite_outputs()
        return {"ok": True}
    if route == "classes/grille":
        path = classes.write_grid(st.need(), body.get("journees") or [])
        try:
            open_path(path)
        except OSError:                       # aucun logiciel associé aux CSV : le chemin est affiché
            pass
        return {"chemin": str(path)}
    if route == "classes/apprendre":
        return classes.learn(st.need(), body["chemin"])
    if route == "validation/plage":
        with st.edit_lock:
            capteurs.set_cut(st.need(), body["participant"], body["date"], body["debut"], body["fin"], bool(body.get("retirer")))
        st.rewrite_later()
        st.share_later()
        return {"ok": True}
    if route == "qr":
        return _qr(body)
    if route == "ouvrir":
        if body.get("quoi") == "etude":        # dossier d'une étude de la liste, avant de l'ouvrir
            folder = Path(body.get("chemin", "")).parent
            if str(Path(body.get("chemin", ""))) not in {e["chemin"] for e in etude.known_studies()} or not folder.is_dir():
                raise ApiError("Dossier introuvable.")
            open_path(folder)
            return {"ok": True}
        db = st.need()
        target = {"excel": db.with_suffix(".xlsx"), "dossier": db.parent, "page": db.parent / "explorateur.html",
                  "bilans": db.parent / "rapports" / "index.html", "classes": db.parent / classes.FOLDER, "fiche": st.register_path()}.get(body.get("quoi", ""))
        if target is None or not target.exists():
            raise ApiError("Ce fichier n'existe pas encore : actualisez les données.")
        open_path(target)
        return {"ok": True}
    raise KeyError(route)


GET_ROUTES = {"etat", "donnees", "travail", "participants", "capteur/fichiers", "equipe", "etude/anciennes"}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "AcceleroAP"
    protocol_version = "HTTP/1.1"
    study: Study
    token: str
    port: int

    def log_message(self, *a):  # pas de journal des requêtes
        pass

    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8", extra: dict | None = None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        self._send(code, json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8"))

    def _local(self) -> bool:
        return self.headers.get("Host", "") in (f"127.0.0.1:{self.port}", f"localhost:{self.port}")

    def _authorized(self, given: str | None) -> bool:
        return self._local() and hmac.compare_digest(given or "", self.token)

    def do_GET(self):
        u = urlsplit(self.path)
        q = parse_qs(u.query)
        if not self._local():
            return self._send(403, b"")
        if u.path == "/":
            # la page est vide de données ; elle lit son jeton dans l'adresse, puis l'efface
            from .explorateur import render_page
            csp = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; "
                   "img-src data: blob:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
            return self._send(200, render_page(None).encode("utf-8"), "text/html; charset=utf-8",
                              {"Content-Security-Policy": csp})
        if u.path == "/presence":
            return self._presence(q.get("jeton", [""])[0])
        if not u.path.startswith("/api/"):
            return self._send(404, b"")
        if not self._authorized(self.headers.get("X-Jeton")):
            return self._json({"erreur": "Session expirée : relancez le logiciel."}, 403)
        route = u.path[5:]
        if route not in GET_ROUTES:
            return self._json({"erreur": "Adresse inconnue."}, 404)
        self._run(route, {})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            self.close_connection = True
            return self._json({"erreur": "Requête trop volumineuse."}, 413)
        raw = self.rfile.read(n)
        if not self._authorized(self.headers.get("X-Jeton")):
            return self._json({"erreur": "Session expirée : relancez le logiciel."}, 403)
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            return self._json({"erreur": "Requête illisible."}, 400)
        self._run(urlsplit(self.path).path.removeprefix("/api/"), body if isinstance(body, dict) else {})

    def _run(self, route: str, body: dict):
        try:
            self._json(handle(self.study, route, body))
        except (ApiError, capteurs.PairingError, classes.LearningError, equipe.TeamError) as e:
            self._json({"erreur": str(e)}, 422)
        except NextcloudError as e:
            if e.code == 401:
                self.study.password = ""
            self._json({"erreur": str(e)[:1].upper() + str(e)[1:] + "."}, 422)
        except KeyError as e:
            self._json({"erreur": f"Demande incomplète ou inconnue ({e})."}, 404)
        except PermissionError as e:
            self._json({"erreur": f"Écriture impossible : {Path(str(e.filename or '')).name or 'le fichier'} est ouvert ailleurs ou protégé."}, 422)
        except Exception as e:  # noqa: BLE001
            self._json({"erreur": f"{type(e).__name__} : {e}"}, 500)

    def _presence(self, token: str):
        """Flux ouvert tant que la fenêtre existe : sa fermeture arrête le logiciel."""
        if not self._authorized(token):
            return self._send(403, b"")
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.close_connection = True
        st = self.study
        with st.lock:
            st.clients += 1
        last, team = None, st.team            # l'état actuel est déjà dans « etat » : seuls les échanges suivants sont annoncés
        try:
            while True:
                if st.team != team:           # échange avec l'équipe terminé en arrière-plan
                    team = st.team
                    self.wfile.write(f"event: equipe\ndata: {json.dumps(team, ensure_ascii=False)}\n\n".encode("utf-8"))
                view = json.dumps(st.job.view(), ensure_ascii=False) if st.job else "null"
                if view != last:
                    self.wfile.write(f"data: {view}\n\n".encode("utf-8"))
                    last = view
                else:
                    self.wfile.write(b": .\n\n")
                self.wfile.flush()
                time.sleep(0.4)
        except OSError:
            pass
        finally:
            with st.lock:
                st.clients -= 1
                st.last_client = time.monotonic()


def make_server(study: Study | None = None) -> tuple[http.server.ThreadingHTTPServer, str, Study]:
    st = study or Study()
    token = secrets.token_urlsafe(24)
    cls = type("BoundHandler", (Handler,), {"study": st, "token": token})
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), cls)
    srv.daemon_threads = True
    cls.port = srv.server_address[1]
    return srv, token, st


# --------------------------------------------------------------------------- fenêtre
def _app_browser() -> str | None:
    """Navigateur capable d'ouvrir une page dans sa propre fenêtre, sans barre d'adresse."""
    if sys.platform.startswith("win"):
        roots = [os.environ.get(k, "") for k in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")]
        rel = [r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe"]
        for r in rel:
            for root in roots:
                if root and (Path(root) / r).exists():
                    return str(Path(root) / r)
        return None
    if sys.platform == "darwin":
        for p in ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                  "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"):
            if Path(p).exists():
                return p
        return None
    return next((p for p in map(shutil.which, ("google-chrome", "chromium", "chromium-browser", "microsoft-edge")) if p), None)


def open_window(url: str) -> subprocess.Popen | None:
    """Ouvre la fenêtre du logiciel ; renvoie son processus si elle a son propre navigateur."""
    exe = _app_browser()
    if exe:
        profile = etude.prefs_path().parent / "fenetre"
        try:
            profile.mkdir(parents=True, exist_ok=True)
            return subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={profile}", "--window-size=1440,900",
                              "--no-first-run", "--no-default-browser-check", "--disable-sync"],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass
    webbrowser.open(url)
    return None


def _tk_root():
    try:
        if sys.platform.startswith("win"):
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except (AttributeError, OSError):
                pass
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        return root
    except Exception:  # noqa: BLE001 — sans tkinter, on saisit les chemins à la main
        return None


def _dialog(root, kind: str, initial: str) -> str:
    from tkinter import filedialog
    root.attributes("-topmost", True)
    start = initial if initial and Path(initial).exists() else str(Path.home())
    if kind == "etude":
        r = filedialog.askopenfilename(parent=root, title="Ouvrir une étude", initialdir=start,
                                       filetypes=[("Étude AccéléroAP", "*.sqlite")])
    elif kind == "capteur":
        r = "|".join(filedialog.askopenfilenames(parent=root, title="Fichiers du capteur (Axivity ou ActiGraph)", initialdir=start,
                                                 filetypes=[("Capteurs", "*.cwa *.gt3x"), ("Tous les fichiers", "*.*")]))
    elif kind == "csv":
        r = filedialog.askopenfilename(parent=root, title="Grille d'annotation remplie", initialdir=start,
                                       filetypes=[("Tableau CSV", "*.csv *.txt")])
    elif kind == "fiche":
        r = filedialog.askopenfilename(parent=root, title="Fiche des participants", initialdir=start,
                                       filetypes=[("Tableau", "*.csv *.xlsx *.xls")])
    else:
        r = filedialog.askdirectory(parent=root, title="Choisir un dossier", initialdir=start)
    return r or ""


def run_app(window: bool = True, on_ready=None, first_wait_s: float = 90.0) -> int:
    """Lance le serveur et la fenêtre ; rend la main quand la fenêtre est fermée."""
    srv, token, st = make_server()
    threading.Thread(target=srv.serve_forever, daemon=True, name="serveur").start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/#jeton={token}"
    root = _tk_root()
    st.has_dialogs = root is not None
    if on_ready:
        on_ready(url, st)
    proc = open_window(url) if window else None
    began, seen = time.monotonic(), False
    try:
        while not st.force_stop:
            if st.clients:
                seen = True
            elif not (st.job and st.job.running):
                idle = time.monotonic() - (st.last_client if seen else began)
                if idle > (5.0 if seen else first_wait_s):
                    break
            try:
                kind, initial, box = st.dialogs.get(timeout=0.1)
            except queue.Empty:
                if root is not None:
                    root.update()
                continue
            try:
                box.put(_dialog(root, kind, initial))
            except Exception:  # noqa: BLE001
                box.put("")
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown()
        srv.server_close()
        if st.force_stop and proc is not None:      # contrôle automatique : on referme la fenêtre
            proc.terminate()
        if root is not None:
            root.destroy()
    return 0
