"""Explorateur de données : une page HTML autonome, ouverte dans le navigateur.

Elle contient les résultats par jour, le profil horaire et, si le fichier existe, les
informations sur les participants (groupe, sexe…). Tout est calculé dans la page : filtres,
moyennes par jour ou par participant, camemberts de la répartition du temps, statistiques
descriptives et comparaisons (IC 95 %, tailles d'effet), profil horaire, export CSV.

La page fonctionne hors ligne (Chart.js est intégré) : aucune donnée ne quitte l'ordinateur.

Fichier des participants (facultatif) : `participants.csv` ou `participants.xlsx`, placé à
côté de la base de l'étude (ou dans le dossier des résultats, ou dans le dossier des
archives). Première colonne : l'identifiant du participant ; colonnes suivantes : ce que
vous voulez (groupe, sexe, tranche d'âge…). Chacune devient un critère de filtre et de
comparaison.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd

from . import __version__

STATIC = Path(__file__).with_name("static")

# libellés courts (unité) et thème, dans l'ordre d'affichage des listes
LABELS: list[tuple[str, str, str, str]] = [
    # clé, libellé, unité, thème
    ("duree_port_min", "Temps porté", "min", "Recueil"),
    ("duree_enregistree_min", "Temps enregistré", "min", "Recueil"),
    ("duree_sans_donnees_min", "Temps sans données", "min", "Recueil"),
    ("duree_non_port_min", "Temps non porté", "min", "Recueil"),
    ("pct_port", "Part du temps porté", "%", "Recueil"),
    ("enmo_moyen_mg", "ENMO moyen", "mg", "Volume et intensité"),
    ("mad_moyen_mg", "MAD moyenne", "mg", "Volume et intensité"),
    ("temps_sedentaire_min", "Temps sédentaire", "min", "Volume et intensité"),
    ("pct_sedentaire", "Part du temps sédentaire", "%", "Volume et intensité"),
    ("pct_leger", "Part du temps en activité légère", "%", "Volume et intensité"),
    ("pct_mvpa", "Part du temps en MVPA", "%", "Volume et intensité"),
    ("temps_leger_min", "Temps léger", "min", "Volume et intensité"),
    ("temps_modere_min", "Temps modéré", "min", "Volume et intensité"),
    ("temps_vigoureux_min", "Temps vigoureux", "min", "Volume et intensité"),
    ("temps_mvpa_min", "MVPA", "min", "Volume et intensité"),
    ("mvpa_en_bouts_min", "MVPA par périodes ≥ 10 min", "min", "Volume et intensité"),
    ("intensity_gradient", "Intensity gradient", "", "Profil sans seuil"),
    ("M120_mg", "Seuil atteint pendant 120 min (M120)", "mg", "Profil sans seuil"),
    ("M60_mg", "Seuil atteint pendant 60 min (M60)", "mg", "Profil sans seuil"),
    ("M30_mg", "Seuil atteint pendant 30 min (M30)", "mg", "Profil sans seuil"),
    ("M15_mg", "Seuil atteint pendant 15 min (M15)", "mg", "Profil sans seuil"),
    ("M5_mg", "Seuil atteint pendant 5 min (M5)", "mg", "Profil sans seuil"),
    ("plus_longue_periode_sed_min", "Plus longue période sédentaire", "min", "Sédentarité et posture"),
    ("temps_sed_periodes_30min_plus", "Temps en périodes sédentaires ≥ 30 min", "min", "Sédentarité et posture"),
    ("nb_interruptions_sedentarite", "Interruptions de la sédentarité", "n", "Sédentarité et posture"),
    ("interruptions_par_heure_sed", "Interruptions par heure sédentaire", "n/h", "Sédentarité et posture"),
    ("temps_assis_min", "Temps assis", "min", "Sédentarité et posture"),
    ("temps_debout_immobile_min", "Temps debout immobile", "min", "Sédentarité et posture"),
    ("nb_passages_assis_debout", "Passages assis → debout", "n", "Sédentarité et posture"),
    ("pas_total", "Pas", "pas", "Pas et cadence"),
    ("pas_par_heure_port", "Pas par heure portée", "pas/h", "Pas et cadence"),
    ("pas_compteur_telephone", "Pas (podomètre du téléphone)", "pas", "Pas et cadence"),
    ("cadence_pic_1min", "Cadence de la minute la plus active", "pas/min", "Pas et cadence"),
    ("cadence_pic_30min", "Cadence des 30 min les plus actives", "pas/min", "Pas et cadence"),
    ("cadence_temps_mvpa_min", "Temps à ≥ 100 pas/min", "min", "Pas et cadence"),
    ("age_ans", "Âge", "ans", "Participants (fiche)"),
    ("taille_cm", "Taille", "cm", "Participants (fiche)"),
    ("poids_kg", "Poids", "kg", "Participants (fiche)"),
    ("imc", "IMC", "kg/m²", "Participants (fiche)"),
]
# jamais copiés dans la page (données personnelles ou texte libre)
PRIVATE = {"date_naissance", "date_inclusion", "remarques"}

HOURLY_VARS = [
    ("pas", "Pas", "pas"),
    ("mvpa_min", "MVPA", "min"),
    ("sedentaire_min", "Temps sédentaire", "min"),
    ("enmo_moyen_mg", "ENMO moyen", "mg"),
    ("minutes_portees", "Minutes portées", "min"),
]

_DROP = {"analyse_le", "version_outil", "parametres"}


def find_participants_file(*folders) -> Path | None:
    for d in folders:
        if not d:
            continue
        d = Path(d)
        if d.is_file():
            d = d.parent
        for name in ("participants.csv", "participants.xlsx", "participants.xls"):
            p = d / name
            if p.exists():
                return p
    return None


def read_participants(path: str | Path | None) -> pd.DataFrame | None:
    """Fichier des participants : première colonne = identifiant ; ; ou , acceptés."""
    if not path:
        return None
    p = Path(path)
    if not p.exists():
        return None
    try:
        if p.suffix.lower() in (".xlsx", ".xls"):
            df = pd.read_excel(p, dtype=str)
        else:
            raw = p.read_bytes()
            try:
                text = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = raw.decode("latin-1")
            from io import StringIO
            df = pd.read_csv(StringIO(text), sep=None, engine="python", dtype=str)
    except Exception:  # noqa: BLE001 — un fichier illisible ne doit pas bloquer l'analyse
        return None
    if df.empty or df.shape[1] < 2:
        return None
    df = df.rename(columns={df.columns[0]: "participant"})
    df.columns = [str(c).strip() for c in df.columns]
    df["participant"] = df["participant"].astype(str).str.strip()
    return df.fillna("").drop_duplicates("participant")


def _definitions(cfg: dict) -> dict[str, str]:
    from .dictionnaire import dictionary_frame
    out = {}
    for r in dictionary_frame(cfg).itertuples(index=False):
        out[str(r.variable)] = str(r.definition)
    return out


def _definition(key: str, defs: dict[str, str]) -> str:
    if key in defs:
        return defs[key]
    if re.fullmatch(r"M\d+_mg", key):
        return defs.get("MX_mg", "")
    m = re.fullmatch(r"cadence_(\d+)_(\d+|plus)_min", key)
    if m:
        return defs.get("cadence_a_b_min", "")
    return ""


def _records(df: pd.DataFrame) -> list[dict]:
    out = []
    for rec in df.to_dict(orient="records"):
        clean = {}
        for k, v in rec.items():
            if isinstance(v, (np.integer,)):
                v = int(v)
            elif isinstance(v, (np.floating, float)):
                v = None if (v is None or math.isnan(v)) else round(float(v), 4)
            elif isinstance(v, (np.bool_,)):
                v = bool(v)
            clean[k] = v
        out.append(clean)
    return out


MINUTE_COLS = ["participant", "date", "minute", "has_data", "valide", "telephone_pose", "enmo_mg", "pas",
               "classe_enmo", "posture"]
MAX_MINUTES = 3_000_000  # au-delà (≈ 5 000 jours), la vue Journée est omise pour garder une page légère


def _encode_day(m: pd.DataFrame) -> dict | None:
    """Minutes d'un jour, compactées : ENMO (uint16), code (0-3 intensité, 4 non porté,
    5 téléphone posé, 6 minute incomplète, 255 rien), posture (0 debout, 1 assis, 255 inconnue),
    pas (uint8), en base64 ; s = première minute (depuis minuit), n = nombre de minutes."""
    t = pd.to_datetime(m["minute"], errors="coerce")
    ok = t.notna().to_numpy()
    if not ok.any():
        return None
    m, t = m[ok], t[ok]
    mins = (t.dt.hour * 60 + t.dt.minute).to_numpy()
    start, n = int(mins.min()), int(mins.max() - mins.min() + 1)
    i = mins - start
    enmo = np.zeros(n, "<u2"); code = np.full(n, 255, np.uint8)
    post = np.full(n, 255, np.uint8); steps = np.zeros(n, np.uint8)
    e = pd.to_numeric(m["enmo_mg"], errors="coerce").fillna(0).clip(0, 65535).round().to_numpy()
    hd = m["has_data"].astype(bool).to_numpy()
    va = m["valide"].astype(bool).to_numpy() if "valide" in m else hd
    pose = m["telephone_pose"].fillna(False).astype(bool).to_numpy() if "telephone_pose" in m else np.zeros(len(m), bool)
    cls = pd.to_numeric(m["classe_enmo"], errors="coerce").fillna(-1).to_numpy() if "classe_enmo" in m else np.zeros(len(m))
    c = np.where(~hd, 6, np.where(va & (cls >= 0), np.clip(cls, 0, 3), np.where(pose, 5, 4)))
    enmo[i] = e.astype("<u2")
    code[i] = c.astype(np.uint8)
    if "posture" in m:
        pp = pd.to_numeric(m["posture"], errors="coerce").fillna(-1).to_numpy()
        post[i] = np.where(pp == 1, 1, np.where(pp == 0, 0, 255)).astype(np.uint8)
    steps[i] = pd.to_numeric(m["pas"], errors="coerce").fillna(0).clip(0, 255).to_numpy().astype(np.uint8)
    raw = enmo.tobytes() + code.tobytes() + post.tobytes() + steps.tobytes()
    return {"s": start, "n": n, "b": base64.b64encode(raw).decode("ascii")}


def encode_minutes(minutes: pd.DataFrame | None) -> dict:
    if minutes is None or minutes.empty or len(minutes) > MAX_MINUTES:
        return {}
    out = {}
    for (pid, date), m in minutes.groupby(["participant", "date"], sort=False):
        enc = _encode_day(m)
        if enc:
            out[f"{pid}|{date}"] = enc
    return out


def minutes_from_results(results) -> pd.DataFrame:
    """Minutes des résultats d'analyse en mémoire (analyse ponctuelle)."""
    frames = []
    for r in results:
        for date, m in r.minutes.items():
            mm = m.loc[m["has_data"] | (m["pas"] > 0)].copy()
            mm["minute"] = mm["t_local"].dt.strftime("%Y-%m-%d %H:%M")
            mm["participant"], mm["date"] = r.participant, date
            frames.append(mm[[c for c in MINUTE_COLS if c in mm.columns]])
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=MINUTE_COLS)


def _study_weeks(days: pd.DataFrame, participants: pd.DataFrame | None) -> pd.Series:
    """Semaine d'étude : 1 = les 7 jours à partir de la date d'inclusion (fiche), sinon du
    premier jour mesuré du participant."""
    from .fiche import parse_date
    ref = {}
    if participants is not None and "date_inclusion" in participants:
        for pid, d in zip(participants["participant"].astype(str), participants["date_inclusion"]):
            pd_ = parse_date(d)
            if pd_:
                ref[pid] = pd_
    dates = pd.to_datetime(days["date"], errors="coerce").dt.date
    first = dates.groupby(days["participant"]).transform("min")
    weeks = []
    for pid, d, f in zip(days["participant"], dates, first):
        r = ref.get(pid, f)
        weeks.append(None if pd.isna(d) or r is None or pd.isna(r) else (d - r).days // 7 + 1)
    return pd.Series(weeks, index=days.index, dtype="Int64")


def write_explorer(days: pd.DataFrame, hourly: pd.DataFrame, out_html: str | Path, cfg: dict,
                   participants: pd.DataFrame | None = None,
                   reports_link: str = "rapports/index.html",
                   minutes: pd.DataFrame | None = None) -> Path:
    out_html = Path(out_html)
    days = days.drop(columns=[c for c in days.columns if c in _DROP], errors="ignore").copy()
    if "jour_valide" in days:
        days["jour_valide"] = days["jour_valide"].astype(bool)
    days["participant"] = days["participant"].astype(str)
    days["semaine_etude"] = _study_weeks(days, participants)
    defs = _definitions(cfg)
    defs.update({"age_ans": "Âge à la date d'inclusion (ou au jour de l'analyse), d'après la fiche des participants",
                 "taille_cm": "Taille, d'après la fiche des participants",
                 "poids_kg": "Poids, d'après la fiche des participants",
                 "imc": "Indice de masse corporelle (poids / taille²), calculé dans la fiche des participants"})

    # fiche des participants : critères (texte, peu de valeurs) et variables numériques
    info, groupings = None, []
    if participants is not None and not participants.empty:
        info = participants[participants["participant"].astype(str).isin(days["participant"].unique())].copy()
        for c in info.columns:
            if c == "participant" or c in PRIVATE:
                continue
            vals = info[c].astype(str).str.strip()
            vals = vals[(vals != "") & (vals.str.lower() != "nan")]
            if vals.empty:
                continue
            parsed = pd.to_numeric(vals.str.replace(",", ".", regex=False), errors="coerce")
            if parsed.notna().all():
                m = dict(zip(info["participant"].astype(str),
                             pd.to_numeric(info[c].astype(str).str.replace(",", ".", regex=False), errors="coerce")))
                days[c] = days["participant"].map(m)
            elif vals.nunique() <= 12:
                groupings.append(c)
        info = info[["participant"] + groupings]

    numeric = [c for c in days.columns
               if c not in ("participant", "date", "jour_semaine", "debut", "fin", "jour_valide", "semaine_etude")
               and pd.api.types.is_numeric_dtype(days[c])]
    known = {k for k, *_ in LABELS}
    variables = [{"k": k, "label": lab, "unit": unit, "theme": theme, "def": _definition(k, defs)}
                 for k, lab, unit, theme in LABELS if k in numeric]
    variables += [{"k": k, "label": k, "unit": "", "theme": "Autres variables",
                   "def": _definition(k, defs)} for k in numeric if k not in known]

    hcols = ["participant", "date", "heure"] + [k for k, *_ in HOURLY_VARS]
    hourly = hourly[[c for c in hcols if c in hourly.columns]].copy() if not hourly.empty else hourly
    if not hourly.empty:
        hourly["participant"] = hourly["participant"].astype(str)


    try:
        thr = cfg["seuils_enmo"][cfg["intensite"]["jeu_enmo"]]
    except (KeyError, TypeError):
        thr = {}
    data = {
        "version": __version__,
        "minimumPort": int(np.ceil(cfg["jour_valide"]["port_min_h"] * 60)),
        "genere_le": dt.datetime.now().strftime("%d/%m/%Y à %H:%M"),
        "jours": _records(days),
        "horaire": _records(hourly) if not hourly.empty else [],
        "horaire_vars": [{"k": k, "label": lab, "unit": u} for k, lab, u in HOURLY_VARS
                         if not hourly.empty and k in hourly.columns],
        "participants": _records(info) if info is not None else [],
        "groupements": groupings,
        "variables": variables,
        "rapports": reports_link,
        "minutes": encode_minutes(minutes),
        "seuils": {k: thr.get(k) for k in ("leger", "modere", "vigoureux")} if isinstance(thr, dict) else {},
    }
    template = (STATIC / "explorateur.html").read_text(encoding="utf-8")
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    html = (template
            .replace("/*__CHARTJS__*/", (STATIC / "chart.umd.js").read_text(encoding="utf-8"))
            .replace("/*__STATS__*/", (STATIC / "stats.js").read_text(encoding="utf-8"))
            .replace("/*__APP__*/", (STATIC / "explorateur.js").read_text(encoding="utf-8"))
            .replace("/*__DATA__*/null", payload))
    # Interface autonome, limitée aux mesures utiles (aucune fiche personnelle).
    import html as html_lib
    keys = ("participant", "date", "duree_port_min", "duree_enregistree_min",
            "temps_sedentaire_min", "temps_sed_assis_min", "temps_mvpa_min",
            "temps_leger_min", "temps_modere_min", "temps_vigoureux_min",
            "pas_total", "enmo_moyen_mg", "plus_longue_periode_sed_min",
            "nb_interruptions_sedentarite")
    study = [{k: row[k] for k in keys if k in row} for row in data["jours"]]
    encoded = json.dumps(study, ensure_ascii=False).replace("<", "\\u003c")
    module = (STATIC / "recherche.html").read_text(encoding="utf-8")
    module = module.replace("/*__STUDY__*/null", encoded)
    controls = (
        '<button class="btn" onclick="document.getElementById(\'research\').showModal()">'
        'Qualité et validation</button>'
        '<dialog id="research" style="border:0;border-radius:12px;width:94vw;height:92vh;padding:8px">'
        '<form method="dialog"><button class="btn">Retour à l’explorateur</button></form>'
        '<iframe title="Qualité et validation" style="border:0;width:100%;height:calc(100% - 44px)" '
        'srcdoc="' + html_lib.escape(module, quote=True) + '"></iframe></dialog>'
    )
    html = html.replace("</header>", controls + "</header>", 1)
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(html, encoding="utf-8")
    return out_html

