"""Comparaison du téléphone et d'un capteur de recherche portés en même temps.

Les participants comparés sont ceux auxquels un fichier de capteur a été ajouté (capteurs.py). Ce
module aligne les minutes des deux appareils et calcule les mêmes indicateurs pour l'un et l'autre
sur les mêmes minutes. Trois façons de choisir ces minutes :

* « port » (par défaut) : seulement les minutes portées sur les deux appareils à la fois. Le temps
  où un seul enregistre, ou où l'un des deux est posé, est écarté ;
* « enr » : les minutes enregistrées par les deux, portées ou non ;
* « tout » : tout le temps porté de chaque appareil, même si l'autre n'enregistrait pas.

Il suffit de 2 minutes communes. La page de résultats refait ces calculs à la demande (choix des
minutes, plages retirées, filtres) avec les mêmes règles ; un test vérifie que les deux donnent
les mêmes valeurs. Les statistiques (biais, limites d'agrément, ICC) sont calculées dans la page.
"""
from __future__ import annotations

import base64

import numpy as np
import pandas as pd

from .classification import classify_enmo, mvpa_bouts, runs

MIN_COMMON = 2         # minutes communes à partir desquelles une journée est comparée
MAX_LAG_MIN = 10
MIN_LAG_MINUTES = 20   # en dessous, le décalage des horloges ne peut pas être estimé
MODES = ("port", "enr", "tout")

# clé, libellé, unité (mêmes noms que les variables journalières quand elles existent)
INDICATORS = [
    ("pas_total", "Pas", "pas"),
    ("pas_par_heure_port", "Pas par heure", "pas/h"),
    ("cadence_pic_1min", "Cadence de la minute la plus active", "pas/min"),
    ("cadence_pic_30min", "Cadence des 30 min les plus actives", "pas/min"),
    ("cadence_temps_mvpa_min", "Temps à ≥ 100 pas/min", "min"),
    ("enmo_moyen_mg", "ENMO moyen", "mg"),
    ("mad_moyen_mg", "MAD moyenne", "mg"),
    ("temps_sedentaire_min", "Temps sédentaire", "min"),
    ("temps_leger_min", "Temps léger", "min"),
    ("temps_modere_min", "Temps modéré", "min"),
    ("temps_vigoureux_min", "Temps vigoureux", "min"),
    ("temps_mvpa_min", "MVPA", "min"),
    ("pct_sedentaire", "Part du temps sédentaire", "%"),
    ("pct_leger", "Part du temps léger", "%"),
    ("pct_modere", "Part du temps modéré", "%"),
    ("pct_vigoureux", "Part du temps vigoureux", "%"),
    ("pct_mvpa", "Part du temps en MVPA", "%"),
    ("mvpa_en_bouts_min", "MVPA par périodes", "min"),
    ("mad_temps_mvpa_min", "MVPA selon la MAD", "min"),
    ("nb_interruptions_sedentarite", "Interruptions de la sédentarité", "n"),
    ("plus_longue_periode_sed_min", "Plus longue période sédentaire", "min"),
    ("nb_periodes_sed_longues", "Longues périodes sédentaires", "n"),
    ("temps_sed_longues_min", "Temps en longues périodes sédentaires", "min"),
]


def rules(cfg: dict) -> dict:
    """Règles communes aux deux appareils, transmises aussi à la page."""
    return {"mad_modere": cfg["seuils_mad"]["modere"], "cadence_modere": cfg["cadence"]["modere"],
            "bout_min": int(cfg["bouts"]["mvpa_min"]), "bout_tolerance": cfg["bouts"]["mvpa_tolerance"],
            "sed_long_min": int(cfg["bouts"]["sed_long_min"]), "minimum": MIN_COMMON}


def clock_lag(a: np.ndarray, b: np.ndarray, max_lag: int = MAX_LAG_MIN) -> tuple[int | None, float | None]:
    """Décalage (min) de b par rapport à a qui maximise la corrélation des ENMO par minute.

    `a` et `b` : ENMO par minute sur la même grille, NaN sans données. 0 = horloges d'accord ;
    2 = b est en avance de 2 min (ses événements portent une heure 2 min plus tardive). None si le
    signal ne permet pas de conclure. Un décalage n'est retenu que s'il améliore nettement la
    corrélation.
    """
    r_of: dict[int, float] = {}
    n = len(a)
    for lag in range(-max_lag, max_lag + 1):
        x, y = (a[: n - lag], b[lag:]) if lag >= 0 else (a[-lag:], b[: n + lag])
        ok = np.isfinite(x) & np.isfinite(y)
        if ok.sum() < MIN_LAG_MINUTES:
            continue
        x, y = x[ok], y[ok]
        if x.std() > 0 and y.std() > 0:
            r_of[lag] = float(np.corrcoef(x, y)[0, 1])
    if not r_of:
        return None, None
    best = max(r_of, key=lambda k: (r_of[k], -abs(k)))
    if 0 in r_of and r_of[best] - r_of[0] < 0.03:
        best = 0
    if r_of[best] < 0.3:
        return None, None
    return best, round(r_of[best], 3)


def _side(m: pd.DataFrame, t0: int, n: int) -> dict:
    """Une minute par case : code 0-3 intensité, 4 non porté, 5 posé, 6 incomplète, 255 rien."""
    i = ((m["t_ms"].to_numpy(np.int64) - t0) // 60_000).astype(int)
    out = {"enmo": np.zeros(n), "mad": np.zeros(n), "pas": np.zeros(n), "code": np.full(n, 255, np.uint8)}
    has = m["has_data"].astype(bool).to_numpy() if "has_data" in m else np.ones(len(m), bool)
    ok = m["valide"].astype(bool).to_numpy()
    pose = m["telephone_pose"].fillna(0).astype(bool).to_numpy() if "telephone_pose" in m else np.zeros(len(m), bool)
    cls = pd.to_numeric(m["classe_enmo"], errors="coerce").fillna(-1).to_numpy()
    code = np.where(~has, 6, np.where(ok & (cls >= 0), np.clip(cls, 0, 3), np.where(pose, 5, 4))).astype(np.uint8)
    if "periode" in m:
        code[~m["periode"].fillna(1).astype(bool).to_numpy()] = 255      # hors de la période analysée
    out["code"][i] = code
    for k, col in (("enmo", "enmo_mg"), ("mad", "mad_mg"), ("pas", "pas")):
        if col in m:
            out[k][i] = pd.to_numeric(m[col], errors="coerce").fillna(0).to_numpy(float)
    # précision transmise à la page : 0,1 mg
    out["enmo"], out["mad"] = np.round(np.clip(out["enmo"], 0, 6553), 1), np.round(np.clip(out["mad"], 0, 6553), 1)
    out["pas"] = np.clip(out["pas"], 0, 255)
    return out


def paired_days(minutes: pd.DataFrame | None, cfg: dict, capteurs: list[dict] | None = None) -> list[dict]:
    """Une entrée par participant et par jour enregistré par les deux appareils."""
    from .analyse import sensor_config
    need = {"participant", "source", "date", "t_ms", "valide", "enmo_mg", "classe_enmo", "pas"}
    if minutes is None or minutes.empty or not need <= set(minutes.columns):
        return []
    place = {}
    for c in capteurs or []:
        place[c["participant"]] = c["emplacement"] or cfg["axivity"]["emplacement"]
    out = []
    both = minutes.groupby(["participant", "date"])["source"].nunique()
    for pid, date in both[both > 1].index:
        g = minutes[(minutes["participant"] == pid) & (minutes["date"] == date)]
        tel = g[g["source"] == "telephone"].drop_duplicates("t_ms")
        ref = g[g["source"] == "axivity"].drop_duplicates("t_ms")
        t0, t1 = int(g["t_ms"].min()), int(g["t_ms"].max())
        n = (t1 - t0) // 60_000 + 1
        a, b = _side(tel, t0, n), _side(ref, t0, n)
        lag, r = clock_lag(*(np.where(x["code"] <= 5, x["enmo"], np.nan) for x in (a, b)))
        if "minute" in g:
            hm = str(g.loc[g["t_ms"].idxmin(), "minute"])[-5:]
            start = int(hm[:2]) * 60 + int(hm[3:])
        else:
            start = (t0 // 60_000) % 1440
        meta = {"source": "axivity", "emplacement_capteur": place.get(pid, "")}
        out.append({"participant": str(pid), "date": str(date), "s": start, "n": int(n),
                    "tel": a, "ref": b, "decalage_min": lag, "correlation": r,
                    "emplacement": place.get(pid) or cfg["axivity"]["emplacement"],
                    "seuils": [cfg["seuils_enmo"][cfg["intensite"]["jeu_enmo"]],
                               (c := sensor_config(meta, cfg))["seuils_enmo"][c["intensite"]["jeu_enmo"]]]})
    return out


def masks(d: dict, mode: str = "port", cuts=()) -> tuple[np.ndarray, np.ndarray]:
    a, b = d["tel"]["code"], d["ref"]["code"]
    if mode == "tout":
        ma, mb = a <= 3, b <= 3
    elif mode == "enr":
        ma = mb = (a <= 5) & (b <= 5)
    else:
        ma = mb = (a <= 3) & (b <= 3)
    if len(cuts):
        clock = d["s"] + np.arange(d["n"])
        keep = np.ones(d["n"], bool)
        for lo, hi in cuts:
            keep &= ~((clock >= lo) & (clock <= hi))
        ma, mb = ma & keep, mb & keep
    return ma, mb


def indicators(x: dict, mask: np.ndarray, seuils: dict, r: dict) -> dict:
    """Indicateurs d'un appareil sur les minutes choisies (mêmes règles que resumes.py)."""
    n = int(mask.sum())
    out = {k: None for k, *_ in INDICATORS}
    if not n:
        return out
    code = x["code"]
    cls = np.where(code <= 3, code, classify_enmo(x["enmo"], seuils)).astype(int)
    pas = x["pas"]
    out["pas_total"] = float(pas[mask].sum())
    out["pas_par_heure_port"] = out["pas_total"] * 60 / n
    out["cadence_pic_1min"] = float(pas[mask].max())
    out["cadence_pic_30min"] = float(np.sort(pas[mask])[::-1][:30].mean()) if n >= 30 else None
    out["cadence_temps_mvpa_min"] = float((pas[mask] >= r["cadence_modere"]).sum())
    out["enmo_moyen_mg"], out["mad_moyen_mg"] = float(x["enmo"][mask].mean()), float(x["mad"][mask].mean())
    counts = np.bincount(cls[mask], minlength=4)
    for k, v in zip(("sedentaire", "leger", "modere", "vigoureux", "mvpa"), [*counts[:4], counts[2] + counts[3]]):
        out[f"temps_{k}_min"], out[f"pct_{k}"] = float(v), 100.0 * v / n
    bouts = mvpa_bouts(cls >= 2, mask, r["bout_min"], r["bout_tolerance"])
    out["mvpa_en_bouts_min"] = float(sum(b - a for a, b in bouts))
    out["mad_temps_mvpa_min"] = float((x["mad"][mask] >= r["mad_modere"]).sum())
    sed = (cls == 0) & mask
    rr = runs(sed)
    lens = [b - a for a, b in rr]
    out["nb_interruptions_sedentarite"] = float(sum(1 for a, b in rr if b < len(sed) and mask[b] and not sed[b]))
    out["plus_longue_periode_sed_min"] = float(max(lens, default=0))
    out["nb_periodes_sed_longues"] = float(sum(1 for v in lens if v >= r["sed_long_min"]))
    out["temps_sed_longues_min"] = float(sum(v for v in lens if v >= r["sed_long_min"]))
    return out


def compare_day(d: dict, r: dict, mode: str = "port", cuts=()) -> dict:
    ma, mb = masks(d, mode, cuts)
    return {"minutes": int((ma & mb).sum()), "tel": indicators(d["tel"], ma, d["seuils"][0], r),
            "ref": indicators(d["ref"], mb, d["seuils"][1], r)}


def summary(days: list[dict]) -> dict:
    """Bilan d'un appariement : temps porté ensemble, et enregistré ensemble (porté ou non)."""
    n = [int(masks(d)[0].sum()) for d in days]
    rec = [int(masks(d, "enr")[0].sum()) for d in days]
    off = [int(((d["ref"]["code"] == 4) & (d["tel"]["code"] <= 5)).sum()) for d in days]
    return {"journees": sum(1 for v in n if v >= MIN_COMMON), "minutes": int(sum(v for v in n if v >= MIN_COMMON)),
            "sans_commun": sum(1 for v in n if v < MIN_COMMON), "enregistrees": sum(rec), "capteur_non_porte": sum(off)}


def cuts_of(retraits: pd.DataFrame | None) -> dict[tuple[str, str], list[tuple[int, int]]]:
    out: dict = {}
    if retraits is not None and len(retraits):
        for r in retraits.itertuples(index=False):
            out.setdefault((str(r.participant), str(r.date)), []).append((int(r.debut), int(r.fin)))
    return out


def table(days: list[dict], cfg: dict, retraits: pd.DataFrame | None = None, exclues=frozenset()) -> pd.DataFrame:
    """Tableau de l'étude de validation (réglages par défaut), pour l'Excel. `exclues` : (code, date)."""
    r, cuts, rows = rules(cfg), cuts_of(retraits), []
    for d in days:
        c = compare_day(d, r, "port", cuts.get((d["participant"], d["date"]), ()))
        row = {"participant": d["participant"], "date": d["date"], "capteur_porte_a": d["emplacement"],
               "minutes_communes": c["minutes"], "comparee": c["minutes"] >= MIN_COMMON and (d["participant"], d["date"]) not in exclues,
               "decalage_horloges_min": d["decalage_min"], "correlation_enmo": d["correlation"]}
        for k, *_ in INDICATORS:
            a, b = c["tel"][k], c["ref"][k]
            row[f"{k}_telephone"], row[f"{k}_capteur"] = a, b
            row[f"{k}_ecart"] = None if a is None or b is None else a - b
        rows.append(row)
    return pd.DataFrame(rows)


def encode(days: list[dict]) -> list[dict]:
    """Minutes des deux appareils, compactées pour la page : ENMO et MAD (0,1 mg, uint16), pas et
    code (uint8), téléphone puis capteur, en base64."""
    out = []
    for d in days:
        raw = b"".join(np.round(d[s][k] * 10).astype("<u2").tobytes() for s in ("tel", "ref") for k in ("enmo", "mad")) \
            + b"".join(d[s][k].astype(np.uint8).tobytes() for s in ("tel", "ref") for k in ("pas", "code"))
        out.append({k: d[k] for k in ("participant", "date", "s", "n", "decalage_min", "correlation", "emplacement", "seuils")}
                   | {"b": base64.b64encode(raw).decode("ascii")})
    return out
