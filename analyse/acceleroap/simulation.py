"""Génération de données simulées au format d'export de l'appli.

Sert à tester l'outil (et à le prendre en main) sans téléphone. Le téléphone
est simulé dans la poche avant du pantalon ; la vérité terrain (nombre de pas,
durées par activité) est écrite dans verite_terrain.csv.
"""
from __future__ import annotations

import datetime as dt
import gzip
import io
import json
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

TZ = "Europe/Paris"

# (activité, durée en minutes, cadence en pas/min)
JOURNEE_TYPE = [
    ("marche", 8, 108), ("bureau_pose", 50, 0), ("assis_poche", 40, 0), ("marche", 4, 95),
    ("debout", 10, 0), ("assis_poche", 60, 0), ("marche_rapide", 6, 124),
    ("assis_poche", 35, 0), ("marche", 15, 104), ("debout", 20, 0), ("assis_poche", 45, 0),
    ("bureau_pose", 30, 0), ("marche", 3, 98), ("assis_poche", 80, 0), ("debout", 12, 0),
    ("marche_rapide", 10, 128), ("course", 3, 162), ("assis_poche", 40, 0), ("marche", 8, 110),
]


def _phone_axes(theta: np.ndarray, s1: int, s2: int):
    """Axes du téléphone (repère monde, z vers le haut) pour une cuisse inclinée de theta."""
    st, ct = np.sin(theta), np.cos(theta)
    z0 = np.zeros_like(theta)
    u = np.stack([z0, st, ct], 1)          # grand axe de la cuisse
    n = np.stack([z0, ct, -st], 1)         # face avant de la cuisse
    lat = np.stack([np.ones_like(theta), z0, z0], 1)
    return -s1 * s2 * lat, s1 * u, s2 * n


def simulate_day(rng: np.random.Generator, start_local: dt.datetime, fs_nom: float = 50.0,
                 bias_mg=(12.0, -8.0, 15.0), gain=(1.01, 0.99, 1.0), plan=None):
    plan = plan or JOURNEE_TYPE
    t_parts, xyz_parts, truth = [], [], []
    hw_t, hw_c = [], []
    hw_cum = float(rng.integers(5000, 50000))
    t_cursor = start_local.timestamp() * 1000.0
    s1, s2 = int(rng.choice([-1, 1])), int(rng.choice([-1, 1]))
    for act, dur, cad in plan:
        n = int(dur * 60 * fs_nom)
        dtj = 1000.0 / fs_nom + rng.normal(0, 1.5, n)
        dtj = np.clip(dtj, 12, 30)
        t = t_cursor + np.cumsum(dtj)
        ts = (t - t[0]) / 1000.0
        a = np.zeros((n, 3))
        if act == "bureau_pose":
            ex, ey, ez = np.eye(3)
            ex, ey, ez = (np.tile(v, (n, 1)) for v in (ex, ey, ez))
            noise = 1.5
        else:
            if act in ("marche", "marche_rapide", "course", "pietinement"):
                f = cad / 60.0
                amp = {"marche": 0.30, "marche_rapide": 0.42, "course": 1.0, "pietinement": 0.175}[act]
                swing = {"marche": 25, "marche_rapide": 30, "course": 40, "pietinement": 8}[act]
                ph = rng.uniform(0, 2 * np.pi)
                jitter = np.cumsum(rng.normal(0, 0.002, n))  # légère variabilité du rythme
                phase = 2 * np.pi * f * ts + ph + jitter
                theta = np.radians(15 + swing * np.sin(phase / 2))
                a[:, 2] = amp * (np.sin(phase) + 0.3 * np.sin(2 * phase + 1.0))
                a[:, 1] = 0.15 * np.sin(phase + 0.5)
                a[:, 0] = 0.06 * np.sin(phase / 2)
                noise = 8.0
            elif act == "debout":
                theta = np.radians(3 + 2 * np.sin(2 * np.pi * 0.2 * ts))
                a[:, 1] = 0.004 * np.sin(2 * np.pi * 0.4 * ts)
                noise = 4.0
            else:  # assis_poche
                # changements de position sur la chaise toutes les 3 à 12 min
                theta_deg = np.full(n, 88 + rng.normal(0, 3))
                tshift = rng.uniform(3, 12) * 60
                while tshift < ts[-1]:
                    theta_deg[ts >= tshift] += rng.normal(0, 6)
                    tshift += rng.uniform(3, 12) * 60
                theta = np.radians(theta_deg + 1.0 * np.sin(2 * np.pi * 0.05 * ts))
                noise = 2.5
                # petits mouvements (agitation) toutes les quelques minutes
                for start in rng.uniform(0, ts[-1], max(1, int(dur / 4))):
                    sel = (ts > start) & (ts < start + 1.5)
                    a[sel, 0] += 0.08 * np.sin(2 * np.pi * 2 * (ts[sel] - start))
            ex, ey, ez = _phone_axes(theta, s1, s2)
        r = np.zeros((n, 3))
        r[:, 2] = 1.0
        r += a
        phone = np.stack([(ex * r).sum(1), (ey * r).sum(1), (ez * r).sum(1)], 1)
        phone = phone * 1000.0 + rng.normal(0, noise, (n, 3))
        phone = (phone + np.asarray(bias_mg)) * np.asarray(gain)
        t_parts.append(t)
        xyz_parts.append(phone)
        nsteps = int(round(cad * dur)) if cad else 0
        truth.append({"activite": act, "debut_ms": int(t[0]), "duree_min": dur,
                      "cadence": cad, "pas": nsteps})
        if nsteps:
            # compteur matériel : erreur de ±3 %, événements toutes les ~5 s
            k = np.arange(0, dur * 60, 5.0)
            inc = nsteps * (1 + rng.normal(0, 0.03)) / len(k)
            for kk in k:
                hw_cum += inc
                hw_t.append(int(t[0] + kk * 1000))
                hw_c.append(round(hw_cum))
        t_cursor = t[-1]
    t = np.concatenate(t_parts).astype(np.int64)
    xyz = np.concatenate(xyz_parts)
    # une coupure de 4 s (le système suspend parfois le capteur)
    cut = rng.integers(len(t) // 3, 2 * len(t) // 3)
    keep = (t < t[cut]) | (t > t[cut] + 4000)
    return t[keep], xyz[keep], truth, np.array(hw_t), np.array(hw_c)


def write_export(dest_zip: Path, participant: str, days: list[tuple], placement="poche_avant"):
    """Écrit une archive identique à celle produite par l'appli."""
    tz = ZoneInfo(TZ)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as zf:
        root = f"AcceleroAP_{participant}"
        meta = {"format_version": 1, "appli": "AccéléroAP", "appli_version": "simulation",
                "plateforme": "simulation", "fabricant": "-", "modele": "simulé",
                "version_os": "-", "participant": participant,
                "emplacement_telephone": placement, "fuseau": TZ, "unites": "mg",
                "convention_axes": "android", "frequence_demandee_hz": 50,
                "export_le": dt.datetime.now(tz).isoformat(timespec="seconds")}
        zf.writestr(f"{root}/meta.json", json.dumps(meta, ensure_ascii=False, indent=2))
        for t, xyz, truth, hw_t, hw_c in days:
            date = dt.datetime.fromtimestamp(t[0] / 1000, tz).date().isoformat()
            # rotation horaire (heure locale) comme dans l'appli
            hours = np.array([dt.datetime.fromtimestamp(x / 1000, tz).hour for x in t[::50]])
            hours = np.repeat(hours, 50)[: len(t)]
            files = []
            for h in np.unique(hours):
                sel = hours == h
                tt, vv = t[sel], np.round(xyz[sel]).astype(int)
                t0 = int(tt[0])
                lines = [f"# acceleroap raw v1 t0_ms={t0} unites=mg\n", "t_ms,x,y,z\n"]
                lines += [f"{a - t0},{b},{c},{d}\n" for a, (b, c, d) in zip(tt, vv)]
                name = f"raw_{t0}.csv.gz"
                zf.writestr(f"{root}/{date}/{name}", gzip.compress("".join(lines).encode()))
                files.append(name)
            sess = {"debut_ms": int(t[0]), "fin_ms": int(t[-1]), "frequence_demandee_hz": 50,
                    "capteur": {"nom": "simulé", "reveil": True}, "fichiers": files}
            zf.writestr(f"{root}/{date}/session_{int(t[0])}.json", json.dumps(sess, indent=2))
            hw = "t_ms,cumul\n" + "".join(f"{a},{b}\n" for a, b in zip(hw_t, hw_c))
            zf.writestr(f"{root}/{date}/pas_compteur.csv", hw)
    dest_zip.write_bytes(buf.getvalue())


def simulate(out_dir: str | Path, n_participants: int = 2, n_days: int = 3, seed: int = 1,
             par_jour: bool = False, premier_participant: int = 1, premier_jour: int = 0):
    """`par_jour=True` : une archive par participant et par jour, nommée comme
    les envois automatiques de l'appli vers le dépôt Nextcloud."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)
    tz = ZoneInfo(TZ)
    truth_rows = []
    base = dt.date(2026, 12, 7)  # un lundi
    for p in range(premier_participant - 1, premier_participant - 1 + n_participants):
        pid = f"P{p + 1:02d}"
        days = []
        for d in range(premier_jour, premier_jour + n_days):
            start = dt.datetime.combine(base + dt.timedelta(days=d),
                                        dt.time(8, int(rng.integers(0, 40))), tzinfo=tz)
            res = simulate_day(rng, start)
            days.append(res)
            for row in res[2]:
                truth_rows.append({"participant": pid, "date": start.date().isoformat(), **row})
        if par_jour:
            for day in days:
                date = dt.datetime.fromtimestamp(day[0][0] / 1000, tz).date().isoformat()
                stamp = dt.datetime.fromtimestamp(day[0][-1] / 1000, tz).strftime("%Y%m%d-%H%M%S")
                write_export(out / f"AcceleroAP_{pid}_{date}_{stamp}.zip", pid, [day])
        else:
            write_export(out / f"AcceleroAP_{pid}_export.zip", pid, days)
    import pandas as pd
    truth = out / "verite_terrain.csv"
    old = pd.read_csv(truth) if truth.exists() else pd.DataFrame()
    pd.concat([old, pd.DataFrame(truth_rows)]).to_csv(truth, index=False)
    return out
