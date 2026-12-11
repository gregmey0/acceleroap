"""Traitement du signal : rééchantillonnage sur une grille commune et autocalibration.

Le rééchantillonnage est volontairement identique à celui de l'appli (Kotlin) :
grille absolue t_k = k * 1000 / fs (ms depuis 1970), interpolation linéaire,
pas d'interpolation au travers d'un trou de plus de `trou_max_s`.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class Resampled:
    t_ms: np.ndarray      # float64, temps de la grille (ms UTC)
    xyz_g: np.ndarray     # float64 (n, 3), en g
    seg: np.ndarray       # int32, identifiant de segment continu
    fs: int
    n_raw: int
    fs_raw_median: float  # fréquence brute médiane (Hz)
    n_gaps: int           # nombre d'interruptions > trou_max


def resample(t_ms: np.ndarray, xyz_mg: np.ndarray, fs: int = 30,
             max_gap_s: float = 1.0) -> Resampled:
    n_raw = len(t_ms)
    if n_raw < 2:
        return Resampled(np.zeros(0), np.zeros((0, 3)), np.zeros(0, np.int32), fs,
                         n_raw, float("nan"), 0)
    dt = np.diff(t_ms)
    fs_raw = 1000.0 / np.median(dt) if len(dt) else float("nan")
    breaks = np.flatnonzero(dt > max_gap_s * 1000.0)
    starts = np.r_[0, breaks + 1]
    ends = np.r_[breaks, n_raw - 1]
    t_out, x_out, s_out = [], [], []
    step = 1000.0 / fs
    for sid, (a, b) in enumerate(zip(starts, ends)):
        if b <= a:
            continue
        t_seg = t_ms[a:b + 1].astype(np.float64)
        k0 = int(np.ceil(t_seg[0] * fs / 1000.0))
        k1 = int(np.floor(t_seg[-1] * fs / 1000.0))
        if k1 < k0:
            continue
        k = np.arange(k0, k1 + 1, dtype=np.int64)
        grid = k * step
        # sécurité numérique : rester dans [t_first, t_last]
        grid = grid[(grid >= t_seg[0]) & (grid <= t_seg[-1])]
        if grid.size == 0:
            continue
        seg_xyz = xyz_mg[a:b + 1].astype(np.float64) / 1000.0
        cols = [np.interp(grid, t_seg, seg_xyz[:, j]) for j in range(3)]
        t_out.append(grid)
        x_out.append(np.column_stack(cols))
        s_out.append(np.full(grid.size, sid, np.int32))
    if not t_out:
        return Resampled(np.zeros(0), np.zeros((0, 3)), np.zeros(0, np.int32), fs,
                         n_raw, fs_raw, len(breaks))
    return Resampled(np.concatenate(t_out), np.concatenate(x_out), np.concatenate(s_out),
                     fs, n_raw, float(fs_raw), int(len(breaks)))


# --------------------------------------------------------------------------- calibration
@dataclass
class Calibration:
    applied: bool
    offset: np.ndarray
    scale: np.ndarray
    error_before_mg: float
    error_after_mg: float
    n_windows: int
    reason: str = ""

    def apply(self, xyz_g: np.ndarray) -> np.ndarray:
        if not self.applied:
            return xyz_g
        return self.offset + xyz_g * self.scale


def still_windows(r: Resampled, window_s: float = 10.0, sd_max_g: float = 0.013) -> np.ndarray:
    """Vecteurs moyens (g) des fenêtres de 10 s immobiles (écart-type < 13 mg par axe)."""
    if len(r.t_ms) == 0:
        return np.zeros((0, 3))
    w = int(round(window_s * r.fs))
    means = []
    for sid in np.unique(r.seg):
        idx = np.flatnonzero(r.seg == sid)
        nwin = len(idx) // w
        if nwin == 0:
            continue
        block = r.xyz_g[idx[: nwin * w]].reshape(nwin, w, 3)
        ok = (block.std(axis=1) < sd_max_g).all(axis=1)
        means.append(block.mean(axis=1)[ok])
    if not means:
        return np.zeros((0, 3))
    m = np.concatenate(means)
    norm = np.linalg.norm(m, axis=1)
    return m[(norm > 0.5) & (norm < 1.5)]


def fit_calibration(m: np.ndarray, sphere_min_g: float = 0.3,
                    max_iter: int = 1000) -> Calibration:
    """Autocalibration sur la gravité (principe de van Hees 2014).

    Pour des fenêtres immobiles, la norme du vecteur moyen devrait valoir 1 g.
    On ajuste par moindres carrés un offset et un gain par axe pour ramener ces
    points sur la sphère unité. Appliquée seulement si l'erreur diminue et
    devient inférieure à 10 mg.
    """
    ident = Calibration(False, np.zeros(3), np.ones(3), float("nan"), float("nan"), len(m))
    if len(m) < 10:
        ident.reason = "trop peu de fenêtres immobiles"
        return ident
    err_before = float(np.mean(np.abs(np.linalg.norm(m, axis=1) - 1.0)))
    ident.error_before_mg = err_before * 1000
    if not ((m.min(axis=0) < -sphere_min_g) & (m.max(axis=0) > sphere_min_g)).all():
        ident.reason = "orientations trop peu variées pour calibrer"
        return ident
    offset, scale = np.zeros(3), np.ones(3)
    prev = np.inf
    for _ in range(max_iter):
        cal = offset + m * scale
        closest = cal / np.linalg.norm(cal, axis=1, keepdims=True)
        for j in range(3):
            A = np.column_stack([np.ones(len(m)), m[:, j]])
            coef, *_ = np.linalg.lstsq(A, closest[:, j], rcond=None)
            offset[j], scale[j] = coef
        err = float(np.mean(np.abs(np.linalg.norm(offset + m * scale, axis=1) - 1.0)))
        if abs(prev - err) < 1e-9:
            break
        prev = err
    err_after = float(np.mean(np.abs(np.linalg.norm(offset + m * scale, axis=1) - 1.0)))
    applied = err_after < err_before and err_after < 0.01
    return Calibration(applied, offset, scale, err_before * 1000, err_after * 1000, len(m),
                       "" if applied else "pas d'amélioration suffisante")
