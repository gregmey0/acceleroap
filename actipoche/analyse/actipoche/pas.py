"""Détection des pas.

Même algorithme que dans l'appli (StepDetector.kt) pour que les deux donnent
les mêmes résultats :

1. norme du vecteur (g) moins 1, sur la grille à 30 Hz ;
2. filtre passe-haut puis passe-bas de Butterworth d'ordre 2 (biquads,
   formules RBJ), 0,5–3 Hz, état initial nul, remis à zéro à chaque segment ;
3. pics locaux au-dessus de `seuil_g` ;
4. deux pics à moins de `intervalle_min_s` : on garde le plus haut ;
5. une séquence s'interrompt si deux pics sont séparés de plus de
   `intervalle_max_s` ; une séquence ne compte que si elle atteint
   `pas_min_sequence` pas.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.signal import lfilter


def biquad_coeffs(kind: str, fc: float, fs: float, q: float = 1 / math.sqrt(2)):
    """Coefficients normalisés (b, a) d'un biquad RBJ passe-haut ou passe-bas."""
    w0 = 2 * math.pi * fc / fs
    cosw, sinw = math.cos(w0), math.sin(w0)
    alpha = sinw / (2 * q)
    if kind == "low":
        b = [(1 - cosw) / 2, 1 - cosw, (1 - cosw) / 2]
    elif kind == "high":
        b = [(1 + cosw) / 2, -(1 + cosw), (1 + cosw) / 2]
    else:
        raise ValueError(kind)
    a = [1 + alpha, -2 * cosw, 1 - alpha]
    return np.array(b) / a[0], np.array(a) / a[0]


def bandpass(vm_minus_1: np.ndarray, fs: float, f_lo: float, f_hi: float) -> np.ndarray:
    bh, ah = biquad_coeffs("high", f_lo, fs)
    bl, al = biquad_coeffs("low", f_hi, fs)
    return lfilter(bl, al, lfilter(bh, ah, vm_minus_1))


def detect_steps(t_ms: np.ndarray, xyz_g: np.ndarray, seg: np.ndarray, fs: float,
                 cfg: dict) -> np.ndarray:
    """Renvoie les instants (ms UTC) des pas détectés."""
    p = cfg["pas"]
    vm1 = np.linalg.norm(xyz_g, axis=1) - 1.0
    steps: list[float] = []
    min_dt = p["intervalle_min_s"] * 1000.0
    max_dt = p["intervalle_max_s"] * 1000.0
    min_seq = int(p["pas_min_sequence"])
    thr = p["seuil_g"]
    for sid in np.unique(seg):
        idx = np.flatnonzero(seg == sid)
        if len(idx) < 3:
            continue
        y = bandpass(vm1[idx], fs, p["fc_bas_hz"], p["fc_haut_hz"])
        tt = t_ms[idx]
        # pic en i : y[i] > y[i-1] et y[i] >= y[i+1] et y[i] > seuil
        c = np.flatnonzero((y[1:-1] > y[:-2]) & (y[1:-1] >= y[2:]) & (y[1:-1] > thr)) + 1
        steps.extend(_sequences(tt[c], y[c], min_dt, max_dt, min_seq))
    return np.asarray(steps, dtype=np.float64)


def _sequences(pt: np.ndarray, pa: np.ndarray, min_dt: float, max_dt: float,
               min_seq: int) -> list[float]:
    """Logique séquentielle identique à la version « temps réel » de l'appli."""
    out: list[float] = []
    bout_t: list[float] = []
    bout_a: list[float] = []
    confirmed = False
    for t, a in zip(pt.tolist(), pa.tolist()):
        if bout_t and t - bout_t[-1] < min_dt:
            # période réfractaire : on garde le pic le plus haut
            if a > bout_a[-1]:
                bout_t[-1], bout_a[-1] = t, a
            continue
        if bout_t and t - bout_t[-1] > max_dt:
            bout_t, bout_a, confirmed = [], [], False
        bout_t.append(t)
        bout_a.append(a)
        if confirmed:
            out.append(t)
        elif len(bout_t) >= min_seq:
            out.extend(bout_t)
            confirmed = True
    return out
