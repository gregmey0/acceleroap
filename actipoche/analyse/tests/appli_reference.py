"""Portage Python, ligne à ligne, des classes temps réel de l'appli Android
(android/app/src/main/java/fr/lapec/actipochelab/Processing.kt).

Sert à vérifier que le traitement « au fil de l'eau » du téléphone donne les
mêmes pas et les mêmes ENMO/MAD par minute que l'outil d'analyse.
"""
from __future__ import annotations

import math


class Biquad:
    def __init__(self, kind: str, fc: float, fs: float):
        q = 1 / math.sqrt(2)
        w0 = 2 * math.pi * fc / fs
        cosw, sinw = math.cos(w0), math.sin(w0)
        alpha = sinw / (2 * q)
        if kind == "low":
            b0, b1, b2 = (1 - cosw) / 2, 1 - cosw, (1 - cosw) / 2
        else:
            b0, b1, b2 = (1 + cosw) / 2, -(1 + cosw), (1 + cosw) / 2
        a0, a1, a2 = 1 + alpha, -2 * cosw, 1 - alpha
        self.b0, self.b1, self.b2 = b0 / a0, b1 / a0, b2 / a0
        self.a1, self.a2 = a1 / a0, a2 / a0
        self.reset()

    def reset(self):
        self.x1 = self.x2 = self.y1 = self.y2 = 0.0

    def process(self, x: float) -> float:
        y = self.b0 * x + self.b1 * self.x1 + self.b2 * self.x2 - self.a1 * self.y1 - self.a2 * self.y2
        self.x2, self.x1 = self.x1, x
        self.y2, self.y1 = self.y1, y
        return y


class Resampler:
    def __init__(self, fs: int, max_gap_ms: float, on_sample, on_gap):
        self.fs, self.max_gap_ms = fs, max_gap_ms
        self.step = 1000.0 / fs
        self.on_sample, self.on_gap = on_sample, on_gap
        self.has_prev = False
        self.t_prev = 0
        self.p = (0.0, 0.0, 0.0)
        self.k_next = 0

    def _start(self, t, x, y, z):
        self.k_next = math.ceil(t * self.fs / 1000.0)
        if self.k_next * self.step == t:
            self.on_sample(float(t), x, y, z)
            self.k_next += 1
        self.has_prev, self.t_prev, self.p = True, t, (x, y, z)

    def add(self, t: int, x: float, y: float, z: float):
        if not self.has_prev:
            self._start(t, x, y, z)
            return
        if t <= self.t_prev:
            return
        if t - self.t_prev > self.max_gap_ms:
            self.on_gap()
            self._start(t, x, y, z)
            return
        dt = t - self.t_prev
        while self.k_next * self.step <= t:
            tg = self.k_next * self.step
            f = (tg - self.t_prev) / dt
            px, py, pz = self.p
            self.on_sample(tg, px + f * (x - px), py + f * (y - py), pz + f * (z - pz))
            self.k_next += 1
        self.t_prev, self.p = t, (x, y, z)


class StepDetector:
    def __init__(self, fs, thr=0.05, f_lo=0.5, f_hi=3.0, min_dt_s=0.25, max_dt_s=2.0,
                 min_seq=4, on_step=None):
        self.hp = Biquad("high", f_lo, fs)
        self.lp = Biquad("low", f_hi, fs)
        self.thr, self.min_dt, self.max_dt = thr, min_dt_s * 1000, max_dt_s * 1000
        self.min_seq = min_seq
        self.on_step = on_step
        self.reset()

    def reset(self):
        self.hp.reset()
        self.lp.reset()
        self.n = 0
        self.y1 = self.y2 = 0.0
        self.t1 = 0.0
        self.bout_t, self.bout_a = [], []
        self.confirmed = False

    def add(self, t: float, vm_minus_1: float):
        y = self.lp.process(self.hp.process(vm_minus_1))
        if self.n >= 2 and self.y1 > self.y2 and self.y1 >= y and self.y1 > self.thr:
            self._peak(self.t1, self.y1)
        self.y2, self.y1, self.t1 = self.y1, y, t
        self.n += 1

    def _peak(self, t, a):
        if self.bout_t and t - self.bout_t[-1] < self.min_dt:
            if a > self.bout_a[-1]:
                self.bout_t[-1], self.bout_a[-1] = t, a
            return
        if self.bout_t and t - self.bout_t[-1] > self.max_dt:
            self.bout_t, self.bout_a, self.confirmed = [], [], False
        self.bout_t.append(t)
        self.bout_a.append(a)
        if self.confirmed:
            self.on_step(t)
        elif len(self.bout_t) >= self.min_seq:
            for tt in self.bout_t:
                self.on_step(tt)
            self.confirmed = True


class MinuteAggregator:
    """Cumuls par minute (ENMO, MAD 6 s, inclinaison, pas), clôture avec 10 s de délai."""

    def __init__(self, fs, on_minute, mad_s=6, delay_ms=10000):
        self.fs, self.mad_s, self.delay = fs, mad_s, delay_ms
        self.on_minute = on_minute
        self.minutes = {}
        self.mad_bin = None
        self.mad_vals = []

    def _m(self, idx):
        if idx not in self.minutes:
            self.minutes[idx] = dict(n=0, enmo=0.0, sx=0.0, sy=0.0, sz=0.0, mad_sum=0.0,
                                     mad_n=0, steps=0, hw=0.0)
        return self.minutes[idx]

    def _close_mad_bin(self):
        if self.mad_bin is None:
            return
        vals = self.mad_vals
        if len(vals) >= 0.8 * self.fs * self.mad_s:
            mean = sum(vals) / len(vals)
            mad = sum(abs(v - mean) for v in vals) / len(vals)
            m = self._m((self.mad_bin * self.mad_s * 1000) // 60000)
            m["mad_sum"] += mad
            m["mad_n"] += 1
        self.mad_bin, self.mad_vals = None, []

    def add_sample(self, t, x, y, z):
        vm = math.sqrt(x * x + y * y + z * z)
        b = int(t // (self.mad_s * 1000))
        if b != self.mad_bin:
            self._close_mad_bin()
            self.mad_bin = b
        self.mad_vals.append(vm)
        m = self._m(int(t // 60000))
        m["n"] += 1
        m["enmo"] += max(vm - 1.0, 0.0)
        m["sx"] += x
        m["sy"] += y
        m["sz"] += z
        self._close_ready(t)

    def gap(self):
        # comme l'outil : une époque MAD de 6 s regroupe tous les échantillons de sa fenêtre
        pass

    def add_step(self, t):
        self._m(int(t // 60000))["steps"] += 1

    def _close_ready(self, t, force=False):
        for idx in sorted(self.minutes):
            if force or t >= (idx + 1) * 60000 + self.delay:
                if not force and self.mad_bin is not None and \
                        (self.mad_bin * self.mad_s * 1000) // 60000 == idx:
                    continue
                m = self.minutes.pop(idx)
                n = m["n"]
                rec = {"debut_ms": idx * 60000, "n": n,
                       "enmo_mg": m["enmo"] / n * 1000 if n else float("nan"),
                       "mad_mg": m["mad_sum"] / m["mad_n"] * 1000 if m["mad_n"] else float("nan"),
                       "pas": m["steps"]}
                if n:
                    mx, my, mz = m["sx"] / n, m["sy"] / n, m["sz"] / n
                    norm = math.sqrt(mx * mx + my * my + mz * mz)
                    rec["incl_deg"] = math.degrees(math.acos(min(1.0, abs(my) / norm))) if norm else float("nan")
                self.on_minute(rec)

    def flush(self):
        self._close_mad_bin()
        self._close_ready(0, force=True)


def run_reference(t_ms, xyz_mg, fs=30, max_gap_ms=1000.0, cfg_pas=None):
    """Traite un signal brut comme le ferait l'appli ; renvoie (minutes, pas)."""
    cfg_pas = cfg_pas or {}
    minutes, steps = [], []
    agg = MinuteAggregator(fs, minutes.append)

    def on_step(t):
        steps.append(t)
        agg.add_step(t)

    det = StepDetector(fs, on_step=on_step, **cfg_pas)

    def on_sample(t, x, y, z):
        agg.add_sample(t, x, y, z)
        det.add(t, math.sqrt(x * x + y * y + z * z) - 1.0)

    def on_gap():
        det.reset()
        agg.gap()

    rs = Resampler(fs, max_gap_ms, on_sample, on_gap)
    for t, (x, y, z) in zip(t_ms.tolist(), (xyz_mg / 1000.0).tolist()):
        rs.add(t, x, y, z)
    agg.flush()
    return minutes, steps
