"""Étude de démonstration : données simulées, analysées par la vraie chaîne de calcul.

10 participants fictifs, 2 groupes, 2 semaines d'étude ; 4 d'entre eux portent aussi un
capteur Axivity simulé. Sert à découvrir le logiciel et à le vérifier. Aucune valeur ne
décrit des personnes réelles.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

from . import __version__
from .analyse import analyse_participant
from .base import _params_hash, _prepare, export_results, store_result
from .config import load_config
from .etude import DB_NAME, save_study
from .lecture import DayData, ExportData, RawChunk
from .simulation import TZ, simulate_day

TITRE = "Démonstration (données simulées)"
CODES = ["AKL204", "BRN318", "CDV127", "DMS466", "ELT509", "FGR231", "HNP740", "JLC852", "KVA613", "MTR095"]


def _plan(rng, actif: float) -> list[tuple]:
    """Journée de travail d'environ 6 h 30 ; `actif` règle la part de marche."""
    plan, total = [("marche", int(rng.integers(5, 10)), int(rng.integers(98, 114)))], 0
    while total < 340:
        assis = int(np.clip(rng.gamma(4, 11), 12, 110))
        plan.append(("assis_poche", assis, 0))
        total += assis
        if rng.random() < 0.55:
            d = int(rng.integers(4, 18))
            plan.append(("debout", d, 0))
            total += d
        if rng.random() < 0.6:                       # tâches debout, petits déplacements
            d = int(rng.integers(3, 14))
            plan.append(("pietinement", d, int(rng.integers(62, 84))))
            total += d
        if rng.random() < 0.14:
            d = int(rng.integers(20, 45))
            plan.append(("bureau_pose", d, 0))
            total += d
        w = max(1, int(round(rng.gamma(3, 1.5) * actif)))
        plan.append(("marche_rapide" if rng.random() < 0.3 * actif else "marche", w,
                     int(rng.integers(88, 126))))
        total += w
    return plan


def build(root: str | Path, log=print, progress=None, cancelled=None) -> Path:
    step, stop = progress or (lambda *a: None), cancelled or (lambda: False)
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    db = root / DB_NAME
    db.unlink(missing_ok=True)
    rng = np.random.default_rng(20)
    cfg = load_config()
    tz = ZoneInfo(TZ)
    phash, now = _params_hash(cfg), dt.datetime.now().isoformat(timespec="seconds")
    lines = ["participant;groupe;sexe;date_naissance;date_inclusion;age_ans;taille_cm;poids_kg;imc;remarques"]
    con = sqlite3.connect(db)
    try:
        _prepare(con, log)
        for i, pid in enumerate(CODES):
            if stop():
                break
            step(i, len(CODES), f"Simulation et analyse : {i + 1} sur {len(CODES)}")
            apa = i % 2 == 0
            trait = float(rng.normal(1.0, 0.22))
            phone, sensor = {}, {}
            for w in range(2):
                for d in (0, 1, 3) if (i + w) % 4 else (0, 2):
                    date = dt.date(2026, 11, 2) + dt.timedelta(days=7 * w * 5 + d)
                    act = trait * (1 + (0.45 if apa and w else 0.0)) * float(rng.normal(1, 0.1))
                    start = dt.datetime.combine(date, dt.time(8, int(rng.integers(0, 45))), tzinfo=tz)
                    t, xyz, _, hw_t, hw_c = simulate_day(rng, start, plan=_plan(rng, max(0.35, act)))
                    if i == 5 and w == 1 and d == 1:         # une journée coupée par le téléphone
                        cut = (t > t[0] + 120 * 60_000) & (t < t[0] + 172 * 60_000)
                        t, xyz = t[~cut], xyz[~cut]
                    if i == 7 and w == 0 and d == 3:         # une journée trop courte
                        s = t < t[0] + 150 * 60_000
                        t, xyz = t[s], xyz[s]
                    import pandas as pd
                    iso = date.isoformat()
                    phone[iso] = DayData(iso, [RawChunk(t, xyz.astype(np.float32), iso, True)],
                                         [{"debut_ms": int(t[0]), "fin_ms": int(t[-1])}], None,
                                         pd.DataFrame({"t_ms": hw_t, "cumul": hw_c}))
                    if i in (0, 3, 4, 8):                    # même journée, capteur à la hanche
                        # amplitude un peu différente (0,90 en moyenne), variable d'une minute à l'autre
                        nm = int((t[-1] - t[0]) // 60_000) + 1
                        k = (rng.normal(0.90, 0.05) + rng.normal(0, 0.09, nm))[((t - t[0]) // 60_000).astype(int)][:, None]
                        g = np.linalg.norm(xyz, axis=1, keepdims=True) / 1000.0
                        ref = xyz * (1 + (g - 1) * k) / np.maximum(g, 0.2) + rng.normal(0, 3.0, xyz.shape)
                        # les deux appareils ne sont pas toujours allumés en même temps
                        keep = np.ones(len(t), bool)
                        if i == 3 and d == 1:
                            keep = t > t[0] + 45 * 60_000            # capteur mis plus tard
                        elif i == 4 and d == 0:
                            keep = t < t[-1] - 70 * 60_000           # capteur retiré plus tôt
                        elif i == 8 and w == 0 and d == 0:
                            keep = t < t[0] + 14 * 60_000            # quelques minutes communes seulement
                        sensor[iso] = DayData(iso, [RawChunk(t[keep], ref[keep].astype(np.float32), iso, True)])
            tests = {"reussi": i != 5, "couverture": 0.62 if i == 5 else 0.995, "duree_min": 30}
            meta = {"participant": pid, "fuseau": TZ, "fabricant": ["samsung", "HONOR", "Xiaomi", "Google"][i % 4],
                    "modele": "simulé", "emplacement_telephone": "poche_avant", "appli_version": "démonstration",
                    "etat_telephone": {"optimisation_batterie_retiree": i != 5, "reglages_marque_total": 3,
                                       "reglages_marque_coches": ["a", "b", "c"][:1 if i == 5 else 3], "dernier_test": tests}}
            for exp in [ExportData(meta, phone, [])] + ([ExportData(
                    {"participant": pid, "source": "axivity", "fuseau": TZ, "fabricant": "Axivity",
                     "modele": f"AX3 n°{90000 + i}"}, sensor, [])] if sensor else []):
                store_result(con, analyse_participant(exp, cfg, log=lambda *_: None), phash, now, len(exp.days))
            if sensor:
                con.execute("INSERT INTO capteurs VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                            (pid, f"simulation:{pid}", f"{pid}.cwa (simulé)", f"Axivity AX3 n°{90000 + i}", "hanche", 0.0,
                             "|".join(sensor), "|".join(sensor), phash, __version__, now))
            con.commit()
            lines.append(f"{pid};{'APA-S' if apa else 'Témoin'};{'F' if rng.random() < .5 else 'H'};;02/11/2026;"
                         f"{int(rng.integers(24, 61))};{int(rng.integers(156, 188))};{int(rng.integers(54, 92))};;données simulées")
        con.executemany("INSERT OR REPLACE INTO infos VALUES (?,?)",
                        [("parametres", phash), ("version_outil", __version__), ("derniere_mise_a_jour", now)])
        con.commit()
        (root / "participants.csv").write_text("\n".join(lines) + "\n", encoding="utf-8-sig")
        save_study(db, {"titre": TITRE})
        export_results(con, root, db, cfg, log, titre=TITRE)
    finally:
        con.close()
    return db
