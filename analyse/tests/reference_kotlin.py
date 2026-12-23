"""Crée les données de référence du test Kotlin (android/app/src/test/resources).

    cd analyse && python tests/reference_kotlin.py

Un signal simulé d'une dizaine de minutes (marche, assis, coupure, piétinement) et les minutes
attendues, calculées par l'outil d'analyse. ProcessingTest.kt vérifie que le vrai code de
l'appli donne les mêmes valeurs. À relancer si un algorithme partagé change.
"""
import datetime as dt
import gzip
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from acceleroap.classification import minute_max_sd  # noqa: E402
from acceleroap.config import load_config  # noqa: E402
from acceleroap.metriques import compute_day_epochs  # noqa: E402
from acceleroap.pas import detect_steps  # noqa: E402
from acceleroap.simulation import simulate_day  # noqa: E402
from acceleroap.traitement import resample  # noqa: E402

DEST = Path(__file__).resolve().parents[2] / "android/app/src/test/resources"


def build():
    tz = ZoneInfo("Europe/Paris")
    start = dt.datetime(2026, 12, 7, 9, 0, 7, tzinfo=tz)
    plan = [("marche", 3, 108), ("assis_poche", 3, 0), ("pietinement", 2, 72), ("marche_rapide", 2, 126)]
    t, xyz, *_ = simulate_day(np.random.default_rng(12), start, plan=plan)
    xyz = np.round(xyz).astype(int)
    cfg = load_config()
    fs = cfg["signal"]["frequence_hz"]
    r = resample(t, xyz.astype(float), fs, cfg["signal"]["trou_max_s"])
    steps = detect_steps(r.t_ms, r.xyz_g, r.seg, fs, cfg)
    d0 = int(dt.datetime(2026, 12, 7, tzinfo=tz).timestamp() * 1000)
    m = compute_day_epochs(r.t_ms, r.xyz_g, steps, d0, d0 + 86_400_000, cfg).minutes
    m["sd_max"] = minute_max_sd(m)
    m = m[m["n"] > 0]
    sig = "".join(f"{a},{b},{c},{d}\n" for a, (b, c, d) in zip(t, xyz))
    exp = "debut_ms,n,enmo_mg,mad_mg,pas,incl_deg,sd_max_mg\n" + "".join(
        f"{int(x.t_ms)},{int(x.n)},{x.enmo_mg:.4f},{'' if np.isnan(x.mad_mg) else f'{x.mad_mg:.4f}'},{int(x.pas)},{x.incl_deg:.4f},{x.sd_max:.4f}\n" for x in m.itertuples())
    return sig, exp


if __name__ == "__main__":
    DEST.mkdir(parents=True, exist_ok=True)
    sig, exp = build()
    (DEST / "signal_reference.csv.gz").write_bytes(gzip.compress(sig.encode(), mtime=0))
    (DEST / "minutes_reference.csv").write_text(exp, encoding="utf-8")
    print(exp)
