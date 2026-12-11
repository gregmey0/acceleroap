"""Calcul des métriques par époque pour une journée.

Toutes les époques sont alignées sur l'heure locale de minuit du jour analysé.
Unités : mg pour les accélérations, degrés pour l'inclinaison.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class DayEpochs:
    day_start_ms: int
    n_minutes: int
    minutes: pd.DataFrame      # une ligne par minute du jour (index 0..n-1)
    short: pd.DataFrame        # une ligne par époque courte (5 s par défaut)
    step_times_ms: np.ndarray


def _bin(values_idx: np.ndarray, weights: np.ndarray | None, n: int) -> np.ndarray:
    return np.bincount(values_idx, weights=weights, minlength=n)[:n]


def compute_day_epochs(t_ms: np.ndarray, xyz_g: np.ndarray, step_times: np.ndarray,
                       day_start_ms: int, day_end_ms: int, cfg: dict) -> DayEpochs:
    fs = cfg["signal"]["frequence_hz"]
    short_s = cfg["epoques"]["courte_s"]
    mad_s = cfg["epoques"]["mad_s"]
    n_min = int(round((day_end_ms - day_start_ms) / 60000))
    n_short = n_min * 60 // short_s
    n_mad = n_min * 60 // mad_s

    sel = (t_ms >= day_start_ms) & (t_ms < day_end_ms)
    t = t_ms[sel]
    xyz = xyz_g[sel]
    rel = t - day_start_ms
    mi = (rel // 60000).astype(np.int64)
    si = (rel // (short_s * 1000)).astype(np.int64)
    bi = (rel // (mad_s * 1000)).astype(np.int64)

    vm = np.linalg.norm(xyz, axis=1)
    enmo = np.maximum(vm - 1.0, 0.0)
    xyz_mg = xyz * 1000.0

    # ---- minutes : sommes pour les moyennes, écarts-types et étendues
    n = _bin(mi, None, n_min)
    with np.errstate(invalid="ignore", divide="ignore"):
        minutes = pd.DataFrame({"n": n.astype(np.int64)})
        minutes["enmo_mg"] = _bin(mi, enmo, n_min) / n * 1000.0
        for j, ax in enumerate("xyz"):
            s = _bin(mi, xyz_mg[:, j], n_min)
            ss = _bin(mi, xyz_mg[:, j] ** 2, n_min)
            minutes[f"sum_{ax}"] = s
            minutes[f"sumsq_{ax}"] = ss
            minutes[f"mean_{ax}_mg"] = s / n
        # minima / maxima par minute
        if len(t):
            df = pd.DataFrame({"mi": mi, "x": xyz_mg[:, 0], "y": xyz_mg[:, 1],
                               "z": xyz_mg[:, 2]})
            g = df.groupby("mi")
            mn, mx = g.min(), g.max()
        for ax in "xyz":
            minutes[f"min_{ax}"] = np.nan
            minutes[f"max_{ax}"] = np.nan
            if len(t):
                minutes.loc[mn.index, f"min_{ax}"] = mn[ax].to_numpy()
                minutes.loc[mx.index, f"max_{ax}"] = mx[ax].to_numpy()

        # ---- MAD sur époques de 6 s (Vähä-Ypyä), puis moyenne par minute
        nb = _bin(bi, None, n_mad)
        mean_b = _bin(bi, vm, n_mad) / np.where(nb > 0, nb, 1)
        dev = np.abs(vm - mean_b[bi])
        mad_b = _bin(bi, dev, n_mad) / np.where(nb > 0, nb, 1) * 1000.0
        expected = fs * mad_s
        mad_b[nb < 0.8 * expected] = np.nan
        per_min = 60 // mad_s
        mad_min = mad_b.reshape(n_min, per_min)
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            minutes["mad_mg"] = np.nanmean(mad_min, axis=1) if n_min else np.zeros(0)

        # ---- époques courtes
        ns = _bin(si, None, n_short)
        short = pd.DataFrame({"n": ns.astype(np.int64)})
        short["enmo_mg"] = _bin(si, enmo, n_short) / ns * 1000.0
        mean_axes = [_bin(si, xyz[:, j], n_short) / ns for j in range(3)]
        norm = np.sqrt(sum(a ** 2 for a in mean_axes))
        short["incl_deg"] = np.degrees(np.arccos(np.clip(np.abs(mean_axes[1]) / norm, 0, 1)))
        short["t_ms"] = day_start_ms + np.arange(n_short) * short_s * 1000

    # inclinaison par minute (grand axe y du téléphone)
    norm_m = np.sqrt(minutes["mean_x_mg"] ** 2 + minutes["mean_y_mg"] ** 2
                     + minutes["mean_z_mg"] ** 2)
    with np.errstate(invalid="ignore", divide="ignore"):
        minutes["incl_deg"] = np.degrees(np.arccos(np.clip(
            np.abs(minutes["mean_y_mg"]) / norm_m, 0, 1)))

    # ---- pas par minute
    st = step_times[(step_times >= day_start_ms) & (step_times < day_end_ms)]
    smi = ((st - day_start_ms) // 60000).astype(np.int64)
    minutes["pas"] = _bin(smi, None, n_min).astype(np.int64)

    minutes["t_ms"] = day_start_ms + np.arange(n_min) * 60000
    minutes["has_data"] = minutes["n"] >= 0.5 * fs * 60
    return DayEpochs(day_start_ms, n_min, minutes, short, st)


def hw_steps_per_minute(hw: pd.DataFrame | None, day_start_ms: int, n_min: int) -> np.ndarray:
    """Pas du compteur matériel du téléphone, ramenés par minute (NaN si absent)."""
    out = np.full(n_min, np.nan)
    if hw is None or hw.empty or not {"t_ms", "cumul"} <= set(hw.columns):
        return out
    h = hw.sort_values("t_ms").drop_duplicates("t_ms")
    t = h["t_ms"].to_numpy(np.float64)
    c = h["cumul"].to_numpy(np.float64)
    d = np.diff(c)
    tt = t[1:]
    ok = (d >= 0) & (d < 1000) & (tt >= day_start_ms) & (tt < day_start_ms + n_min * 60000)
    mi = ((tt[ok] - day_start_ms) // 60000).astype(np.int64)
    vals = np.bincount(mi, weights=d[ok], minlength=n_min)[:n_min]
    out[:] = 0.0
    out += vals
    return out
