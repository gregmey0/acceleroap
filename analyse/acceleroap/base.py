"""Base d'étude cumulée (SQLite), alimentée au fil des envois.

    python -m acceleroap base <dossier_de_depot> --base etude.sqlite

* Le dossier de dépôt est le dossier où arrivent les archives (copie Nextcloud ou dossier
  quelconque contenant des exports).
* Seuls les participants qui ont de nouvelles archives sont recalculés ; si les paramètres
  d'analyse changent, tout ce qui peut l'être est recalculé.
* Clés uniques : (participant, source, date) pour les jours, (participant, source, t_ms) pour
  les minutes. `source` vaut « telephone » ou « axivity » : les deux mesures d'une même
  personne ne sont jamais mélangées. Une journée renvoyée remplace la précédente.
* La base ne perd jamais une journée toute seule. Si une archive n'est plus dans le dossier
  (archive rangée ailleurs, mauvais dossier choisi), ses journées restent dans la base et
  l'archive est notée « absente ». Pour écarter des données, on les exclut (avec un motif) ;
  l'exclusion est tracée et réversible.
* À chaque mise à jour : export Excel complet, page de résultats et bilans individuels.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import shutil
import sqlite3
from pathlib import Path

import pandas as pd

from . import __version__
from .analyse import MINUTE_COLUMNS, analyse_participant, participant_summary
from .capteurs import EXTENSIONS, pairs
from .capteurs import refresh as refresh_sensors
from .lecture import find_exports, merge_exports, peek_export, read_export
from .recueil import trim, window

SCHEMA = 3
DATA_TABLES = ("jours", "profil_horaire", "minutes", "qualite")
_STAMP = ["analyse_le", "version_outil", "parametres"]


class Cancelled(Exception):
    """Mise à jour interrompue par l'utilisateur : ce qui est déjà calculé est gardé."""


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
    useful = {k: v for k, v in cfg.items() if k not in ("sorties", "nextcloud", "recueil")}
    if (cfg.get("recueil") or {}).get("debut"):       # la fin et les participants ne changent aucun calcul
        useful["debut"] = cfg["recueil"]["debut"]
    return hashlib.sha1(json.dumps(useful, sort_keys=True, default=str).encode()).hexdigest()[:12]


def _table_exists(con, table) -> bool:
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                       (table,)).fetchone() is not None


def _columns(con, table) -> list[str]:
    return [r[1] for r in con.execute(f'PRAGMA table_info("{table}")')]


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in df.columns:
        if df[c].dtype == bool:
            df[c] = df[c].astype(int)
        elif str(df[c].dtype).startswith("datetime"):
            df[c] = df[c].astype(str)
    return df


KEYS = {"jours": ["participant", "source", "date"], "profil_horaire": ["participant", "source", "date", "heure"],
        "minutes": ["participant", "source", "t_ms"], "qualite": ["participant", "source"]}


def _store(con, table: str, df: pd.DataFrame, pid: str, source: str, keep_dates: set[str] = frozenset()) -> None:
    """Remplace les lignes de ce participant et de cette source par celles de df, sauf les
    dates de `keep_dates`, laissées telles quelles."""
    if keep_dates and "date" in df:
        df = df[~df["date"].isin(keep_dates)]
    if not _table_exists(con, table):
        if df.empty:
            return
        con.execute(pd.io.sql.get_schema(_clean(df), table, keys=KEYS[table], con=con))
    else:
        existing = set(_columns(con, table))
        for c in df.columns:
            if c not in existing:
                con.execute(f'ALTER TABLE "{table}" ADD COLUMN "{c}"')
    where, args = "participant=? AND source=?", [pid, source]
    if keep_dates and table != "qualite":
        where += f" AND date NOT IN ({','.join('?' * len(keep_dates))})"
        args += sorted(keep_dates)
    con.execute(f'DELETE FROM "{table}" WHERE {where}', args)
    if not df.empty:
        _clean(df).to_sql(table, con, if_exists="append", index=False)


# --------------------------------------------------------------------------- schéma
def _prepare(con, log) -> bool:
    """Crée ou met à niveau le schéma. Renvoie True si la base venait de la version 1."""
    con.execute("CREATE TABLE IF NOT EXISTS infos (cle TEXT PRIMARY KEY, valeur TEXT)")
    migrated = False
    if _table_exists(con, "jours") and "source" not in _columns(con, "jours"):
        log("Base d'une version précédente : mise à niveau (téléphone et Axivity séparés).")
        jours = pd.read_sql("SELECT * FROM jours", con)
        app = jours["appareil"].fillna("") if "appareil" in jours else pd.Series("", index=jours.index)
        ax = set(jours.loc[app.str.startswith("Axivity"), "participant"].astype(str))
        for t in DATA_TABLES:
            if not _table_exists(con, t):
                continue
            df = pd.read_sql(f'SELECT * FROM "{t}"', con)
            con.execute(f'DROP TABLE "{t}"')
            df.insert(1, "source", ["axivity" if str(p) in ax else "telephone" for p in df["participant"]])
            con.execute(pd.io.sql.get_schema(df, t, keys=KEYS[t], con=con))
            df.to_sql(t, con, if_exists="append", index=False)
        migrated = True
        con.execute("INSERT OR REPLACE INTO infos VALUES ('a_recalculer', '1')")
    con.execute("""CREATE TABLE IF NOT EXISTS fichiers (
        chemin TEXT PRIMARY KEY, empreinte TEXT, participants TEXT, dates TEXT, vu_le TEXT)""")
    have = _columns(con, "fichiers")
    if "sources" not in have:
        # version 1 : la source n'était pas notée. Elle se déduit du type de fichier ; l'empreinte est
        # vidée pour que l'archive soit relue. La ligne reste : si l'archive n'est plus dans le dossier,
        # ses journées seront conservées.
        con.execute("ALTER TABLE fichiers ADD COLUMN sources TEXT")
        for chemin, parts in con.execute("SELECT chemin, participants FROM fichiers").fetchall():
            src = "axivity" if str(chemin).lower().endswith(".cwa") else "telephone"
            con.execute("UPDATE fichiers SET empreinte='', sources=? WHERE chemin=?",
                        ("|".join(src for _ in _split(parts)), chemin))
    if "absente" not in have:
        con.execute("ALTER TABLE fichiers ADD COLUMN absente INTEGER DEFAULT 0")
    con.execute("""CREATE TABLE IF NOT EXISTS exclusions (
        participant TEXT, source TEXT, date TEXT, motif TEXT, le TEXT,
        PRIMARY KEY (participant, source, date))""")
    if not _table_exists(con, "capteurs"):
        con.execute("""CREATE TABLE capteurs (
            participant TEXT, chemin TEXT, nom TEXT, modele TEXT, emplacement TEXT, correction_s REAL,
            jours_fichier TEXT, jours_lus TEXT, parametres TEXT, version_outil TEXT, ajoute_le TEXT,
            PRIMARY KEY (participant, chemin))""")
        _convert_sensors(con, log)
    con.execute("""CREATE TABLE IF NOT EXISTS retraits (
        participant TEXT, date TEXT, debut INTEGER, fin INTEGER, le TEXT,
        PRIMARY KEY (participant, date, debut, fin))""")
    con.execute("INSERT OR REPLACE INTO infos VALUES ('schema', ?)", (str(SCHEMA),))
    return migrated


def _convert_sensors(con, log) -> None:
    """Jusqu'à la version 2.0, les .cwa du dossier des archives étaient analysés avec les téléphones.
    Ceux d'un participant qui a aussi un téléphone deviennent des appariements ; les autres ne sont
    plus montrés (l'étude ne porte que sur les téléphones), mais restent dans la base."""
    phones = {r[0] for r in con.execute("SELECT DISTINCT participant FROM jours WHERE source='telephone'")} \
        if _table_exists(con, "jours") else set()
    rows = con.execute("SELECT chemin, participants, sources, dates FROM fichiers").fetchall()
    for _, parts, sources, _d in rows:
        phones |= {p for p, s in _split_keys(parts, sources) if s == "telephone"}
    for chemin, parts, sources, dates in rows:
        if not str(chemin).lower().endswith(".cwa"):
            continue
        for pid, _s in _split_keys(parts, sources):
            if pid in phones:
                con.execute("INSERT OR REPLACE INTO capteurs VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (pid, chemin, Path(chemin.replace("\\", "/")).name, "Axivity", "", 0.0, dates or "", dates or "", "",
                             "", dt.datetime.now().isoformat(timespec="seconds")))
                log(f"  {pid} : le capteur {Path(chemin).name} est apparié à son téléphone")
        con.execute("DELETE FROM fichiers WHERE chemin=?", (chemin,))


def upgrade(db_path: str | Path, log=lambda *_: None) -> Path | None:
    """Met à niveau une base de la version 1, si c'en est une. Renvoie la copie de l'ancienne base.

    Le travail se fait sur un double, recopié à la fin : une interruption laisse la base intacte.
    """
    db_path = Path(db_path)
    if not db_path.exists():
        return None
    con = sqlite3.connect(db_path)
    try:
        if not _table_exists(con, "jours") or "source" in _columns(con, "jours"):
            if _table_exists(con, "fichiers") and not _table_exists(con, "capteurs"):
                _prepare(con, log)            # version 2.0 : seules des tables sont ajoutées
                con.commit()
            return None
    finally:
        con.close()
    backup = db_path.with_name(db_path.name + ".sauvegarde-v1")
    double = db_path.with_name(db_path.name + ".mise-a-niveau")
    try:
        shutil.copy2(db_path, double)
        con = sqlite3.connect(double)
        try:
            _prepare(con, log)
            con.commit()
        finally:
            con.close()
        if not backup.exists():
            shutil.copy2(db_path, backup)
        # Copie en une seule transaction, plutôt qu'un remplacement de fichier : Windows le refuse
        # dès qu'un autre programme (synchronisation, antivirus) a la base ouverte.
        src, dst = sqlite3.connect(double), sqlite3.connect(db_path, timeout=20)
        try:
            src.backup(dst)
        finally:
            src.close()
            dst.close()
    finally:
        try:
            double.unlink(missing_ok=True)
        except OSError:                       # encore lu par un autre programme : sans conséquence
            pass
    return backup


# --------------------------------------------------------------------------- mise à jour
def update_database(input_dir: str | Path, db_path: str | Path, cfg: dict, full: bool = False, log=print,
                    progress=None, cancelled=None) -> dict:
    """`progress(fait, total, texte)` suit l'avancement ; `cancelled()` renvoie True pour arrêter."""
    step = progress or (lambda *a: None)
    stop = cancelled or (lambda: False)
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    out_dir = db_path.parent
    upgrade(db_path, log)
    con = sqlite3.connect(db_path)
    try:
        _prepare(con, log)
        infos = dict(con.execute("SELECT cle, valeur FROM infos"))
        full = full or infos.get("a_recalculer") == "1"
        phash = _params_hash(cfg)
        if infos.get("parametres", phash) != phash and not full:
            log("Les paramètres d'analyse ont changé : la base est recalculée.")
            full = True
        # recalcul complet si la version mineure change (nouvelles variables), pas pour un correctif
        old_v = infos.get("version_outil")
        if old_v and old_v.split(".")[:2] != __version__.split(".")[:2] and not full:
            log(f"Nouvelle version de l'outil ({old_v} → {__version__}) : la base est recalculée "
                "pour ajouter les nouvelles variables.")
            full = True

        known = {r[0]: {"fp": r[1], "keys": _split_keys(r[2], r[3]), "dates": _split(r[4]), "absente": bool(r[5])}
                 for r in con.execute("SELECT chemin, empreinte, participants, sources, dates, absente FROM fichiers")}
        by_fp = {v["fp"]: k for k, v in known.items()}
        paths = find_exports(input_dir, capteurs=False)
        others = [p.name for p in Path(input_dir).rglob("*") if p.suffix.lower() in EXTENSIONS] if Path(input_dir).is_dir() else []
        if others:
            log(f"{len(others)} fichier(s) de capteur laissé(s) de côté : l'étude lit les téléphones. "
                "Pour comparer un participant, ajoutez son fichier dans la page « Analyse comparative ».")
        now = dt.datetime.now().isoformat(timespec="seconds")
        win, sign, n_out = window(cfg), json.dumps(cfg.get("recueil") or {}, sort_keys=True), 0
        moved_window = infos.get("recueil", "") != sign
        present: dict[str, dict] = {}
        touched: set[tuple[str, str]] = set()
        pending: dict[str, tuple] = {}
        n_new = 0
        for i, p in enumerate(paths):
            if stop():
                raise Cancelled
            step(i, len(paths), f"Lecture des archives ({i + 1} sur {len(paths)})")
            key = str(p.resolve())
            fp = _fingerprint(p)
            old = key if known.get(key, {}).get("fp") == fp else by_fp.get(fp)
            if old == key and moved_window:
                old = None                     # période ou participants changés : l'archive est reconsidérée
            if old is not None and (old == key or not Path(old).exists()):
                # déjà analysée (éventuellement déplacée depuis) : rien à recalculer
                e = known[old]
                present[key] = e
                if old != key or e["absente"]:
                    con.execute("DELETE FROM fichiers WHERE chemin IN (?, ?)", (old, key))
                    con.execute("INSERT INTO fichiers (chemin, empreinte, participants, sources, dates, vu_le, absente) "
                                "VALUES (?,?,?,?,?,?,0)", (key, fp, *_join_keys(e["keys"]), "|".join(e["dates"]), now))
                    known.pop(old)
                    known[key] = {**e, "absente": False}
                continue
            try:
                info = peek_export(p, cfg)
            except Exception as e:  # archive illisible (envoi interrompu…)
                log(f"  Fichier ignoré ({p.name}) : {e}")
                continue
            info = [(pid, src, [d for d in ds if win.day(d)]) for pid, src, ds in info if win.person(pid)]
            keys = [(pid, src) for pid, src, ds in info if ds]
            if not keys:                       # hors de l'étude : ni calculée, ni oubliée
                n_out += 1
                if key in known:
                    present[key] = known[key]
                continue
            dates = sorted({d for *_, ds in info for d in ds})
            if key in known and known[key]["fp"] == fp and set(keys) <= set(known[key]["keys"]) and set(dates) <= set(known[key]["dates"]):
                present[key] = known[key]      # déjà analysée en entier
                continue
            present[key] = {"fp": fp, "keys": keys, "dates": dates, "absente": False}
            touched.update(keys)
            n_new += 1
            pending[key] = (key, fp, *_join_keys(keys), "|".join(dates), now)

        if n_out:
            log(f"{n_out} archive(s) hors de l'étude ({_window_text(win)}) : laissée(s) de côté.")
        # archives qui ne sont plus dans le dossier : leurs journées restent dans la base
        gone = {k: v for k, v in known.items() if k not in present}
        if gone:
            con.executemany("UPDATE fichiers SET absente=1 WHERE chemin=?", [(k,) for k in gone])
            n_part = len({pid for v in gone.values() for pid, _ in v["keys"]})
            log(f"{len(gone)} archive(s) déjà analysée(s) ne sont plus dans ce dossier ({n_part} participant(s)). "
                "Leurs journées sont conservées dans la base.")
        if full:
            touched |= {k for v in present.values() for k in v["keys"]}
        con.commit()

        updated, failed = [], []
        if not touched:
            log("Aucune nouvelle archive : la base est à jour.")
        else:
            log(f"{n_new} archive(s) nouvelle(s) ou modifiée(s) ; {len({p for p, _ in touched})} participant(s) à calculer")
        order = sorted(touched)
        done: set[tuple[str, str]] = set()
        for i, (pid, src) in enumerate(order):
            if stop():
                raise Cancelled
            step(i, len(order), f"Analyse de {pid}" + (" (Axivity)" if src == "axivity" else "") + f" : {i + 1} sur {len(order)}")
            try:
                _compute(con, pid, src, present, gone, cfg, phash, now, log)
                updated.append(pid)
            except Cancelled:
                raise
            except Exception as e:  # noqa: BLE001 — un participant en erreur n'arrête pas les autres
                failed.append(pid)
                log(f"  {pid} : analyse impossible ({type(e).__name__} : {e})")
                continue
            done.add((pid, src))
            for key in [k for k, row in pending.items() if set(present[k]["keys"]) <= done]:
                con.execute("INSERT OR REPLACE INTO fichiers (chemin, empreinte, participants, sources, dates, vu_le, absente) "
                            "VALUES (?,?,?,?,?,?,0)", pending.pop(key))
            con.commit()

        refresh_sensors(con, cfg, phash, full, log, step, stop)
        if not failed:
            for k, v in (("parametres", phash), ("version_outil", __version__),
                         ("parametres_json", json.dumps(cfg, ensure_ascii=False, default=str)), ("recueil", sign)):
                con.execute("INSERT OR REPLACE INTO infos VALUES (?, ?)", (k, v))
            con.execute("DELETE FROM infos WHERE cle='a_recalculer'")
        con.execute("INSERT OR REPLACE INTO infos VALUES ('derniere_mise_a_jour', ?)", (now,))
        con.commit()
        step(1, 1, "Écriture des résultats")
        export_results(con, out_dir, db_path, cfg, log, depot=input_dir)
        return {"participants_mis_a_jour": sorted(set(updated)), "en_erreur": failed, "archives_absentes": len(gone)}
    finally:
        con.close()


def _window_text(w) -> str:
    def fr(d):
        return dt.date.fromisoformat(d).strftime("%d/%m/%Y")
    out = [f"mesures à partir du {fr(w.start)}"] if w.start else []
    out += [f"jusqu'au {fr(w.end)}"] if w.end else []
    return ", ".join(out + (["participants de la fiche seulement"] if w.codes is not None else []))


def _split(s) -> list[str]:
    return [x for x in (s or "").split("|") if x]


def _split_keys(parts, sources) -> list[tuple[str, str]]:
    ps, ss = _split(parts), _split(sources)
    return [(p, ss[i] if i < len(ss) else "telephone") for i, p in enumerate(ps)]


def _join_keys(keys) -> tuple[str, str]:
    return "|".join(p for p, _ in keys), "|".join(s for _, s in keys)


def _compute(con, pid: str, src: str, present: dict, gone: dict, cfg: dict, phash: str, now: str, log) -> None:
    """Recalcule un participant à partir de ses archives présentes et range le résultat."""
    start = window(cfg).start                  # un changement de début recalcule tout : inutile de relire avant
    files = [Path(k) for k, v in present.items() if (pid, src) in v["keys"]
             and (not start or not v["dates"] or max(v["dates"]) >= start)]
    exports = []
    for f in files:
        exports.extend(e for e in read_export(f, cfg) if e.participant == pid and e.source == src)
    merged = merge_exports(exports)
    if (pid, src) not in merged:
        return
    trim(merged[(pid, src)], window(cfg))
    if not merged[(pid, src)].days:
        return
    r = analyse_participant(merged[(pid, src)], cfg, log=log)
    days = pd.DataFrame(r.days)
    # journées venant d'archives absentes du dossier : gardées, sauf si le nouveau calcul en
    # contient au moins autant
    absent = {d for v in gone.values() if (pid, src) in v["keys"] for d in v["dates"]}
    keep: set[str] = set()
    if absent and _table_exists(con, "jours"):
        new = dict(zip(days["date"], days["duree_enregistree_min"])) if not days.empty else {}
        for date, rec in con.execute("SELECT date, duree_enregistree_min FROM jours WHERE participant=? AND source=?",
                                     (pid, src)):
            if date in absent and new.get(date, -1) < (rec or 0):
                keep.add(date)
        if keep:
            log(f"  {pid} : {len(keep)} journée(s) conservée(s), leur archive n'est plus dans le dossier")
    store_result(con, r, phash, now, len(files), keep)


def store_result(con, r, phash: str, now: str, n_files: int, keep: set[str] = frozenset()) -> None:
    """Range dans la base le résultat d'analyse d'un participant (un appareil)."""
    pid, src = r.participant, r.source
    days = pd.DataFrame(r.days)
    for k, v in zip(_STAMP, (now, __version__, phash)):
        days[k] = v
    _store(con, "jours", days, pid, src, keep)
    hp = pd.concat(r.hourly, ignore_index=True) if r.hourly else pd.DataFrame()
    _store(con, "profil_horaire", hp, pid, src, keep)
    mins = []
    for date, m in r.minutes.items():
        cols = ["t_ms"] + [c for c in MINUTE_COLUMNS if c in m.columns]
        mm = m.loc[m["has_data"] | (m["pas"] > 0), cols].copy()
        mm["t_local"] = mm["t_local"].dt.strftime("%Y-%m-%d %H:%M")
        mm.insert(0, "date", date)
        mm.insert(0, "source", src)
        mm.insert(0, "participant", pid)
        mins.append(mm.rename(columns={"t_local": "minute"}))
    _store(con, "minutes", pd.concat(mins, ignore_index=True) if mins else pd.DataFrame(), pid, src, keep)
    from .explorateur import quality_records
    q = pd.DataFrame([{**quality_records([r])[0], "nb_archives": n_files, "analyse_le": now}])
    q["reglages"] = q["reglages"].map(lambda v: json.dumps(v, ensure_ascii=False))
    _store(con, "qualite", q, pid, src)


# --------------------------------------------------------------------------- exclusions
def set_exclusion(db_path: str | Path, participant: str, source: str, date: str, motif: str | None) -> None:
    """Exclut une journée (date) ou tout un participant (date vide) ; motif None : réintègre."""
    upgrade(db_path)
    con = sqlite3.connect(db_path)
    try:
        _prepare(con, lambda *_: None)
        if motif is None:
            con.execute("DELETE FROM exclusions WHERE participant=? AND source=? AND date=?", (participant, source, date))
        else:
            con.execute("INSERT OR REPLACE INTO exclusions VALUES (?,?,?,?,?)",
                        (participant, source, date, motif.strip() or "sans motif",
                         dt.datetime.now().isoformat(timespec="seconds")))
        con.commit()
    finally:
        con.close()


def _apply_exclusions(days: pd.DataFrame, excl: pd.DataFrame) -> pd.DataFrame:
    days = days.copy()
    m = {(r.participant, r.source, r.date): r.motif for r in excl.itertuples(index=False)}
    why = [m.get((p, s, d)) or m.get((p, s, "")) or "" for p, s, d in zip(days["participant"], days["source"], days["date"])]
    days["exclu"] = [bool(w) for w in why]
    days["motif_exclusion"] = why
    return days


# --------------------------------------------------------------------------- lecture et exports
def read_tables(con, cfg: dict | None = None) -> dict[str, pd.DataFrame]:
    """Tables de la base. Avec `cfg`, seulement ce que l'étude retient (période, participants)."""
    def table(name, order):
        return pd.read_sql(f'SELECT * FROM "{name}" ORDER BY {order}', con) if _table_exists(con, name) else pd.DataFrame()
    t = {"jours": table("jours", "participant, source, date"),
         "profil_horaire": table("profil_horaire", "participant, source, date, heure"),
         "minutes": table("minutes", "participant, source, t_ms"),
         "qualite": table("qualite", "participant, source"),
         "fichiers": table("fichiers", "vu_le"),
         "exclusions": table("exclusions", "participant, source, date"),
         "infos": table("infos", "cle"),
         "retraits": table("retraits", "participant, date, debut")}
    t["capteurs"] = pairs(con) if _table_exists(con, "capteurs") else None
    if t["capteurs"] is not None:             # l'étude ne montre que les téléphones et leurs capteurs appariés
        paired = {r["participant"] for r in t["capteurs"]}
        for name in DATA_TABLES:
            if not t[name].empty:
                t[name] = t[name][(t[name]["source"] == "telephone") | t[name]["participant"].isin(paired)].reset_index(drop=True)
    win = window(cfg)
    if not win.open:
        for name in ("jours", "profil_horaire", "minutes", "exclusions", "retraits"):
            if name == "exclusions" and not t[name].empty:      # date vide : tout le participant
                whole = t[name]["date"] == ""
                t[name] = pd.concat([win.rows(t[name][~whole]), t[name][whole]], ignore_index=True)
            else:
                t[name] = win.rows(t[name])
        if not t["qualite"].empty and not t["jours"].empty:
            t["qualite"] = t["qualite"][t["qualite"]["participant"].isin(set(t["jours"]["participant"]))].reset_index(drop=True)
        if t["capteurs"]:
            seen = set(t["jours"]["participant"]) if not t["jours"].empty else set()
            t["capteurs"] = [r for r in t["capteurs"] if r["participant"] in seen]
    if not t["jours"].empty:
        t["jours"]["jour_valide"] = t["jours"]["jour_valide"].astype(bool)
        t["jours"] = _apply_exclusions(t["jours"], t["exclusions"])
    return t


def study_payload(tables: dict, cfg: dict, participants_file=None, titre: str = "") -> dict:
    """Données de la page de résultats, à partir des tables de la base."""
    from .explorateur import build_payload, read_participants
    qual = []
    for r in tables["qualite"].to_dict(orient="records"):
        try:
            r["reglages"] = json.loads(r.get("reglages") or "{}")
        except (TypeError, ValueError):
            r["reglages"] = {}
        qual.append({k: (None if isinstance(v, float) and math.isnan(v) else v) for k, v in r.items()})
    files = tables["fichiers"]
    infos = dict(zip(tables["infos"]["cle"], tables["infos"]["valeur"])) if not tables["infos"].empty else {}
    return build_payload(tables["jours"], tables["profil_horaire"], cfg, read_participants(participants_file),
                         minutes=tables["minutes"], quality=qual, titre=titre,
                         archives={"presentes": int((files["absente"].fillna(0) == 0).sum()) if not files.empty else 0,
                                   "absentes": int((files["absente"].fillna(0) == 1).sum()) if not files.empty else 0},
                         parametres_courants=infos.get("parametres", ""), capteurs=tables.get("capteurs"),
                         retraits=tables.get("retraits"))


def export_results(con, out_dir: Path, db_path: Path, cfg: dict, log, depot=None, titre: str = "") -> dict | None:
    """Excel complet, page de résultats et bilans individuels, à côté de la base."""
    from .etude import study_title
    from .explorateur import find_participants_file, write_page
    t = read_tables(con, cfg)
    days = t["jours"]
    if days.empty:
        log("La base ne contient encore aucune journée.")
        return None
    if cfg["sorties"]["excel"]:
        from .dictionnaire import dictionary_frame
        xlsx = Path(db_path).with_suffix(".xlsx")
        from . import accord
        valid = accord.table(accord.paired_days(t["minutes"], cfg, t["capteurs"]), cfg, t["retraits"],
                             {(p, d) for p, d, x in zip(days["participant"], days["date"], days["exclu"]) if x})
        part = participant_summary(days[~days["exclu"]].drop(columns=_STAMP + ["exclu"], errors="ignore"))
        try:
            with pd.ExcelWriter(xlsx, engine="openpyxl") as xw:
                for name, df in (("jours", days), ("participants", part), ("profil_horaire", t["profil_horaire"]),
                                 ("qualite", t["qualite"]), ("exclusions", t["exclusions"]),
                                 *([("validation_logiciel", valid)] if len(valid) else []),
                                 ("archives_recues", t["fichiers"]), ("dictionnaire", dictionary_frame(cfg))):
                    df.to_excel(xw, sheet_name=name, index=False)
                    _format_sheet(xw.sheets[name])
            log(f"Tableau Excel : {xlsx.name}")
        except PermissionError:
            log(f"Excel non mis à jour : {xlsx.name} est ouvert dans un autre logiciel.")
    payload = None
    try:
        pfile = cfg["sorties"].get("fichier_participants") or find_participants_file(out_dir, depot)
        payload = study_payload(t, cfg, pfile, titre or study_title(db_path))
        write_page(payload, Path(out_dir) / "explorateur.html")
        log("Page de résultats : explorateur.html")
        if cfg["sorties"]["rapport_html"]:
            from .rapport import write_reports
            n = write_reports(payload, Path(out_dir) / "rapports")
            log(f"Bilans individuels : {n}")
    except Exception as e:  # noqa: BLE001 — l'affichage ne doit jamais bloquer la mise à jour
        log(f"Page de résultats non créée : {e}")
    log(f"Base à jour : {days['participant'].nunique()} participant(s), {len(days)} jour(s)")
    return payload


def _format_sheet(ws) -> None:
    """En-tête en gras et figé, filtre automatique, colonnes à la bonne largeur."""
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter
    ws.freeze_panes = "A2"
    if ws.max_row > 1:
        ws.auto_filter.ref = ws.dimensions
    for i, c in enumerate(ws[1], 1):
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="123C46")
        body = max((len(str(ws.cell(r, i).value or "")) for r in range(2, min(ws.max_row, 40) + 1)), default=0)
        ws.column_dimensions[get_column_letter(i)].width = min(60, max(9, len(str(c.value or "")) + 2, body + 2))
