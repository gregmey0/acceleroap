"""Non-port, classes d'intensité, posture et périodes (bouts)."""
from __future__ import annotations

import numpy as np
import pandas as pd

SED, LEG, MOD, VIG = 0, 1, 2, 3
NOMS_INTENSITE = {SED: "sedentaire", LEG: "leger", MOD: "modere", VIG: "vigoureux"}


# --------------------------------------------------------------------------- non-port
def nonwear_minutes(m: pd.DataFrame, cfg: dict) -> np.ndarray:
    """Règle de van Hees (GGIR) appliquée sur des fenêtres glissantes.

    Une fenêtre de `fenetre_min` minutes (avancée par pas de `pas_min`) est
    déclarée non portée si au moins `axes_min` axes ont un écart-type inférieur
    à `sd_mg` ou au moins `axes_min` axes ont une étendue inférieure à
    `etendue_mg`. Toutes les minutes de la fenêtre sont alors marquées.
    Renvoie un booléen par minute (False pour les minutes sans données).
    """
    p = cfg["non_port"]
    win, step = int(p["fenetre_min"]), int(p["pas_min"])
    n_min = len(m)
    nonwear = np.zeros(n_min, bool)
    has = m["has_data"].to_numpy()
    if n_min == 0 or not has.any():
        return nonwear
    cs = {"n": np.r_[0, np.cumsum(m["n"].to_numpy(np.float64))]}
    for ax in "xyz":
        cs[f"s{ax}"] = np.r_[0, np.cumsum(m[f"sum_{ax}"].to_numpy(np.float64))]
        cs[f"q{ax}"] = np.r_[0, np.cumsum(m[f"sumsq_{ax}"].to_numpy(np.float64))]
    mins = {ax: m[f"min_{ax}"].to_numpy(np.float64) for ax in "xyz"}
    maxs = {ax: m[f"max_{ax}"].to_numpy(np.float64) for ax in "xyz"}
    first = int(np.argmax(has))
    last = int(n_min - np.argmax(has[::-1]))
    starts = list(range(first, max(last - win, first) + 1, step))
    if starts[-1] + win < last:
        starts.append(max(last - win, first))
    for a in starts:
        b = min(a + win, n_min)
        nn = cs["n"][b] - cs["n"][a]
        if nn < 0.5 * (b - a) * 60 * cfg["signal"]["frequence_hz"]:
            continue  # fenêtre trop peu renseignée : on ne conclut pas
        low_sd = low_rng = 0
        for ax in "xyz":
            s = cs[f"s{ax}"][b] - cs[f"s{ax}"][a]
            q = cs[f"q{ax}"][b] - cs[f"q{ax}"][a]
            var = max(q / nn - (s / nn) ** 2, 0.0) * nn / max(nn - 1, 1)
            if np.sqrt(var) < p["sd_mg"]:
                low_sd += 1
            with np.errstate(invalid="ignore"):
                rng = np.nanmax(maxs[ax][a:b]) - np.nanmin(mins[ax][a:b])
            if rng < p["etendue_mg"]:
                low_rng += 1
        if low_sd >= p["axes_min"] or low_rng >= p["axes_min"]:
            nonwear[a:b] = True
    return nonwear & has


def minute_max_sd(m: pd.DataFrame) -> np.ndarray:
    """Écart-type maximal des trois axes, par minute (mg)."""
    n = m["n"].to_numpy(np.float64)
    sds = []
    for ax in "xyz":
        s = m[f"sum_{ax}"].to_numpy(np.float64)
        q = m[f"sumsq_{ax}"].to_numpy(np.float64)
        with np.errstate(invalid="ignore", divide="ignore"):
            var = np.maximum(q / n - (s / n) ** 2, 0) * n / np.maximum(n - 1, 1)
        sds.append(np.sqrt(var))
    if not len(n):
        return np.zeros(0)
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.nanmax(np.vstack(sds), axis=0)


def noise_floor(max_sd: np.ndarray, has: np.ndarray) -> float:
    """Bruit du capteur estimé : 1er centile de l'écart-type maximal par minute."""
    v = max_sd[has & np.isfinite(max_sd)]
    return float(np.percentile(v, 1)) if v.size >= 30 else float("nan")


def phone_down_minutes(m: pd.DataFrame, cfg: dict, floor_mg: float) -> np.ndarray:
    """Règle propre au téléphone : posé sur une table, il ne mesure que le bruit
    de son capteur. Des minutes consécutives (≥ `pose_duree_min`) dont l'écart-type
    reste sous min(`pose_facteur` × bruit, `pose_max_mg`) sur les trois axes sont
    classées « téléphone posé » (donc non porté)."""
    p = cfg["non_port"]
    has = m["has_data"].to_numpy()
    out = np.zeros(len(m), bool)
    if not p.get("regle_telephone_pose", True) or not np.isfinite(floor_mg):
        return out
    thr = min(p["pose_facteur"] * floor_mg, p["pose_max_mg"])
    still = (minute_max_sd(m) < thr) & has
    for a, b in runs(still):
        if b - a >= p["pose_duree_min"]:
            out[a:b] = True
    return out


# --------------------------------------------------------------------------- intensité
def classify_enmo(enmo_mg: np.ndarray, seuils: dict) -> np.ndarray:
    out = np.full(len(enmo_mg), SED, np.int8)
    out[enmo_mg >= seuils["leger"]] = LEG
    out[enmo_mg >= seuils["modere"]] = MOD
    out[enmo_mg >= seuils["vigoureux"]] = VIG
    return out


def classify_two(values: np.ndarray, moderate: float, vigorous: float) -> np.ndarray:
    """Classes modéré / vigoureux seules (MAD, cadence) : 0 = < modéré."""
    out = np.zeros(len(values), np.int8)
    out[values >= moderate] = MOD
    out[values >= vigorous] = VIG
    return out


# --------------------------------------------------------------------------- périodes
def runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Liste des plages [début, fin) où `mask` est vrai."""
    if len(mask) == 0:
        return []
    d = np.diff(np.r_[0, mask.astype(np.int8), 0])
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


def mvpa_bouts(is_mvpa: np.ndarray, valid: np.ndarray, min_len: int,
               tolerance: float) -> list[tuple[int, int]]:
    """Bouts d'AP modérée à vigoureuse (logique proche de GGIR, bout.metric 6).

    Toute fenêtre de `min_len` époques contenant au moins `tolerance` (80 %)
    d'époques MVPA, sans époque invalide (non-port, absence), qualifie ses
    époques ; les fenêtres qualifiées qui se recouvrent sont réunies, puis
    chaque bout est rogné pour commencer et finir par une époque MVPA.
    """
    n = len(is_mvpa)
    if n < min_len or min_len <= 0:
        return []
    act = (is_mvpa & valid).astype(np.int32)
    bad = (~valid).astype(np.int32)
    ca = np.r_[0, np.cumsum(act)]
    cb = np.r_[0, np.cumsum(bad)]
    starts = np.arange(n - min_len + 1)
    ok = ((ca[starts + min_len] - ca[starts]) >= tolerance * min_len) & \
         ((cb[starts + min_len] - cb[starts]) == 0)
    mask = np.zeros(n, bool)
    diff = np.zeros(n + 1, np.int32)
    np.add.at(diff, starts[ok], 1)
    np.add.at(diff, starts[ok] + min_len, -1)
    mask = np.cumsum(diff[:-1]) > 0
    bouts = []
    for a, b in runs(mask):
        idx = np.flatnonzero(act[a:b])
        if idx.size == 0:
            continue
        a2, b2 = a + idx[0], a + idx[-1] + 1
        if b2 - a2 >= min_len:
            bouts.append((int(a2), int(b2)))
    return bouts


def posture_minutes(incl_deg: np.ndarray, pas: np.ndarray, threshold_deg: float) -> np.ndarray:
    """1 = assis (grand axe incliné au-delà du seuil, sans marche), 0 = debout/marche."""
    sitting = (incl_deg > threshold_deg) & (pas < 20)
    out = np.where(np.isnan(incl_deg), -1, sitting.astype(np.int8))
    return out.astype(np.int8)
