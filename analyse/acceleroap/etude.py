"""Réglages d'une étude, rangés à côté de sa base.

    <dossier de l'étude>/
        acceleroap_etude.sqlite   la base
        etude.json                titre, origine des données, période, préférences (jamais de mot de passe)
        parametres.toml           paramètres d'analyse (créé seulement si on les modifie)
        participants.csv          fiche des participants
        archives_recues/          copie locale des archives Nextcloud
        avant_remise_a_zero/      anciennes versions de l'étude, chacune ouvrable comme une étude
        .equipe.json              dernier état partagé avec les autres investigateurs (equipe.py)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import shutil
import sqlite3
from pathlib import Path

from .config import DEFAULT_PATH, load_config

DEFAULTS = {"titre": "", "source": "dossier", "dossier": "", "webdav": "", "utilisateur": "",
            "axivity_emplacement": "hanche", "participants": "", "config": "",
            "debut": "", "fin": "", "seulement_fiche": "",      # ce que l'étude retient du dépôt (recueil.py)
            "telephones": "",                                   # réglages des codes QR (JSON, sans mot de passe)
            "equipe": "", "equipe_id": "", "nom": ""}           # travail à plusieurs (equipe.py)
DB_NAME = "acceleroap_etude.sqlite"

# paramètres modifiables dans le logiciel : clé de l'écran → (section, clé, type)
PARAMS = {
    "port_min_h": ("jour_valide", "port_min_h", float),
    "periode_mode": ("periode", "mode", str),
    "periode_debut": ("periode", "debut", str),
    "periode_fin": ("periode", "fin", str),
    "jeu_enmo": ("intensite", "jeu_enmo", str),
    "classification_s": ("epoques", "classification_s", int),
    "bout_mvpa_min": ("bouts", "mvpa_min", int),
    "sed_long_min": ("bouts", "sed_long_min", int),
    "regle_pose": ("non_port", "regle_telephone_pose", bool),
}


# --------------------------------------------------------------------------- préférences du logiciel
def prefs_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "AcceleroAP" / "interface.json"


def load_prefs() -> dict:
    try:
        p = json.loads(prefs_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        p = {}
    recent = [r for r in p.get("recentes", []) if isinstance(r, str)]
    # réglages de la version 1 : on retrouve l'étude et ses réglages
    if not recent and p.get("base"):
        db = Path(p["base"])
        if db.exists():
            recent = [str(db)]
            if not study_file(db).exists():
                save_study(db, {k: p.get(k, "") for k in DEFAULTS if k in p})
    return {"recentes": recent}


def save_prefs(p: dict) -> None:
    try:
        prefs_path().parent.mkdir(parents=True, exist_ok=True)
        prefs_path().write_text(json.dumps({"recentes": p.get("recentes", [])[:60]}, indent=1, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def remember(db: str | Path) -> None:
    p = load_prefs()
    db = str(Path(db).resolve())
    p["recentes"] = [db] + [r for r in p["recentes"] if r != db]
    save_prefs(p)


def forget(db: str | Path) -> None:
    """Retire une étude de la liste ; ses fichiers ne sont pas touchés."""
    p = load_prefs()
    save_prefs({"recentes": [r for r in p["recentes"] if r != str(db)]})


def documents() -> Path:
    d = Path.home() / "Documents"
    return (d if d.exists() else Path.home()) / "AcceleroAP"


# --------------------------------------------------------------------------- réglages de l'étude
def study_file(db: str | Path) -> Path:
    return Path(db).parent / "etude.json"


def load_study(db: str | Path) -> dict:
    s = dict(DEFAULTS)
    try:
        got = json.loads(study_file(db).read_text(encoding="utf-8"))
        s.update({k: v for k, v in got.items() if k in DEFAULTS and isinstance(v, str)})
    except (OSError, ValueError):
        pass
    return s


def save_study(db: str | Path, s: dict) -> None:
    f = study_file(db)
    f.parent.mkdir(parents=True, exist_ok=True)
    keep = {**load_study(db), **{k: str(v or "").strip() for k, v in s.items() if k in DEFAULTS}}
    f.write_text(json.dumps(keep, indent=1, ensure_ascii=False), encoding="utf-8")


def study_title(db: str | Path) -> str:
    return load_study(db)["titre"]


def params_file(db: str | Path) -> Path:
    s = load_study(db)
    return Path(s["config"]) if s["config"] else Path(db).parent / "parametres.toml"


def study_config(db: str | Path) -> dict:
    s = load_study(db)
    f = params_file(db)
    cfg = load_config(f if f.exists() else None)
    if s["axivity_emplacement"] in ("hanche", "poignet"):
        cfg["axivity"]["emplacement"] = s["axivity_emplacement"]
    if s["participants"]:
        cfg["sorties"]["fichier_participants"] = s["participants"]
    for k in ("debut", "fin"):
        if s[k]:
            cfg["recueil"][k] = s[k]
    if s["seulement_fiche"]:
        from .fiche import load_register
        cfg["recueil"]["codes"] = sorted(set(load_register(register_path(db))["participant"]))
    return cfg


def register_path(db: str | Path) -> Path:
    s = load_study(db)
    return Path(s["participants"]) if s["participants"] else Path(db).parent / "participants.csv"


def read_params(db: str | Path) -> dict:
    cfg = study_config(db)
    return {k: cfg[sec][key] for k, (sec, key, _) in PARAMS.items()}


def write_params(db: str | Path, values: dict) -> None:
    """Modifie les valeurs dans le fichier de paramètres en gardant ses commentaires."""
    f = params_file(db)
    text = f.read_text(encoding="utf-8") if f.exists() else DEFAULT_PATH.read_text(encoding="utf-8")
    for name, v in values.items():
        if name not in PARAMS:
            continue
        sec, key, kind = PARAMS[name]
        v = kind(v)
        lit = ("true" if v else "false") if kind is bool else (json.dumps(v) if kind is str else repr(v))
        text = _set_toml(text, sec, key, lit)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(text, encoding="utf-8")
    try:
        load_config(tmp)                 # refuse d'enregistrer un réglage invalide
        tmp.replace(f)
    finally:
        tmp.unlink(missing_ok=True)


def _set_toml(text: str, section: str, key: str, literal: str) -> str:
    m = re.search(rf"(?m)^\[{re.escape(section)}\][^\n]*\n", text)
    if not m:
        return text.rstrip("\n") + f"\n\n[{section}]\n{key} = {literal}\n"
    end = re.search(r"(?m)^\[", text[m.end():])
    stop = m.end() + (end.start() if end else len(text) - m.end())
    body = text[m.end():stop]
    line = re.compile(rf'(?m)^{re.escape(key)}(\s*)=(\s*)("[^"\n]*"|[^\s#]+)')
    if line.search(body):
        body = line.sub(lambda x: f"{key}{x[1]}={x[2]}{literal}", body, count=1)
    else:
        body = f"{key} = {literal}\n" + body
    return text[:m.end()] + body + text[stop:]


# --------------------------------------------------------------------------- liste des études
SEUILS = {"hanche_hildebrand": "hanche, ActiGraph", "hanche_geneactiv_hildebrand": "hanche, GENEActiv", "poignet_hildebrand": "poignet"}


def depot_name(s: dict) -> str:
    """Nom du dossier où arrivent les archives, pour reconnaître le dépôt d'un coup d'œil."""
    from urllib.parse import unquote
    path = s["webdav"] if s["source"] == "nextcloud" else s["dossier"]
    return unquote(re.split(r"[\\/]", path.rstrip("\\/"))[-1]) if path else ""


def summary(db: str | Path) -> dict:
    """Ce qu'il faut pour choisir une étude : contenu, origine des données, réglages."""
    db = Path(db)
    out = {"chemin": str(db), "dossier": str(db.parent), "titre": study_title(db) or db.parent.name, "existe": db.exists()}
    if not out["existe"]:
        return out
    s = load_study(db)
    out.update(source=s["source"], depot=depot_name(s), debut=s["debut"], fin=s["fin"], seulement_fiche=bool(s["seulement_fiche"]),
               equipe=bool(s["equipe"]), participants=0, jours=0, dernier=None, maj=None)
    try:
        cfg = study_config(db)
        out["parametres"] = {k: cfg[sec][key] for k, (sec, key, _) in PARAMS.items()}
        out["seuils"] = SEUILS.get(cfg["intensite"]["jeu_enmo"], cfg["intensite"]["jeu_enmo"])
        from .recueil import window
        w = window(cfg)
        con = sqlite3.connect(f"{db.resolve().as_uri()}?mode=ro", uri=True, timeout=3)
        try:
            tables = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if "infos" in tables:
                out["maj"] = dict(con.execute("SELECT cle, valeur FROM infos")).get("derniere_mise_a_jour")
            if "jours" in tables:
                phone = " WHERE source='telephone'" if "source" in [r[1] for r in con.execute("PRAGMA table_info(jours)")] else ""
                days = [(p, d) for p, d in con.execute("SELECT participant, date FROM jours" + phone) if w.person(p) and w.day(d)]
                out.update(participants=len({p for p, _ in days}), jours=len(days), dernier=max((d for _, d in days), default=None))
        finally:
            con.close()
    except (OSError, ValueError, KeyError, sqlite3.Error) as e:
        out["erreur"] = str(e)
    return out


def known_studies() -> list[dict]:
    """Études déjà ouvertes, la dernière d'abord, puis celles trouvées dans le dossier conseillé."""
    paths = load_prefs()["recentes"]
    seen = {os.path.normcase(p) for p in paths}
    try:
        found = sorted(documents().glob(f"*/{DB_NAME}"))
    except OSError:
        found = []
    return [summary(p) for p in paths] + [summary(p) for p in found if os.path.normcase(str(p.resolve())) not in seen]


# --------------------------------------------------------------------------- remise à zéro
OLD = "avant_remise_a_zero"
_OUTPUTS = ("explorateur.html", "rapports", "archives_recues", "classes_apprises")


def reset_study(db: str | Path, debut: str, garder_fiche: bool = True, log=lambda *_: None) -> Path:
    """Repart d'une base vide, qui ignore tout ce qui a été mesuré avant `debut`.

    L'ancienne base, ses résultats et la copie de ses archives sont rangés dans un sous-dossier qui
    s'ouvre comme une étude. Renvoie sa base. Rien n'est supprimé du dépôt.
    """
    from .recueil import parse_moment
    db = Path(db)
    try:
        moment = parse_moment(debut)
    except ValueError as e:
        raise ValueError("Date de début illisible.") from e
    s = load_study(db)
    name = dt.datetime.now().strftime("%Y-%m-%d_%Hh%M")
    old = db.parent / OLD / name
    i = 2
    while old.exists():
        old = db.parent / OLD / f"{name}_{i}"
        i += 1
    old.mkdir(parents=True)
    old_db = old / DB_NAME
    # 1. l'ancienne étude est complète et relue avant de toucher à quoi que ce soit
    src, dst = sqlite3.connect(db), sqlite3.connect(old_db)
    try:
        src.backup(dst)
        count = "SELECT COUNT(*) FROM jours"
        has = src.execute("SELECT 1 FROM sqlite_master WHERE name='jours'").fetchone()
        if has and src.execute(count).fetchone() != dst.execute(count).fetchone():
            raise OSError("la copie de l'ancienne base est incomplète")
    finally:
        src.close()
        dst.close()
    params = params_file(db)
    if params.exists():
        shutil.copy2(params, old / "parametres.toml")
    reg = register_path(db)
    if reg.exists():
        shutil.copy2(reg, old / ("participants" + reg.suffix))
    xlsx = db.with_suffix(".xlsx")
    if xlsx.exists():
        shutil.copy2(xlsx, old_db.with_suffix(".xlsx"))
    # dossier choisi par l'utilisateur : il reste en place, l'ancienne étude n'en lira pas la suite
    cloud, today = s["source"] == "nextcloud", dt.date.today()
    save_study(old_db, {**s, "titre": f"{s['titre'] or db.parent.name} (avant remise à zéro du {today.strftime('%d/%m/%Y')})", "config": "",
                        "participants": str(old / f"participants{reg.suffix}") if s["participants"] and reg.exists() else "",
                        "source": "dossier", "dossier": str(old / "archives_recues") if cloud else s["dossier"], "webdav": "", "utilisateur": "",
                        "equipe": "", "equipe_id": "", "fin": s["fin"] if cloud else s["fin"] or today.isoformat()})
    # 2. la base repart vide ; vidée sur place, car Windows refuse de déplacer un fichier ouvert ailleurs
    con = sqlite3.connect(db, timeout=20, isolation_level=None)
    try:
        con.execute("BEGIN IMMEDIATE")
        for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
            con.execute(f'DROP TABLE "{t}"')
        from .base import _prepare
        _prepare(con, lambda *_: None)
        con.execute("COMMIT")
        con.execute("VACUUM")
    except sqlite3.Error as e:
        con.close()
        shutil.rmtree(old, ignore_errors=True)
        raise OSError(f"la base est utilisée par un autre programme ({e}). Rien n'a été changé") from e
    finally:
        con.close()
    save_study(db, {"debut": debut, "fin": ""})
    if not garder_fiche and reg.exists():
        if s["participants"]:
            save_study(db, {"participants": ""})        # une fiche rangée ailleurs n'est pas touchée
        else:
            reg.unlink()
    # 3. les anciens résultats suivent ; un fichier ouvert dans Excel reste, il sera réécrit
    for n in (*_OUTPUTS, xlsx.name):
        f = db.parent / n
        try:
            if n == xlsx.name:
                f.unlink(missing_ok=True)
            elif f.exists():
                shutil.move(str(f), str(old / n))
        except OSError as e:
            log(f"{n} n'a pas pu être rangé ({e}).")
    return old_db


def old_versions(db: str | Path) -> list[dict]:
    return [summary(p) for p in sorted((Path(db).parent / OLD).glob(f"*/{DB_NAME}"), reverse=True)]
