"""Chaîne d'analyse complète : exports de l'appli -> tableaux et rapports."""
from __future__ import annotations

import datetime as dt
import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from . import __version__
from .classification import minute_max_sd, noise_floor, nonwear_minutes, phone_down_minutes
from .comptes import AGCOUNTS_OK, counts_per_minute
from .lecture import concat_raw, find_exports, merge_exports, read_export
from .metriques import compute_day_epochs, hw_steps_per_minute
from .pas import detect_steps
from .resumes import hourly_profile, summarize_day
from .traitement import Calibration, fit_calibration, resample, still_windows


@dataclass
class ParticipantResult:
    participant: str
    meta: dict
    days: list[dict] = field(default_factory=list)
    minutes: dict[str, pd.DataFrame] = field(default_factory=dict)
    hourly: list[pd.DataFrame] = field(default_factory=list)
    calibration: Calibration | None = None
    noise_floor_mg: float = float("nan")
    messages: list[str] = field(default_factory=list)


def _day_bounds(date: str, tz: ZoneInfo) -> tuple[int, int]:
    d = dt.date.fromisoformat(date)
    start = dt.datetime.combine(d, dt.time(0, 0), tzinfo=tz)
    end = dt.datetime.combine(d + dt.timedelta(days=1), dt.time(0, 0), tzinfo=tz)
    return int(start.timestamp() * 1000), int(end.timestamp() * 1000)


def _period_mask(t_local: pd.Series, cfg: dict) -> np.ndarray:
    p = cfg["periode"]
    if p["mode"] == "enregistrement":
        return np.ones(len(t_local), bool)
    h1, m1 = map(int, p["debut"].split(":"))
    h2, m2 = map(int, p["fin"].split(":"))
    mod = t_local.dt.hour * 60 + t_local.dt.minute
    return ((mod >= h1 * 60 + m1) & (mod < h2 * 60 + m2)).to_numpy()


def _use_posture(meta: dict, cfg: dict) -> bool:
    a = cfg["posture"]["active"]
    if a is True or a == "oui":
        return True
    if a is False or a == "non":
        return False
    return str(meta.get("emplacement_telephone", "")).lower() == "poche_avant"


def analyse_participant(exp, cfg: dict, log=print, *, keep_short=False) -> ParticipantResult:
    meta = exp.meta
    pid = exp.participant
    tz = ZoneInfo(meta.get("fuseau") or "Europe/Paris")
    fs = cfg["signal"]["frequence_hz"]
    res = ParticipantResult(pid, meta)
    is_cwa = meta.get("source_capteur") in ("Axivity CWA", "ActiGraph GT3X")
    if keep_short:
        res.short_epochs = {}
    use_post = not is_cwa and _use_posture(meta, cfg)
    if is_cwa:
        log(f"{pid} · {meta['source_capteur']} · heures du capteur · seuils {cfg['intensite']['jeu_enmo']} · nuits incluses si période complète")
        res.messages.append(f"Ceinture · correction de {meta.get('correction_s',0)} s sur les heures du capteur. Faible activité incluant le sommeil éventuel. Pas exploratoires.")

    gaps = meta.get("interruptions_cwa", []) if is_cwa else []
    if gaps:
        msg = (f"{len(gaps)} interruption(s) CWA · {meta['interruption_s']:.2f} s "
               f"({meta['interruption_pct']:.3f} % du fichier). Minutes touchées exclues.")
        log(msg)
        res.messages.append(msg)

    # ---- passe 1 : rééchantillonnage de chaque jour + fenêtres immobiles
    resampled = {}
    windows = []
    for date in sorted(exp.days):
        day = exp.days[date]
        t, xyz = concat_raw(day)
        if gaps and len(t):
            # Retirer toute minute touchée avant calibration, filtrage et calcul des pas.
            # Une même minute peut contenir plusieurs interruptions.
            keep = np.ones(len(t), dtype=bool)
            for start, stop in gaps:
                a, b = np.searchsorted(t, [math.floor(start/60000)*60000, math.ceil(stop/60000)*60000])
                keep[a:b] = False
            if not keep.all():
                t, xyz = t[keep], xyz[keep]
        if len(t) < fs * 60:
            res.messages.append(f"{date} : moins d'une minute de données, jour ignoré")
            continue
        limit = cfg["signal"]["trou_max_s"]
        r = resample(t, xyz, fs, min(1.0, limit) if gaps else limit)
        resampled[date] = r
        del t, xyz
        if cfg["signal"]["autocalibration"]:
            windows.append(still_windows(r))
    cal = fit_calibration(np.concatenate(windows) if windows else np.zeros((0, 3)))
    if not cfg["signal"]["autocalibration"]:
        cal.applied, cal.reason = False, "désactivée"
    res.calibration = cal

    # ---- passe 2 : époques de chaque jour
    epochs = {}
    for date, r in resampled.items():
        xyz = cal.apply(r.xyz_g)
        steps = detect_steps(r.t_ms, xyz, r.seg, fs, cfg)
        d0, d1 = _day_bounds(date, tz)
        epochs[date] = (xyz, compute_day_epochs(r.t_ms, xyz, steps, d0, d1, cfg), d0, d1)
    # bruit du capteur (pour la règle « téléphone posé »), estimé sur tous les jours
    if epochs:
        sds = np.concatenate([minute_max_sd(e[1].minutes) for e in epochs.values()])
        has = np.concatenate([e[1].minutes["has_data"].to_numpy() for e in epochs.values()])
        floor = noise_floor(sds, has)
    else:
        floor = float("nan")
    res.noise_floor_mg = floor

    # ---- passe 3 : classification et résumés
    for date, r in resampled.items():
        day = exp.days[date]
        xyz, de, d0, d1 = epochs[date]
        m = de.minutes
        m["t_local"] = pd.to_datetime(m["t_ms"], unit="ms", utc=True).dt.tz_convert(tz)
        m["telephone_pose"] = False if is_cwa else phone_down_minutes(m, cfg, floor)
        m["non_port_general"] = nonwear_minutes(m, cfg)
        m["non_port"] = m["non_port_general"].to_numpy() | m["telephone_pose"].to_numpy()
        m["periode"] = _period_mask(m["t_local"], cfg)
        m["pas_compteur"] = hw_steps_per_minute(day.hw_steps, d0, de.n_minutes)
        if cfg["comptes"]["actif"] and AGCOUNTS_OK:
            cnt = counts_per_minute(r.t_ms, xyz, r.seg, fs, d0, de.n_minutes)
            if cnt is not None:
                m["counts_vert"], m["counts_vm3"] = cnt
        summary, m = summarize_day(m, de.short, cfg, use_post)

        # comparaison avec les calculs faits par le téléphone
        pas_appli = math.nan
        ep = day.epochs_phone
        if ep is not None and not ep.empty and "pas" in ep.columns and "debut_ms" in ep.columns:
            sel = (ep["debut_ms"] >= d0) & (ep["debut_ms"] < d1)
            if cfg["periode"]["mode"] == "horaires":
                loc = pd.to_datetime(ep.loc[sel, "debut_ms"], unit="ms", utc=True).dt.tz_convert(tz)
                keep = _period_mask(loc, cfg)
                pas_appli = int(ep.loc[sel, "pas"].to_numpy()[keep].sum())
            else:
                pas_appli = int(ep.loc[sel, "pas"].sum())

        dt_date = dt.date.fromisoformat(date)
        row = {
            "participant": pid,
            "date": date,
            "jour_semaine": ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi",
                             "dimanche"][dt_date.weekday()],
            **summary,
            "pas_calcules_par_appli": pas_appli,
            "frequence_brute_hz": round(r.fs_raw_median, 1),
            "nb_interruptions_signal": r.n_gaps,
            "nb_sessions": len({s.get("debut_ms") for s in day.sessions}) or math.nan,
            **_reliability(day.sessions, meta),
        }
        gap = _gap_minutes_in_sessions(m, day.sessions)
        if gap is not None:
            row["duree_sans_donnees_min"] = gap
        if is_cwa:
            row.update(source_capteur=meta["source_capteur"], seuils_enmo=cfg["intensite"]["jeu_enmo"],
                       duree_telephone_pose_min=math.nan)
        if keep_short:
            res.short_epochs[date] = de.short[["n","enmo_mg"]].copy()
        res.days.append(row)
        res.minutes[date] = m
        hp = hourly_profile(m, cfg)
        hp.insert(0, "date", date)
        hp.insert(0, "participant", pid)
        res.hourly.append(hp)
        log(f"  {pid} {date} : {row['duree_port_min']} min portées, {row['pas_total']} pas, "
            f"MVPA {row['temps_mvpa_min']} min")
    return res


# --------------------------------------------------------------------------- sorties
MINUTE_COLUMNS = ["t_local", "has_data", "non_port", "telephone_pose", "periode", "valide", "enmo_mg", "mad_mg",
                  "pas", "pas_compteur", "incl_deg", "classe_enmo", "classe_mad", "posture",
                  "counts_vert", "counts_vm3"]


def participant_summary(days: pd.DataFrame) -> pd.DataFrame:
    """Moyenne des jours valides par participant (variables numériques)."""
    if days.empty:
        return days
    valid = days[days["jour_valide"]]
    num = valid.select_dtypes(include="number").columns
    g = valid.groupby("participant")[list(num)].mean().round(2)
    g.insert(0, "nb_jours_valides", valid.groupby("participant").size())
    allp = days.groupby("participant").size().rename("nb_jours_enregistres")
    g = allp.to_frame().join(g, how="left")
    return g.reset_index()


def run_analysis(input_path: str | Path, out_dir: str | Path, cfg: dict, log=print, *, batches=None) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if batches is None:
        paths = find_exports(input_path)
        if not paths:
            raise SystemExit(f"Aucun export trouvé dans {input_path}")
        exports = []
        for p in paths:
            exports.extend(read_export(p))
        merged = merge_exports(exports)
        log(f"{len(paths)} export(s), {len(merged)} participant(s)")
        batches_iter = sorted(merged.items())
    else:
        batches_iter = batches
    if cfg["comptes"]["actif"] and not AGCOUNTS_OK:
        log("  (counts ActiGraph non calculés : paquet « agcounts » non installé)")

    all_days, all_hourly, results = [], [], []
    for pid, exp in batches_iter:
        r = analyse_participant(exp, cfg, log, keep_short=batches is not None)
        if batches is not None and not r.days:
            raise ValueError(f"{pid} · aucune minute exploitable dans cet appareil.")
        results.append(r)
        pdir = out / "participants" / _safe(pid)
        pdir.mkdir(parents=True, exist_ok=True)
        for date, m in r.minutes.items():
            cols = [c for c in MINUTE_COLUMNS if c in m.columns]
            mm = m.loc[m["has_data"] | (m["pas"] > 0), cols].copy()
            mm["t_local"] = mm["t_local"].dt.strftime("%Y-%m-%d %H:%M")
            mm.rename(columns={"t_local": "minute"}).to_csv(pdir / f"minutes_{date}.csv",
                                                            index=False)
        all_days.extend(r.days)
        all_hourly.extend(r.hourly)
        cal = r.calibration
        (pdir / "qualite.json").write_text(json.dumps({
            "participant": pid,
            "meta": r.meta,
            "calibration": {
                "appliquee": bool(cal.applied), "offset_g": cal.offset.round(4).tolist(),
                "gain": cal.scale.round(4).tolist(),
                "erreur_avant_mg": None if math.isnan(cal.error_before_mg) else round(cal.error_before_mg, 2),
                "erreur_apres_mg": None if math.isnan(cal.error_after_mg) else round(cal.error_after_mg, 2),
                "nb_fenetres": cal.n_windows, "remarque": cal.reason},
            "bruit_capteur_mg": None if math.isnan(r.noise_floor_mg) else round(r.noise_floor_mg, 2),
            "messages": r.messages,
        }, ensure_ascii=False, indent=2), encoding="utf-8")

    days_df = pd.DataFrame(all_days)
    hourly_df = pd.concat(all_hourly, ignore_index=True) if all_hourly else pd.DataFrame()
    part_df = participant_summary(days_df)
    days_df.to_csv(out / "synthese_jours.csv", index=False)
    part_df.to_csv(out / "synthese_participants.csv", index=False)
    hourly_df.to_csv(out / "profil_horaire.csv", index=False)
    (out / "parametres_utilises.json").write_text(
        json.dumps({"version_outil": __version__, "date_analyse": dt.datetime.now().isoformat(
            timespec="seconds"), "configuration": cfg}, ensure_ascii=False, indent=2),
        encoding="utf-8")

    if cfg["sorties"]["excel"]:
        from .dictionnaire import dictionary_frame
        with pd.ExcelWriter(out / "synthese.xlsx") as xw:
            days_df.to_excel(xw, sheet_name="jours", index=False)
            part_df.to_excel(xw, sheet_name="participants", index=False)
            hourly_df.to_excel(xw, sheet_name="profil_horaire", index=False)
            dictionary_frame(cfg).to_excel(xw, sheet_name="dictionnaire", index=False)
    if cfg["sorties"]["rapport_html"]:
        from .rapport import write_reports
        write_reports(results, out, cfg)
    try:
        from .explorateur import find_participants_file, read_participants, write_explorer
        info = read_participants(cfg["sorties"].get("fichier_participants") or find_participants_file(out, input_path))
        from .explorateur import minutes_from_results
        write_explorer(days_df, hourly_df, out / "explorateur.html", cfg, info,
                       minutes=minutes_from_results(results))
        log(f"Explorateur des données : {out / 'explorateur.html'}")
    except Exception as e:  # noqa: BLE001
        log(f"Explorateur non créé : {e}")
    log(f"Résultats écrits dans {out}")
    return {"jours": days_df, "participants": part_df, "horaire": hourly_df, "resultats": results}


def _gap_minutes_in_sessions(m, sessions: list[dict]):
    """Minutes sans données pendant les enregistrements lancés par le participant.

    Une session arrêtée normalement va de son début à sa fin ; une session fermée par le
    téléphone (fin absente) court jusqu'au début de la session suivante (reprise) ou jusqu'à
    la dernière donnée. Le temps entre un arrêt volontaire et un nouveau démarrage n'est
    donc pas compté comme perdu.
    """
    ss = sorted({s.get("debut_ms"): s for s in sessions if s.get("debut_ms")}.values(),
                key=lambda s: s["debut_ms"])
    if not ss or "t_ms" not in m:
        return None
    t = m["t_ms"].to_numpy()
    rec = m["has_data"].to_numpy(bool)
    per = m["periode"].to_numpy(bool)
    last = int(t[rec].max()) + 60_000 if rec.any() else 0
    inside = np.zeros(len(m), bool)
    for i, s in enumerate(ss):
        a = int(s["debut_ms"])
        b = s.get("fin_ms") or (ss[i + 1]["debut_ms"] if i + 1 < len(ss) else last)
        inside |= (t >= a) & (t + 60_000 <= int(b))
    return int((inside & per & ~rec).sum())


def _reliability(sessions: list[dict], meta: dict) -> dict:
    """Réglages du téléphone et relances notés par l'appli (version 1.2 et suivantes)."""
    uniq = {s.get("debut_ms"): s for s in sessions}.values()
    etats = [s["etat_telephone"] for s in uniq if isinstance(s.get("etat_telephone"), dict)]
    etat = etats[0] if etats else (meta.get("etat_telephone") or {})
    out: dict = {}
    if "optimisation_batterie_retiree" in etat:
        out["optimisation_batterie_retiree"] = bool(etat["optimisation_batterie_retiree"])
    if "reglages_marque_total" in etat:
        out["reglages_marque_coches"] = f"{len(etat.get('reglages_marque_coches', []))}/{etat['reglages_marque_total']}"
    test = etat.get("dernier_test") or {}
    if test:
        out["dernier_test_reussi"] = bool(test.get("reussi"))
        out["dernier_test_couverture_pct"] = round(100 * float(test.get("couverture", 0)), 1)
    if any("relances_capteur" in s for s in uniq):
        out["relances_capteur"] = int(sum(int(s.get("relances_capteur", 0)) for s in uniq))
        out["reprises_apres_fermeture"] = int(sum(bool(s.get("reprise_apres_fermeture")) for s in uniq))
    return out


def _safe(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name) or "participant"

