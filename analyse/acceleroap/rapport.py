"""Rapports HTML (un par participant + une page d'accueil)."""
from __future__ import annotations

import base64
import html
import io
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

COLORS = {-1: "#d9d9d9", "pose": "#9e9e9e", 0: "#8fa8c8", 1: "#f2c14e", 2: "#f08a4b", 3: "#c0392b"}
POSTURE_COLORS = {"assis": "#4f5d75", "debout": "#b8a9d9", "mouvement": "#7fb77e"}
POSTURE_LABELS = {"assis": "assis", "debout": "debout immobile", "mouvement": "en mouvement"}
LABELS = {0: "sédentaire", 1: "léger", 2: "modéré", 3: "vigoureux", -1: "non porté", "pose": "téléphone posé"}
EXPLICATION = (
    "Seules les minutes <b>portées</b> sont classées : sédentaire + léger + modéré + vigoureux = temps porté. "
    "<b>Non porté</b> : le téléphone était immobile (règle de non-port) ; <b>téléphone posé</b> : posé sur un "
    "meuble. <b>Blanc</b> : aucune donnée reçue (moins de la moitié des mesures attendues dans la minute) ; "
    "sur la courbe d'ENMO, ces minutes incomplètes apparaissent en gris clair et ne sont pas comptées. "
    "La bande de posture (si le téléphone est en poche avant) distingue, parmi les minutes sédentaires, "
    "la position assise de la station debout immobile.")

KEY_VARS = [
    ("date", "Date"), ("jour_semaine", "Jour"), ("debut", "Début"), ("fin", "Fin"),
    ("duree_enregistree_min", "Enregistré (min)"), ("duree_sans_donnees_min", "Sans données (min)"),
    ("duree_non_port_min", "Non porté (min)"), ("duree_port_min", "Porté (min)"), ("jour_valide", "Valide"), ("pas_total", "Pas"),
    ("pas_compteur_telephone", "Pas (podomètre tél.)"), ("enmo_moyen_mg", "ENMO (mg)"),
    ("temps_sedentaire_min", "Sédentaire (min)"), ("temps_leger_min", "Léger (min)"),
    ("temps_mvpa_min", "MVPA (min)"), ("mvpa_en_bouts_min", "MVPA par périodes ≥ 10 min (min)"),
    ("plus_longue_periode_sed_min", "Plus longue période sédentaire (min)"),
    ("nb_interruptions_sedentarite", "Interruptions de sédentarité"),
    ("cadence_pic_30min", "Cadence des 30 min les plus actives (pas/min)"), ("intensity_gradient", "Intensity gradient"),
    ("M30_mg", "Seuil atteint pendant 30 min (M30, mg)"), ("temps_assis_min", "Assis (min)"),
    ("temps_debout_immobile_min", "Debout immobile (min)"),
]

BRAND = '<header><svg width="48" height="48" aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" rx="23" fill="#161B42"/><path fill="#FFF9F1" d="M44 31 Q48 17 56 26 L77.5 69 C81 77 70 82 66.8 75 L49 39 Z"/><path fill="#31F2C2" d="M20.5 69 L42 27 Q47.7 18.3 56 25.7 L30.7 75 C27 82 16 77.8 20.5 69 Z"/><path fill="#31F2C2" d="M38 61 L72 43.7 C80 39.5 81 46.5 75 48.6 Z"/><path fill="#FF830F" d="M63 26.5 A7.35 7.35 0 1 0 77.7 26.5 A7.35 7.35 0 1 0 63 26.5 Z"/></svg><b>ActiPoche <span>LAB</span></b>Rapports de mesure</header>'
CSS = """
body{font-family:system-ui,-apple-system,'Segoe UI',sans-serif;margin:24px auto;max-width:1100px;
color:#222;padding:0 16px;line-height:1.5}
h1{font-size:24px;margin-bottom:4px}h2{font-size:19px;margin-top:32px;border-bottom:1px solid #ddd;
padding-bottom:4px}h3{font-size:16px;margin-top:24px}
table{border-collapse:collapse;font-size:13px;margin:8px 0;width:100%}
th,td{border:1px solid #ddd;padding:4px 6px;text-align:right}th{background:#f4f4f4}
td:first-child,th:first-child{text-align:left}
.muted{color:#666;font-size:13px}.warn{color:#a04000}
img{max-width:100%}.legend span{display:inline-block;padding:2px 8px;margin-right:6px;
border-radius:6px;font-size:12px}
body{background:#f5f6fb;color:#161b42;font-family:"Segoe UI",system-ui,sans-serif}
header{background:#161b42;color:#fff;border-radius:16px;display:flex;align-items:center;padding:10px 14px;gap:12px;flex-wrap:wrap}
header b{font-size:20px;margin-right:auto}header span{font-size:14px;color:#31f2c2}
a{color:#00695f}h1{letter-spacing:-.6px;font-size:28px}h2{border-left:4px solid #ff830f;padding:0 12px;border-bottom:0}
table{display:block;overflow:auto;background:white;border-radius:12px;max-width:100%;width:fit-content}
th{background:#e1f6f1}th,td{padding:8px 10px;border-color:#e0e5f1}
img{border-radius:14px}li{padding:6px 0}
@media print{body{background:white;margin:0;font-size:10pt}header{print-color-adjust:exact}img{break-inside:avoid}h2,h3{break-after:avoid}}
"""


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _fmt(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (bool, np.bool_)):
        return "oui" if v else "non"
    if isinstance(v, float):
        if math.isnan(v):
            return "–"
        return f"{v:.3f}" if abs(v) < 1 and v != 0 else (f"{v:.0f}" if v == int(v) else f"{v:.1f}")
    return html.escape(str(v))


def _day_figure(m: pd.DataFrame, date: str) -> str:
    sub = m[m["has_data"] | (m["pas"] > 0)]
    if sub.empty:
        return ""
    t0 = sub["t_local"].iloc[0] - pd.Timedelta(minutes=15)
    t1 = sub["t_local"].iloc[-1] + pd.Timedelta(minutes=15)
    w = m[(m["t_local"] >= t0) & (m["t_local"] <= t1)]
    x = w["t_local"].dt.tz_localize(None)
    has_post = "posture" in w and (w["posture"].fillna(-1).to_numpy() >= 0).any()
    if has_post:
        fig, (a0, ap, a1, a2) = plt.subplots(4, 1, figsize=(11, 4.9), sharex=True,
                                             gridspec_kw={"height_ratios": [0.35, 0.35, 2, 1]})
    else:
        fig, (a0, a1, a2) = plt.subplots(3, 1, figsize=(11, 4.6), sharex=True,
                                         gridspec_kw={"height_ratios": [0.35, 2, 1]})
    width = 1 / 1440
    has = w["has_data"].to_numpy()
    nw = w["non_port"].to_numpy() & has
    pose = w["telephone_pose"].to_numpy() & has if "telephone_pose" in w else np.zeros(len(w), bool)
    cls = w["classe_enmo"].to_numpy()
    # bandeau : classe d'intensité de chaque minute
    ribbon = []
    for c, h, n, p_ in zip(cls, has, nw, pose):
        if not h:
            ribbon.append("#ffffff")
        elif p_:
            ribbon.append(COLORS["pose"])
        elif n:
            ribbon.append(COLORS[-1])
        else:
            ribbon.append(COLORS.get(int(c), "#ffffff"))
    a0.bar(x, 1, width=width, color=ribbon, align="edge")
    a0.set_yticks([])  # remplacé par une étiquette si la bande de posture est présente
    a0.set_ylim(0, 1)
    a0.set_title(date, loc="left", fontsize=11)
    if has_post:
        post = w["posture"].fillna(-1).to_numpy()
        pcol = []
        for p_, c in zip(post, cls):
            if p_ == 1:
                pcol.append(POSTURE_COLORS["assis"])
            elif p_ == 0:
                pcol.append(POSTURE_COLORS["debout"] if int(c) == 0 else POSTURE_COLORS["mouvement"])
            else:
                pcol.append("#ffffff")
        ap.bar(x, 1, width=width, color=pcol, align="edge")
        ap.set_yticks([0.5])
        ap.set_yticklabels(["posture"], fontsize=8)
        ap.set_ylim(0, 1)
        ap.spines[["top", "right", "left", "bottom"]].set_visible(False)
        a0.set_yticks([0.5])
        a0.set_yticklabels(["intensité"], fontsize=8)
    enmo = np.nan_to_num(w["enmo_mg"].to_numpy(), nan=0.0)
    bar_cols = [COLORS.get(int(c), "#ffffff") if h and not n else "#cccccc"
                for c, h, n in zip(cls, has, nw)]
    a1.bar(x, np.clip(enmo, 0, 600), width=width, color=bar_cols, align="edge")
    a1.set_ylabel("ENMO (mg)")
    top = np.nanpercentile(enmo[has], 99.5) * 1.2 if has.any() else 100
    a1.set_ylim(0, max(100, min(600, top)))
    a2.bar(x, w["pas"], width=width, color="#007669", align="edge")
    a2.set_ylabel("pas/min")
    a2.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    for a in (a0, a1, a2):
        a.spines[["top", "right"]].set_visible(False)
    a0.spines[["left", "bottom"]].set_visible(False)
    a0.tick_params(axis="x", length=0)
    if has_post:
        ap.tick_params(axis="x", length=0)
    fig.tight_layout()
    return _png(fig)


def _hourly_figure(hp: pd.DataFrame) -> str:
    if hp.empty:
        return ""
    g = hp.groupby("heure")[["pas", "mvpa_min", "sedentaire_min"]].mean()
    fig, ax = plt.subplots(figsize=(11, 2.8))
    ax.bar(g.index, g["pas"], color="#007669")
    ax.set_xlabel("heure")
    ax.set_ylabel("pas (moyenne)")
    ax.set_xticks(range(int(g.index.min()), int(g.index.max()) + 1))
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    return _png(fig)


def _participant_html(r, cfg: dict) -> str:
    meta = r.meta
    days = pd.DataFrame(r.days)
    out = [f"<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
           f"<title>ActiPoche Lab – {html.escape(r.participant)}</title><style>{CSS}</style></head><body>{BRAND}"]
    out.append(f"<h1>Participant {html.escape(r.participant)}</h1>")
    out.append("<p class='muted'>"
               f"Téléphone : {html.escape(str(meta.get('fabricant', '')))} "
               f"{html.escape(str(meta.get('modele', '')))} · "
               f"Emplacement déclaré : {html.escape(str(meta.get('emplacement_telephone', 'non renseigné')))} · "
               f"Seuils ENMO : {html.escape(cfg['intensite']['jeu_enmo'])} · "
               f"Période : {html.escape(cfg['periode']['mode'])}</p>")
    etat = meta.get("etat_telephone") or {}
    if etat:
        test = etat.get("dernier_test") or {}
        bits = [f"optimisation de batterie retirée : {'oui' if etat.get('optimisation_batterie_retiree') else 'non'}"]
        if "reglages_marque_total" in etat:
            bits.append(f"réglages de la marque cochés : {len(etat.get('reglages_marque_coches', []))}"
                        f"/{etat['reglages_marque_total']}")
        if test:
            bits.append(f"dernier test de fiabilité : {'réussi' if test.get('reussi') else 'échoué'} "
                        f"({100 * float(test.get('couverture', 0)):.0f} % du temps couvert sur "
                        f"{test.get('duree_min', '?')} min)")
        else:
            bits.append("aucun test de fiabilité")
        cls_ = "muted" if etat.get("optimisation_batterie_retiree") and test.get("reussi") else "warn"
        out.append(f"<p class='{cls_}'>Réglages du téléphone : {html.escape(' · '.join(bits))}</p>")
    cal = r.calibration
    if cal is not None:
        txt = (f"appliquée (erreur {cal.error_before_mg:.1f} → {cal.error_after_mg:.1f} mg, "
               f"{cal.n_windows} fenêtres)" if cal.applied else f"non appliquée : {cal.reason}")
        out.append(f"<p class='muted'>Autocalibration : {html.escape(txt)}</p>")
    for msg in r.messages:
        out.append(f"<p class='warn'>{html.escape(msg)}</p>")
    if not days.empty:
        out.append("<h2>Résumé par jour</h2><table><tr>")
        cols = [(k, lab) for k, lab in KEY_VARS if k in days.columns]
        out.append("".join(f"<th>{html.escape(lab)}</th>" for _, lab in cols) + "</tr>")
        for _, row in days.iterrows():
            out.append("<tr>" + "".join(f"<td>{_fmt(row[k])}</td>" for k, _ in cols) + "</tr>")
        out.append("</table>")
        for _, row in days.iterrows():
            gap, rec_ = row.get("duree_sans_donnees_min", 0) or 0, row.get("duree_enregistree_min", 0) or 0
            if gap >= 30 or (rec_ and gap > 0.1 * (gap + rec_)):
                out.append(f"<p class='warn'>{html.escape(str(row['date']))} : enregistrement incomplet, "
                           f"{int(gap)} min sans données entre {html.escape(str(row['debut']))} et "
                           f"{html.escape(str(row['fin']))}. Le téléphone a cessé d'envoyer des mesures "
                           "(mise en veille, économie de batterie). Les temps par intensité ne portent que "
                           "sur les minutes enregistrées et portées.</p>")
        out.append("<p class='muted'><b>MVPA par périodes ≥ 10 min</b> : MVPA comptée seulement quand elle "
                   "dure au moins 10 min d'affilée (critère des recommandations d'avant 2020). "
                   "<b>Cadence des 30 min les plus actives</b> : moyenne des 30 minutes où le participant a "
                   "fait le plus de pas, consécutives ou non. <b>Seuil atteint pendant 30 min (M30)</b> : "
                   "le participant a cumulé 30 min au-dessus de cette accélération ; ce n'est pas une "
                   "moyenne (M30 ≥ 69 mg = au moins 30 min de MVPA).</p>")
        out.append("<p class='muted'>Toutes les variables sont dans synthese_jours.csv et "
                   "synthese.xlsx (feuille « dictionnaire » pour les définitions).</p>")
    hp = pd.concat(r.hourly) if r.hourly else pd.DataFrame()
    img = _hourly_figure(hp)
    if img:
        out.append(f"<h2>Profil horaire des pas</h2><img src='{img}' alt='Pas par heure'>")
    out.append("<h2>Journées</h2><div class='legend'>" + "".join(
        f"<span style='background:{COLORS[k]}'>{LABELS[k]}</span>" for k in (0, 1, 2, 3, -1, "pose"))
        + "<span style='background:#fff;border:1px solid #bbb'>aucune donnée</span></div>"
        + ("<div class='legend'>Posture (téléphone en poche avant) : " + "".join(
            f"<span style='background:{POSTURE_COLORS[k]};color:{'#fff' if k == 'assis' else '#222'}'>"
            f"{POSTURE_LABELS[k]}</span>" for k in ("assis", "debout", "mouvement")) + "</div>"
           if any("posture" in mm for mm in r.minutes.values()) else "")
        + f"<p class='muted'>{EXPLICATION}</p>")
    for date, m in r.minutes.items():
        img = _day_figure(m, date)
        if img:
            out.append(f"<img src='{img}' alt='Journée du {date}'>")
    out.append("</body></html>")
    return "\n".join(out)


def _report_name(participant: str) -> str:
    return "rapport_" + "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in participant) + ".html"


def write_participant_report(r, rdir: Path, cfg: dict) -> Path:
    rdir = Path(rdir)
    rdir.mkdir(parents=True, exist_ok=True)
    path = rdir / _report_name(r.participant)
    path.write_text(_participant_html(r, cfg), encoding="utf-8")
    return path


def write_index(rdir: Path, rows) -> None:
    """rows : itérable de (participant, nb_jours, nb_jours_valides)."""
    rdir = Path(rdir)
    rdir.mkdir(parents=True, exist_ok=True)
    links = []
    for pid, n, nv in rows:
        fname = _report_name(str(pid))
        cell = (f"<a href='{fname}'>{html.escape(str(pid))}</a>" if (rdir / fname).exists()
                else html.escape(str(pid)))
        links.append(f"<tr><td>{cell}</td><td>{int(n)}</td><td>{int(nv)}</td></tr>")
    index = (f"<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'><title>ActiPoche Lab – "
             f"rapports</title><style>{CSS}</style></head><body>{BRAND}<h1>Rapports individuels</h1>"
             "<table><tr><th>Participant</th><th>Jours</th><th>Jours valides</th></tr>"
             + "".join(links) + "</table></body></html>")
    (rdir / "index.html").write_text(index, encoding="utf-8")


def write_reports(results, out_dir: Path, cfg: dict) -> None:
    rdir = Path(out_dir) / "rapports"
    rows = []
    for r in results:
        write_participant_report(r, rdir, cfg)
        rows.append((r.participant, len(r.days), sum(1 for d in r.days if d.get("jour_valide"))))
    write_index(rdir, rows)
