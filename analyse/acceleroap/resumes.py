"""Résumés journaliers et profil horaire."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from .classification import (LEG, MOD, SED, VIG, classify_enmo, classify_two, mvpa_bouts,
                             posture_minutes, runs)


def intensity_gradient(enmo_mg: np.ndarray, epoch_s: int, width: float, max_mg: float):
    """Rowlands 2018 : pente de la droite log(temps) ~ log(intensité), classes de 25 mg."""
    if enmo_mg.size < 10:
        return math.nan, math.nan, math.nan
    edges = np.arange(0.0, max_mg + width, width)
    idx = np.clip((enmo_mg // width).astype(int), 0, len(edges) - 1)
    counts = np.bincount(idx, minlength=len(edges))
    minutes = counts * epoch_s / 60.0
    mid = edges + width / 2.0
    ok = minutes > 0
    if ok.sum() < 3:
        return math.nan, math.nan, math.nan
    x, y = np.log(mid[ok]), np.log(minutes[ok])
    b, a = np.polyfit(x, y, 1)
    r2 = float(np.corrcoef(x, y)[0, 1] ** 2)
    return float(b), float(a), r2


def mx_metrics(enmo_mg: np.ndarray, epoch_s: int, minutes_list) -> dict:
    """Rowlands 2019 : accélération au-dessus de laquelle sont cumulées les X minutes
    les plus actives (NaN si la durée de port est insuffisante)."""
    out = {}
    s = np.sort(enmo_mg)[::-1]
    per_min = 60 // epoch_s
    for x in minutes_list:
        k = int(x * per_min)
        out[f"M{x}_mg"] = float(s[k - 1]) if 0 < k <= len(s) else math.nan
    return out


def _r(v, nd=1):
    return round(float(v), nd) if v is not None and not (isinstance(v, float) and math.isnan(v)) else v


def summarize_day(m: pd.DataFrame, short: pd.DataFrame, cfg: dict, use_posture: bool) -> tuple[dict, pd.DataFrame]:
    """Calcule les variables journalières. `m` doit contenir les colonnes
    has_data, non_port, periode (booléens), enmo_mg, mad_mg, pas, incl_deg,
    pas_compteur et, si disponibles, counts_vert, counts_vm3."""
    c = cfg
    seuils = c["seuils_enmo"][c["intensite"]["jeu_enmo"]]
    valid = (m["has_data"] & ~m["non_port"] & m["periode"]).to_numpy()
    in_period = m["periode"].to_numpy()
    enmo = m["enmo_mg"].to_numpy(np.float64)
    mad = m["mad_mg"].to_numpy(np.float64)
    pas = m["pas"].to_numpy(np.float64)
    res: dict = {}

    # ---------------------------------------------------------------- durées
    rec = (m["has_data"] & m["periode"]).to_numpy()
    res["duree_enregistree_min"] = int(rec.sum())
    res["duree_port_min"] = int(valid.sum())
    res["duree_non_port_min"] = int((rec & m["non_port"].to_numpy()).sum())
    # minutes enregistrées dans la période mais non classées (non porté ou téléphone posé)
    res["temps_non_porte_total_min"] = int((rec & m["periode"].to_numpy() & ~valid).sum())
    if "telephone_pose" in m:
        res["duree_telephone_pose_min"] = int((rec & m["telephone_pose"].to_numpy()).sum())
    res["pct_port"] = _r(100 * valid.sum() / rec.sum()) if rec.sum() else math.nan
    if rec.any():
        t_rec = m.loc[rec, "t_local"]
        res["debut"] = t_rec.iloc[0].strftime("%H:%M")
        res["fin"] = (t_rec.iloc[-1] + pd.Timedelta(minutes=1)).strftime("%H:%M")
    else:
        res["debut"] = res["fin"] = ""
    # minutes de la période, entre la première et la dernière minute enregistrées, sans
    # données exploitables (le téléphone a cessé d'envoyer des mesures)
    if rec.any():
        i0, i1 = np.flatnonzero(rec)[[0, -1]]
        per = m["periode"].to_numpy()[i0:i1 + 1]
        res["duree_sans_donnees_min"] = int(per.sum() - rec[i0:i1 + 1].sum())
    else:
        res["duree_sans_donnees_min"] = 0
    res["jour_valide"] = bool(valid.sum() >= c["jour_valide"]["port_min_h"] * 60)

    # ---------------------------------------------------------------- volume
    res["enmo_moyen_mg"] = _r(np.nanmean(enmo[valid])) if valid.any() else math.nan
    res["mad_moyen_mg"] = _r(np.nanmean(mad[valid])) if valid.any() else math.nan

    # ---------------------------------------------------------------- intensité ENMO
    cls_min = classify_enmo(np.nan_to_num(enmo, nan=0.0), seuils)
    if c["epoques"]["classification_s"] == 60:
        cls, v_cls, ep = cls_min, valid, 60
    else:
        ep = c["epoques"]["courte_s"]
        per = 60 // ep
        v_cls = np.repeat(valid, per)[: len(short)] & \
            (short["n"].to_numpy() >= 0.5 * c["signal"]["frequence_hz"] * ep)
        cls = classify_enmo(np.nan_to_num(short["enmo_mg"].to_numpy(), nan=0.0), seuils)
    f = ep / 60.0
    for code, nom in ((SED, "sedentaire"), (LEG, "leger"), (MOD, "modere"), (VIG, "vigoureux")):
        res[f"temps_{nom}_min"] = _r(((cls == code) & v_cls).sum() * f)
    res["temps_mvpa_min"] = _r(((cls >= MOD) & v_cls).sum() * f)
    if res["duree_port_min"]:
        res["pct_sedentaire"] = _r(100 * res["temps_sedentaire_min"] / res["duree_port_min"])
        res["pct_leger"] = _r(100 * res["temps_leger_min"] / res["duree_port_min"])
        res["pct_mvpa"] = _r(100 * res["temps_mvpa_min"] / res["duree_port_min"])
    else:
        res["pct_sedentaire"] = res["pct_leger"] = res["pct_mvpa"] = math.nan
    L = int(c["bouts"]["mvpa_min"] * 60 / ep)
    bouts = mvpa_bouts(cls >= MOD, v_cls, L, c["bouts"]["mvpa_tolerance"])
    res["mvpa_en_bouts_min"] = _r(sum(b - a for a, b in bouts) * f)
    res["nb_bouts_mvpa"] = len(bouts)

    # ---------------------------------------------------------------- intensité MAD
    cm = classify_two(np.nan_to_num(mad, nan=0.0), c["seuils_mad"]["modere"],
                      c["seuils_mad"]["vigoureux"])
    res["mad_temps_modere_min"] = int(((cm == MOD) & valid).sum())
    res["mad_temps_vigoureux_min"] = int(((cm == VIG) & valid).sum())
    res["mad_temps_mvpa_min"] = int(((cm >= MOD) & valid).sum())

    # ---------------------------------------------------------------- sédentarité (minutes)
    sed = (cls_min == SED) & valid
    sed_runs = runs(sed)
    lens = np.array([b - a for a, b in sed_runs]) if sed_runs else np.zeros(0)
    res["nb_periodes_sedentaires"] = int(len(lens))
    res["duree_moy_periode_sed_min"] = _r(lens.mean()) if len(lens) else math.nan
    res["plus_longue_periode_sed_min"] = int(lens.max()) if len(lens) else 0
    long_ = c["bouts"]["sed_long_min"]
    res[f"temps_sed_periodes_{long_}min_plus"] = int(lens[lens >= long_].sum()) if len(lens) else 0
    res[f"nb_periodes_sed_{long_}min_plus"] = int((lens >= long_).sum()) if len(lens) else 0
    breaks = sum(1 for a, b in sed_runs if b < len(sed) and valid[b] and not sed[b])
    res["nb_interruptions_sedentarite"] = int(breaks)
    sed_h = sed.sum() / 60.0
    res["interruptions_par_heure_sed"] = _r(breaks / sed_h, 2) if sed_h > 0 else math.nan

    # ---------------------------------------------------------------- pas et cadence
    pas_p = np.where(in_period, pas, 0)
    res["pas_total"] = int(pas_p.sum())
    hw = m["pas_compteur"].to_numpy(np.float64)
    res["pas_compteur_telephone"] = int(np.nansum(np.where(in_period, hw, 0))) \
        if np.isfinite(hw).any() else math.nan
    res["pas_par_heure_port"] = _r(pas_p[valid].sum() / (valid.sum() / 60.0)) \
        if valid.any() else math.nan
    cad = pas_p
    res["cadence_pic_1min"] = int(cad.max()) if len(cad) else 0
    top = np.sort(cad[in_period])[::-1]
    res["cadence_pic_30min"] = _r(top[:30].mean()) if len(top) >= 30 else math.nan
    bands = list(c["cadence"]["bandes"])
    for i, lo in enumerate(bands):
        hi = bands[i + 1] if i + 1 < len(bands) else None
        sel = (cad >= lo) & ((cad < hi) if hi is not None else True) & valid
        name = f"cadence_{lo}_{hi - 1}_min" if hi is not None else f"cadence_{lo}_plus_min"
        res[name] = int(sel.sum())
    cc = classify_two(cad, c["cadence"]["modere"], c["cadence"]["vigoureux"])
    res["cadence_temps_modere_min"] = int(((cc == MOD) & in_period).sum())
    res["cadence_temps_vigoureux_min"] = int(((cc == VIG) & in_period).sum())
    res["cadence_temps_mvpa_min"] = int(((cc >= MOD) & in_period).sum())

    # ---------------------------------------------------------------- profil d'intensité
    ce = c["epoques"]["courte_s"]
    per = 60 // ce
    v_short = np.repeat(valid, per)[: len(short)] & \
        (short["n"].to_numpy() >= 0.5 * c["signal"]["frequence_hz"] * ce)
    e_short = short["enmo_mg"].to_numpy(np.float64)[v_short]
    ig, ig_a, ig_r2 = intensity_gradient(e_short, ce, c["gradient"]["largeur_classe_mg"],
                                         c["gradient"]["max_mg"])
    res["intensity_gradient"] = _r(ig, 3)
    res["intensity_gradient_ordonnee"] = _r(ig_a, 3)
    res["intensity_gradient_r2"] = _r(ig_r2, 3)
    for k, v in mx_metrics(e_short, ce, c["mx"]["minutes"]).items():
        res[k] = _r(v)

    # ---------------------------------------------------------------- posture
    if use_posture:
        post = posture_minutes(m["incl_deg"].to_numpy(np.float64), pas,
                               c["posture"]["inclinaison_assis_deg"])
        res["temps_assis_min"] = int(((post == 1) & valid).sum())
        res["temps_debout_marche_min"] = int(((post == 0) & valid).sum())
        # debout sans bouger : cuisse verticale et intensité sédentaire (ENMO sous le seuil léger)
        res["temps_debout_immobile_min"] = int(((post == 0) & valid & (cls_min == SED)).sum())
        res["temps_sed_assis_min"] = int(((post == 1) & valid & (cls_min == SED)).sum())
        trans = 0
        for i in range(1, len(post)):
            if valid[i] and valid[i - 1] and post[i - 1] == 1 and post[i] == 0:
                trans += 1
        res["nb_passages_assis_debout"] = trans
        m["posture"] = np.where(valid, post, -1)
    # ---------------------------------------------------------------- counts
    if "counts_vm3" in m and m["counts_vm3"].notna().any():
        vm3 = m["counts_vm3"].to_numpy(np.float64)
        vert = m["counts_vert"].to_numpy(np.float64)
        ok = valid & np.isfinite(vm3)
        k = c["comptes"]
        res["counts_vm3_moyen_cpm"] = _r(np.mean(vm3[ok])) if ok.any() else math.nan
        res["sasaki_modere_min"] = int(((vm3 >= k["sasaki_modere"]) & (vm3 < k["sasaki_vigoureux"]) & ok).sum())
        res["sasaki_vigoureux_min"] = int(((vm3 >= k["sasaki_vigoureux"]) & ok).sum())
        okv = valid & np.isfinite(vert)
        res["troiano_sedentaire_min"] = int(((vert < k["troiano_sed"]) & okv).sum())
        res["troiano_modere_min"] = int(((vert >= k["troiano_modere"]) & (vert < k["troiano_vigoureux"]) & okv).sum())
        res["troiano_vigoureux_min"] = int(((vert >= k["troiano_vigoureux"]) & okv).sum())

    # colonnes de travail utiles pour les fichiers par minute
    m["classe_enmo"] = np.where(valid, cls_min, -1)
    m["classe_mad"] = np.where(valid, cm, -1)
    m["valide"] = valid
    return res, m


def hourly_profile(m: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    valid = m["valide"].to_numpy()
    h = m["t_local"].dt.hour
    df = pd.DataFrame({
        "heure": h,
        "minutes_portees": valid.astype(int),
        "pas": np.where(m["periode"], m["pas"], 0),
        "enmo_mg": np.where(valid, m["enmo_mg"], np.nan),
        "mvpa_min": ((m["classe_enmo"] >= MOD) & valid).astype(int),
        "sedentaire_min": ((m["classe_enmo"] == SED) & valid).astype(int),
    })
    g = df.groupby("heure").agg(minutes_portees=("minutes_portees", "sum"), pas=("pas", "sum"),
                                enmo_moyen_mg=("enmo_mg", "mean"), mvpa_min=("mvpa_min", "sum"),
                                sedentaire_min=("sedentaire_min", "sum")).reset_index()
    g["enmo_moyen_mg"] = g["enmo_moyen_mg"].round(1)
    return g[(g["minutes_portees"] > 0) | (g["pas"] > 0)]
