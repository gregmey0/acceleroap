"""Vérifie que le traitement temps réel (portage de l'appli) = outil d'analyse."""
import sys, time
from pathlib import Path
import numpy as np
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from acceleroap.config import load_config
from acceleroap.lecture import read_export, concat_raw
from acceleroap.traitement import resample
from acceleroap.pas import detect_steps
from acceleroap.metriques import compute_day_epochs
from appli_reference import run_reference

def main(zip_path):
    cfg = load_config()
    exp = read_export(zip_path)[0]
    date = sorted(exp.days)[0]
    t, xyz = concat_raw(exp.days[date])
    print(f"{len(t)} échantillons bruts, {(t[-1]-t[0])/3.6e6:.1f} h")
    t0 = time.time()
    mins, steps_ref = run_reference(t, xyz)
    print(f"référence temps réel : {time.time()-t0:.1f} s, {len(steps_ref)} pas")
    r = resample(t, xyz, 30, 1.0)
    steps = detect_steps(r.t_ms, r.xyz_g, r.seg, 30, cfg)
    print(f"outil : {len(steps)} pas")
    day0 = (int(t[0]) // 86400000) * 86400000
    de = compute_day_epochs(r.t_ms, r.xyz_g, steps, day0, day0 + 86400000, cfg)
    ref = pd.DataFrame(mins)
    ref["mi"] = ((ref["debut_ms"] - day0) // 60000).astype(int)
    m = de.minutes.iloc[ref["mi"]].reset_index(drop=True)
    d_enmo = np.nanmax(np.abs(ref["enmo_mg"].to_numpy() - m["enmo_mg"].to_numpy()))
    d_mad = np.nanmax(np.abs(ref["mad_mg"].to_numpy() - m["mad_mg"].to_numpy()))
    d_pas = np.abs(ref["pas"].to_numpy() - m["pas"].to_numpy()).max()
    d_incl = np.nanmax(np.abs(ref["incl_deg"].to_numpy() - m["incl_deg"].to_numpy()))
    n_diff_steps = len(set(np.round(steps_ref, 3)) ^ set(np.round(steps, 3)))
    print(f"écart max ENMO {d_enmo:.2e} mg | MAD {d_mad:.2e} mg | incl {d_incl:.2e}° | pas/min {d_pas} | instants de pas différents : {n_diff_steps}")
    assert d_enmo < 1e-3 and d_mad < 1e-3 and d_pas == 0 and n_diff_steps == 0
    print("OK : appli et outil identiques")

if __name__ == "__main__":
    main(sys.argv[1])
