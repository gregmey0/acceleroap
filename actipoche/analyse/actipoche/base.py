"""Base d'étude cumulée (SQLite), alimentée au fil des envois.

    python -m actipoche base <dossier_de_depot> --base etude.sqlite

* Le dossier de dépôt est le dossier Nextcloud synchronisé sur l'ordinateur, où
  l'appli envoie une archive par participant et par journée (ou tout dossier
  contenant des exports).
* Seuls les participants qui ont de nouvelles archives sont recalculés ; si les
  paramètres d'analyse changent, toute la base est recalculée.
* Clés uniques : (participant, date) pour les jours, (participant, t_ms) pour les
  minutes. Une journée renvoyée remplace la précédente : jamais de doublon. Si
  la même journée est présente dans plusieurs archives, leurs signaux sont
  fusionnés (échantillons dédoublonnés par horodatage).
* À chaque mise à jour : export Excel complet et rapports HTML à côté de la base.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

from . import __version__
from .analyse import MINUTE_COLUMNS, analyse_participant, participant_summary
from .lecture import find_exports, merge_exports, peek_export, read_export


# --------------------------------------------------------------------------- utilitaires
def _fingerprint(path: Path) -> str:
    h = hashlib.sha1()
    if path.is_file():
        with open(path, "rb") as fh:
            for block in iter(lambda: fh.read(1 << 20), b""):
                h.update(block)
    else:
        for p in sorted(path.rglob("*")):
            if p.is_file():
                st = p.stat()
                h.update(f"{p.relative_to(path)}|{st.st_size}|{int(st.st_mtime)}".encode())
    return h.hexdigest()


def _params_hash(cfg: dict) -> str:
    """Empreinte des seuls paramètres qui changent les résultats."""
    useful = {k: v for k, v in cfg.items() if k not in ("sorties", "nextcloud")}
    return hashlib.sha1(json.dumps(useful, sort_keys=True, default=str).encode()).hexdigest()[:12]


def _table_exists(con, table) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                       (table,)).fetchone() is not None


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in df.columns:
        if df[c].dtype == bool:
            df[c] = df[c].astype(int)
        elif str(df[c].dtype).startswith("datetime"):
            df[c] = df[c].astype(str)
    return df


def _upsert(con, table: str, df: pd.DataFrame, keys: list[str], participants: list[str]) -> None:
    """Remplace toutes les lignes des participants donnés par celles de df."""
    if not _table_exists(con, table):
        if df.empty:
            return
        con.execute(pd.io.sql.get_schema(_clean(df), table, keys=keys, con=con))
    else:
        existing = {r[1] for r in con.execute(f'PRAGMA table_info("{table}")')}
        for c in df.columns:
            if c not in existing:
                con.execute(f'ALTER TABLE "{table}" ADD COLUMN "{c}"')
    if participants:
        q = ",".join("?" * len(participants))
        con.execute(f'DELETE FROM "{table}" WHERE participant IN ({q})', participants)
    if not df.empty:
        _clean(df).to_sql(table, con, if_exists="append", index=False)


# --------------------------------------------------------------------------- mise à jour
def update_database(input_dir: str | Path, db_path: str | Path, cfg: dict,
                    full: bool = False, log=print) -> dict:
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    out_dir = db_path.parent
    con = sqlite3.connect(db_path)
    try:
        con.execute("CREATE TABLE IF NOT EXISTS infos (cle TEXT PRIMARY KEY, valeur TEXT)")
        con.execute("""CREATE TABLE IF NOT EXISTS fichiers (
            chemin TEXT PRIMARY KEY, empreinte TEXT, participants TEXT, dates TEXT, vu_le TEXT)""")
        con.execute("CREATE TABLE IF NOT EXISTS exclusions (participant TEXT PRIMARY KEY)")
        excluded = {r[0] for r in con.execute("SELECT participant FROM exclusions")}
        if con.execute("SELECT 1 FROM infos WHERE cle='reconstruire'").fetchone():
            full = True
        stored_hash = con.execute("SELECT valeur FROM infos WHERE cle='parametres'").fetchone()
        phash = _params_hash(cfg)
        if stored_hash and stored_hash[0] != phash and not full:
            log("Les paramètres d'analyse ont changé : toute la base est recalculée.")
            full = True
        stored_version = con.execute("SELECT valeur FROM infos WHERE cle='version_outil'").fetchone()
        # recalcul complet si la version mineure change (nouvelles variables), pas pour un correctif
        if stored_version and stored_version[0].split(".")[:2] != __version__.split(".")[:2] and not full:
            log(f"Nouvelle version de l'outil ({stored_version[0]} → {__version__}) : toute la base "
                "est recalculée pour ajouter les nouvelles variables.")
            full = True

        known = {r[0]: (r[1], r[2]) for r in con.execute("SELECT chemin, empreinte, participants FROM fichiers")}
        paths = find_exports(input_dir)
        now = dt.datetime.now().isoformat(timespec="seconds")
        file_part: dict[str, list[str]] = {}
        touched: set[str] = set()
        new_rows = []
        for p in paths:
            key = str(p.resolve())
            fp = _fingerprint(p)
            if not full and key in known and known[key][0] == fp:
                file_part[key] = [x for x in known[key][1].split("|") if x and x not in excluded]
                continue
            try:
                info = peek_export(p)
            except Exception as e:  # archive illisible (envoi interrompu…)
                log(f"  archive ignorée ({p.name}) : {e}")
                continue
            info = [(pid, ds) for pid, ds in info if pid not in excluded]
            if not info:
                continue
            parts = [pid for pid, _ in info]
            dates = sorted({d for _, ds in info for d in ds})
            file_part[key] = parts
            touched.update(parts)
            new_rows.append((key, fp, "|".join(parts), "|".join(dates), now))
        # archives disparues du dossier : on les oublie, leurs participants sont recalculés
        gone = [k for k in known if k not in file_part]
        for k in gone:
            touched.update(x for x in known[k][1].split("|") if x)
        all_parts = {pid for parts in file_part.values() for pid in parts}
        if full:
            touched = set(all_parts) | touched
        if not touched:
            log("Aucune nouvelle archive : la base est à jour.")
            _export(con, out_dir, db_path, cfg, [], log, depot=input_dir)
            return {"participants_mis_a_jour": []}
        log(f"{len(new_rows)} archive(s) nouvelle(s) ou modifiée(s) ; "
            f"{len(touched)} participant(s) à (re)calculer")

        results = []
        for pid in sorted(touched):
            files = [Path(k) for k, parts in file_part.items() if pid in parts]
            if not files:  # plus aucune archive : on retire le participant
                for t in ("jours", "profil_horaire", "minutes", "qualite"):
                    if _table_exists(con, t):
                        con.execute(f'DELETE FROM "{t}" WHERE participant=?', (pid,))
                log(f"  {pid} : plus d'archive, retiré de la base")
                continue
            exports = []
            for f in files:
                exports.extend(e for e in read_export(f) if e.participant == pid)
            merged = merge_exports(exports)
            if pid not in merged:
                continue
            r = analyse_participant(merged[pid], cfg, log=lambda m: log(m))
            results.append(r)
            stamp = {"analyse_le": now, "version_outil": __version__, "parametres": phash}
            days = pd.DataFrame(r.days)
            for k, v in stamp.items():
                days[k] = v
            _upsert(con, "jours", days, ["participant", "date"], [pid])
            hp = pd.concat(r.hourly, ignore_index=True) if r.hourly else pd.DataFrame()
            _upsert(con, "profil_horaire", hp, ["participant", "date", "heure"], [pid])
            mins = []
            for date, m in r.minutes.items():
                cols = ["t_ms"] + [c for c in MINUTE_COLUMNS if c in m.columns]
                mm = m.loc[m["has_data"] | (m["pas"] > 0), cols].copy()
                mm["t_local"] = mm["t_local"].dt.strftime("%Y-%m-%d %H:%M")
                mm.insert(0, "date", date)
                mm.insert(0, "participant", pid)
                mins.append(mm.rename(columns={"t_local": "minute"}))
            _upsert(con, "minutes", pd.concat(mins, ignore_index=True) if mins else pd.DataFrame(),
                    ["participant", "t_ms"], [pid])
            cal = r.calibration
            q = pd.DataFrame([{
                "participant": pid,
                "telephone": f"{r.meta.get('fabricant', '')} {r.meta.get('modele', '')}".strip(),
                "emplacement": r.meta.get("emplacement_telephone", ""),
                "calibration_appliquee": int(bool(cal and cal.applied)),
                "erreur_calibration_mg": None if cal is None or math.isnan(cal.error_after_mg if cal.applied else cal.error_before_mg)
                else round(cal.error_after_mg if cal.applied else cal.error_before_mg, 2),
                "bruit_capteur_mg": None if math.isnan(r.noise_floor_mg) else round(r.noise_floor_mg, 2),
                "nb_archives": len(files),
                "messages": " ; ".join(r.messages),
                "analyse_le": now,
            }])
            _upsert(con, "qualite", q, ["participant"], [pid])

        con.executemany("INSERT OR REPLACE INTO fichiers VALUES (?,?,?,?,?)", new_rows)
        if gone:
            con.executemany("DELETE FROM fichiers WHERE chemin=?", [(k,) for k in gone])
        con.execute("INSERT OR REPLACE INTO infos VALUES ('parametres', ?)", (phash,))
        con.execute("INSERT OR REPLACE INTO infos VALUES ('parametres_json', ?)",
                    (json.dumps(cfg, ensure_ascii=False, default=str),))
        con.execute("INSERT OR REPLACE INTO infos VALUES ('version_outil', ?)", (__version__,))
        con.execute("INSERT OR REPLACE INTO infos VALUES ('derniere_mise_a_jour', ?)", (now,))
        con.execute("DELETE FROM infos WHERE cle='reconstruire'")
        con.commit()
        _export(con, out_dir, db_path, cfg, results, log, depot=input_dir)
        return {"participants_mis_a_jour": [r.participant for r in results]}
    finally:
        con.close()


def _export(con, out_dir: Path, db_path: Path, cfg: dict, results, log, depot=None) -> None:
    """Excel complet de la base + rapports HTML des participants recalculés."""
    if not _table_exists(con, "jours"):
        return
    days = pd.read_sql("SELECT * FROM jours ORDER BY participant, date", con)
    if days.empty:
        log("Aucun participant actif à exporter.")
        return
    if "jour_valide" in days:
        days["jour_valide"] = days["jour_valide"].astype(bool)
    part = participant_summary(days.drop(columns=["analyse_le", "version_outil", "parametres"],
                                         errors="ignore"))
    hourly = pd.read_sql("SELECT * FROM profil_horaire ORDER BY participant, date, heure", con) \
        if _table_exists(con, "profil_horaire") else pd.DataFrame()
    qual = pd.read_sql("SELECT * FROM qualite ORDER BY participant", con) \
        if _table_exists(con, "qualite") else pd.DataFrame()
    files = pd.read_sql("SELECT * FROM fichiers ORDER BY vu_le", con)
    if cfg["sorties"]["excel"]:
        from .dictionnaire import dictionary_frame
        xlsx = db_path.with_suffix(".xlsx")
        try:
            with pd.ExcelWriter(xlsx) as xw:
                days.to_excel(xw, sheet_name="jours", index=False)
                part.to_excel(xw, sheet_name="participants", index=False)
                hourly.to_excel(xw, sheet_name="profil_horaire", index=False)
                qual.to_excel(xw, sheet_name="qualite", index=False)
                files.to_excel(xw, sheet_name="archives_recues", index=False)
                dictionary_frame(cfg).to_excel(xw, sheet_name="dictionnaire", index=False)
            log(f"Excel de la base : {xlsx}")
        except PermissionError:
            log(f"Excel non mis à jour : {xlsx.name} est ouvert dans un autre logiciel.")
    try:
        from .explorateur import find_participants_file, read_participants, write_explorer
        info = read_participants(cfg["sorties"].get("fichier_participants") or find_participants_file(out_dir, depot))
        mins = pd.read_sql("SELECT * FROM minutes", con) if _table_exists(con, "minutes") else None
        write_explorer(days, hourly, out_dir / "explorateur.html", cfg, info, minutes=mins)
        log(f"Explorateur des données : {out_dir / 'explorateur.html'}"
            + (" (avec le fichier des participants)" if info is not None else ""))
    except Exception as e:  # noqa: BLE001 — l'explorateur ne doit jamais bloquer la mise à jour
        log(f"Explorateur non créé : {e}")
    if cfg["sorties"]["rapport_html"]:
        from .rapport import write_index, write_participant_report
        rdir = out_dir / "rapports"
        for r in results:
            write_participant_report(r, rdir, cfg)
        counts = days.groupby("participant").agg(
            jours=("date", "size"), valides=("jour_valide", "sum")).reset_index()
        write_index(rdir, counts.itertuples(index=False))
    log(f"Base à jour : {db_path} ({days['participant'].nunique()} participant(s), "
        f"{len(days)} jour(s))")

