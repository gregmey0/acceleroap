"""Counts ActiGraph (facultatif) via le paquet ouvert « agcounts ».

Le téléphone n'a pas d'axe vertical fixe : on calcule, en plus des trois axes,
une composante verticale obtenue en projetant le signal sur la direction de
la gravité (moyenne glissante de 10 s). Les counts de cette composante sont
comparés aux seuils de Troiano 2008 (axe vertical) ; la norme des counts des
trois axes (VM3) aux seuils de Sasaki 2011.
"""
from __future__ import annotations

import numpy as np

try:  # dépendance facultative
    from agcounts.extract import get_counts  # type: ignore
    AGCOUNTS_OK = True
except Exception:  # pragma: no cover
    get_counts = None
    AGCOUNTS_OK = False


def counts_per_minute(t_ms: np.ndarray, xyz_g: np.ndarray, seg: np.ndarray, fs: int,
                      day_start_ms: int, n_min: int) -> tuple[np.ndarray, np.ndarray] | None:
    """Renvoie (counts verticaux, counts VM3) par minute du jour, ou None."""
    if not AGCOUNTS_OK or fs not in (30, 40, 50, 60, 70, 80, 90, 100):
        return None
    vert = np.full(n_min, np.nan)
    vm3 = np.full(n_min, np.nan)
    per_min = fs * 60
    kernel = np.ones(10 * fs) / (10 * fs)
    for sid in np.unique(seg):
        idx = np.flatnonzero(seg == sid)
        t = t_ms[idx]
        # première minute entière du segment
        rel = t - day_start_ms
        m0 = int(np.ceil(rel[0] / 60000.0))
        start = np.searchsorted(rel, m0 * 60000.0 - 1e-6)
        nfull = (len(idx) - start) // per_min
        if nfull < 1:
            continue
        sl = idx[start: start + nfull * per_min]
        a = xyz_g[sl]
        grav = np.column_stack([np.convolve(a[:, j], kernel, mode="same") for j in range(3)])
        grav /= np.linalg.norm(grav, axis=1, keepdims=True)
        v = np.sum(a * grav, axis=1)
        raw = np.column_stack([a, v])
        c = np.asarray(get_counts(raw, freq=fs, epoch=60), dtype=np.float64)
        c = c[:nfull]
        mins = m0 + np.arange(len(c))
        keep = (mins >= 0) & (mins < n_min)
        vert[mins[keep]] = c[keep, 3]
        vm3[mins[keep]] = np.sqrt((c[keep, :3] ** 2).sum(axis=1))
    return vert, vm3
