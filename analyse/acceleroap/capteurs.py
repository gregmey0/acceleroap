"""Capteurs de recherche ajoutés à un participant pour les comparer à son téléphone.

L'étude ne lit que les archives des téléphones. Un fichier de capteur (Axivity .cwa ou ActiGraph
.gt3x) est ajouté à la main, participant par participant, dans la page « Analyse comparative ».
Le participant entre alors dans l'étude « Validation du logiciel », qui réunit tous ceux qui ont
porté les deux appareils en même temps.

Seules les journées mesurées aussi par le téléphone sont analysées. Le fichier reste à sa place :
son chemin est noté dans la table `capteurs`, et il est relu si une nouvelle journée du téléphone
arrive ou si les réglages changent.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path

from . import __version__

EXTENSIONS = (".cwa", ".gt3x")
CALIBRATION_DAYS = 6          # jours supplémentaires lus pour étalonner le capteur sur la gravité


class PairingError(ValueError):
    """Appariement impossible : message à montrer tel quel."""


def _tz(cfg: dict) -> str:
    return (cfg.get("axivity") or {}).get("fuseau") or "Europe/Paris"


def peek_sensor(path: str | Path, tz: str, correction_s: float = 0) -> tuple[str, list[str]]:
    """(modèle, dates couvertes), sans lire tout le fichier."""
    path = Path(path)
    if path.suffix.lower() == ".gt3x":
        from .actigraph import peek_gt3x
        model, dates = peek_gt3x(path, tz, correction_s)
        return f"ActiGraph {model}".strip(), dates
    from .axivity import _blocks, _header_info, _valid, peek_cwa
    _, dates = peek_cwa(path, tz, correction_s)
    h, b = _blocks(path)
    ok = _valid(b[:64])
    info = _header_info(h, b[:64][ok][0] if ok.any() else b[0])
    return f"Axivity {info.modele} n°{info.device_id}", dates


def read_sensor(path: str | Path, code: str, tz: str, correction_s: float = 0):
    path = Path(path)
    if path.suffix.lower() == ".gt3x":
        from .actigraph import read_gt3x
        exp = read_gt3x(path, code, tz, correction_s)
    else:
        from .axivity import read_cwa
        exp = read_cwa(path, tz, correction_s)
    exp.meta["participant"] = code
    return exp


def pairs(con) -> list[dict]:
    """Fichiers de capteur ajoutés, un par ligne."""
    cols = [r[1] for r in con.execute("PRAGMA table_info(capteurs)")]
    out = []
    for row in con.execute("SELECT * FROM capteurs ORDER BY participant, ajoute_le, chemin"):
        d = dict(zip(cols, row))
        d["jours_fichier"] = [x for x in (d["jours_fichier"] or "").split("|") if x]
        d["jours_lus"] = [x for x in (d["jours_lus"] or "").split("|") if x]
        d["present"] = d["chemin"].startswith("simulation:") or Path(d["chemin"]).is_file()
        out.append(d)
    return out


def phone_days(con, pid: str) -> set[str]:
    return {r[0] for r in con.execute("SELECT DISTINCT date FROM jours WHERE participant=? AND source='telephone'", (pid,))}


def _fr(iso: str) -> str:
    return dt.date.fromisoformat(iso).strftime("%d/%m/%Y")


def compute(con, pid: str, cfg: dict, phash: str, log=print) -> list[str]:
    """(Re)calcule les journées de capteur d'un participant. Renvoie les dates analysées."""
    from .analyse import analyse_participant
    from .base import store_result
    from .lecture import merge_exports
    want, tz = phone_days(con, pid), _tz(cfg)
    exports, lost, read = [], set(), []
    for r in (x for x in pairs(con) if x["participant"] == pid and not x["chemin"].startswith("simulation:")):
        if not r["present"]:
            log(f"  {pid} : le fichier du capteur {r['nom']} est introuvable, ses journées déjà calculées sont conservées")
            lost |= set(r["jours_lus"])
            continue
        exp = read_sensor(r["chemin"], pid, tz, float(r["correction_s"] or 0))
        others = [d for d in sorted(exp.days) if d not in want][:CALIBRATION_DAYS]
        exp.calibration = {d: exp.days[d] for d in others}
        exp.days = {d: v for d, v in exp.days.items() if d in want}
        exp.meta["emplacement_capteur"] = r["emplacement"] or cfg["axivity"]["emplacement"]
        exports.append(exp)
        read.append((r["chemin"], sorted(exp.days)))
    if not exports:
        return []
    merged = merge_exports(exports)[(pid, "axivity")]
    for e in exports:
        merged.calibration.update(e.calibration)
    result = analyse_participant(merged, cfg, log=lambda *_: None)
    store_result(con, result, phash, dt.datetime.now().isoformat(timespec="seconds"), len(exports), lost)
    for chemin, dates in read:
        con.execute("UPDATE capteurs SET jours_lus=?, parametres=?, version_outil=? WHERE participant=? AND chemin=?",
                    ("|".join(dates), phash, __version__, pid, chemin))
    con.commit()
    return sorted(d["date"] for d in result.days)


def refresh(con, cfg: dict, phash: str, full: bool, log=print, step=lambda *_: None, stop=lambda: False) -> list[str]:
    """Après une mise à jour des téléphones : recalcule les capteurs dont les journées ont changé."""
    from .base import Cancelled
    todo = []
    rows = [r for r in pairs(con) if not r["chemin"].startswith("simulation:")]
    for pid in sorted({r["participant"] for r in rows}):
        want = phone_days(con, pid)
        for r in (x for x in rows if x["participant"] == pid):
            new = want & set(r["jours_fichier"]) - set(r["jours_lus"])
            if full or r["parametres"] != phash or new:
                todo.append(pid)
                break
    for i, pid in enumerate(todo):
        if stop():
            raise Cancelled
        step(i, len(todo), f"Capteur de {pid} : {i + 1} sur {len(todo)}")
        try:
            compute(con, pid, cfg, phash, log)
        except Exception as e:  # noqa: BLE001 — un fichier illisible n'arrête pas la mise à jour
            log(f"  {pid} : capteur non analysé ({e})")
    return todo


def add(db_path: str | Path, cfg: dict, pid: str, paths: list[str], emplacement: str = "", correction_s: float = 0,
        log=print, step=lambda *_: None, remplacer: bool = False) -> dict:
    """Apparie des fichiers de capteur à un participant et les analyse. `remplacer` : ces fichiers
    prennent la place de ceux déjà appariés, au lieu de s'y ajouter."""
    from .accord import paired_days, summary
    from .base import _params_hash, _prepare, read_tables, upgrade
    db_path = Path(db_path)
    files = [Path(p.strip().strip('"')) for p in paths if p and p.strip()]
    if not files:
        raise PairingError("Choisissez au moins un fichier de capteur (.cwa ou .gt3x).")
    tz = _tz(cfg)
    upgrade(db_path)
    con = sqlite3.connect(db_path)
    try:
        _prepare(con, log)
        want = phone_days(con, pid)
        if not want:
            raise PairingError(f"{pid} n'a aucune journée de téléphone dans cette étude.")
        rows, common, seen = [], set(), []
        for i, f in enumerate(files):
            step(i, len(files) + 1, f"Lecture de {f.name}")
            if f.suffix.lower() not in EXTENSIONS:
                raise PairingError(f"{f.name} : format non reconnu. Les fichiers acceptés sont les .cwa (Axivity) et les .gt3x (ActiGraph).")
            if not f.is_file():
                raise PairingError(f"Fichier introuvable : {f}")
            f = f.resolve()
            other = con.execute("SELECT participant FROM capteurs WHERE chemin=? AND participant<>?", (str(f), pid)).fetchone()
            if other:
                raise PairingError(f"{f.name} est déjà apparié à {other[0]}. Retirez-le d'abord de ce participant.")
            try:
                model, dates = peek_sensor(f, tz, correction_s)
            except (ValueError, OSError) as e:
                raise PairingError(str(e)) from e
            common |= want & set(dates)
            seen.append(f"{f.name} : du {_fr(dates[0])} au {_fr(dates[-1])}")
            rows.append((pid, str(f), f.name, model, emplacement if emplacement in ("hanche", "poignet") else "",
                         float(correction_s or 0), "|".join(dates), "", "", "", dt.datetime.now().isoformat(timespec="seconds")))
        if not common:
            days = ", ".join(_fr(d) for d in sorted(want)[:6]) + ("…" if len(want) > 6 else "")
            raise PairingError(f"Aucune journée commune avec le téléphone de {pid}, mesuré le {days}. "
                               f"{' ; '.join(seen)}. Vérifiez le participant, ou l'horloge du capteur.")
        if remplacer:
            con.execute("DELETE FROM capteurs WHERE participant=?", (pid,))
        con.executemany("INSERT OR REPLACE INTO capteurs VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
        step(len(files), len(files) + 1, f"Analyse du capteur de {pid}, sur {len(common)} journée(s)")
        infos = dict(con.execute("SELECT cle, valeur FROM infos"))
        try:
            dates = compute(con, pid, cfg, infos.get("parametres") or _params_hash(cfg), log)
        except Exception:
            con.rollback()                    # rien n'est noté si le fichier ne peut pas être analysé
            raise
        s = summary([d for d in paired_days(read_tables(con)["minutes"], cfg, pairs(con)) if d["participant"] == pid])
        log(f"{pid} : {len(dates)} journée(s) du capteur analysée(s), {s['minutes']} min portées en commun")
        return {"participant": pid, **s}
    finally:
        con.close()


def remove(db_path: str | Path, pid: str) -> None:
    """Retire les capteurs d'un participant. Les fichiers d'origine ne sont pas touchés."""
    from .base import DATA_TABLES, _table_exists
    con = sqlite3.connect(db_path)
    try:
        for t in DATA_TABLES + ("exclusions",):
            if _table_exists(con, t):
                con.execute(f'DELETE FROM "{t}" WHERE participant=? AND source=\'axivity\'', (pid,))
        con.execute("DELETE FROM capteurs WHERE participant=?", (pid,))
        con.execute("DELETE FROM retraits WHERE participant=?", (pid,))
        con.commit()
    finally:
        con.close()


def set_cut(db_path: str | Path, pid: str, date: str, start: int, end: int, on: bool) -> None:
    """Retire (ou rétablit) une plage de minutes des deux appareils dans la comparaison."""
    start, end = int(start), int(end)
    if not 0 <= start <= end < 2880:
        raise PairingError("Plage horaire incorrecte.")
    con = sqlite3.connect(db_path)
    try:
        if on:
            con.execute("INSERT OR REPLACE INTO retraits VALUES (?,?,?,?,?)",
                        (pid, date, start, end, dt.datetime.now().isoformat(timespec="seconds")))
        else:
            con.execute("DELETE FROM retraits WHERE participant=? AND date=? AND debut=? AND fin=?", (pid, date, start, end))
        con.commit()
    finally:
        con.close()


def dump(rows: list[dict]) -> list[dict]:
    """Version pour la page de résultats : sans les chemins complets de l'ordinateur."""
    keep = ("participant", "nom", "modele", "emplacement", "correction_s", "jours_fichier", "jours_lus", "present")
    return json.loads(json.dumps([{k: r[k] for k in keep} for r in rows], default=str))
