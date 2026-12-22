"""Réglages d'une étude, rangés à côté de sa base.

    <dossier de l'étude>/
        acceleroap_etude.sqlite   la base
        etude.json                titre, origine des données, préférences (jamais de mot de passe)
        parametres.toml           paramètres d'analyse (créé seulement si on les modifie)
        participants.csv          fiche des participants
        archives_recues/          copie locale des archives Nextcloud
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .config import DEFAULT_PATH, load_config

DEFAULTS = {"titre": "", "source": "dossier", "dossier": "", "webdav": "", "utilisateur": "",
            "axivity_emplacement": "hanche", "participants": "", "config": ""}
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
        prefs_path().write_text(json.dumps({"recentes": p.get("recentes", [])[:8]}, indent=1, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass


def remember(db: str | Path) -> None:
    p = load_prefs()
    db = str(Path(db).resolve())
    p["recentes"] = [db] + [r for r in p["recentes"] if r != db]
    save_prefs(p)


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
    return cfg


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
