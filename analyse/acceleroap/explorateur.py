"""Données et page de résultats.

La même page sert à trois usages :
* dans le logiciel (serveur.py), avec la gestion de l'étude ;
* en fichier autonome `explorateur.html`, à consulter ou à transmettre, sans rien installer ;
* en bilan individuel `rapports/bilan_<code>.html` (un seul participant dans le fichier).

Filtres, statistiques et graphiques sont calculés dans la page. Elle fonctionne hors ligne :
aucune donnée ne quitte l'ordinateur.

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
    ("nb_passages_assis_debout", "Passages de assis à debout", "n", "Sédentarité et posture"),
    ("pas_total", "Pas", "pas", "Pas et cadence"),
    ("pas_par_heure_port", "Pas par heure portée", "pas/h", "Pas et cadence"),
    ("pas_compteur_telephone", "Pas (podomètre du téléphone)", "pas", "Pas et cadence"),
    ("cadence_pic_1min", "Cadence de la minute la plus active", "pas/min", "Pas et cadence"),
    ("cadence_pic_30min", "Cadence des 30 min les plus actives", "pas/min", "Pas et cadence"),
    ("cadence_temps_mvpa_min", "Temps à ≥ 100 pas/min", "min", "Pas et cadence"),
    ("nb_bouts_mvpa", "Périodes de MVPA ≥ 10 min", "n", "Volume et intensité"),
    ("nb_periodes_sedentaires", "Périodes sédentaires", "n", "Sédentarité et posture"),
    ("duree_moy_periode_sed_min", "Durée moyenne d'une période sédentaire", "min", "Sédentarité et posture"),
    ("nb_periodes_sed_30min_plus", "Périodes sédentaires ≥ 30 min", "n", "Sédentarité et posture"),
    ("temps_sed_assis_min", "Temps sédentaire assis", "min", "Sédentarité et posture"),
    ("temps_debout_marche_min", "Temps debout ou en marche", "min", "Sédentarité et posture"),
    ("mad_temps_mvpa_min", "MVPA selon la MAD", "min", "Volume et intensité"),
    ("pas_calcules_par_appli", "Pas calculés par l'appli", "pas", "Pas et cadence"),
    ("duree_telephone_pose_min", "Téléphone posé", "min", "Recueil"),
    ("temps_non_porte_total_min", "Non porté ou posé", "min", "Recueil"),
    ("frequence_brute_hz", "Fréquence du signal", "Hz", "Recueil"),
    ("nb_interruptions_signal", "Interruptions du signal", "n", "Recueil"),
    ("mad_temps_modere_min", "Temps modéré selon la MAD", "min", "Autres variables"),
    ("mad_temps_vigoureux_min", "Temps vigoureux selon la MAD", "min", "Autres variables"),
    ("cadence_temps_modere_min", "Temps à 100–129 pas/min", "min", "Autres variables"),
    ("cadence_temps_vigoureux_min", "Temps à ≥ 130 pas/min", "min", "Autres variables"),
    ("cadence_0_0_min", "Temps sans aucun pas", "min", "Autres variables"),
    ("intensity_gradient_ordonnee", "Ordonnée de l'intensity gradient", "", "Autres variables"),
    ("intensity_gradient_r2", "R² de l'intensity gradient", "", "Autres variables"),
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

_DROP = {"analyse_le", "version_outil"}
# variables proportionnelles à la durée de port : peuvent être ramenées à 8 h de port
_SCALES = re.compile(r"^(temps_|mvpa_en_bouts|mad_temps_|cadence_temps_|cadence_\d+_|nb_bouts|nb_periodes|"
                     r"nb_interruptions_sed|nb_passages|pas_total|pas_compteur|pas_calcules|sasaki_|troiano_)")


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


JEUX = {"hanche_geneactiv_hildebrand": "hanche, GENEActiv (Hildebrand)", "hanche_hildebrand": "hanche (Hildebrand)",
        "poignet_hildebrand": "poignet (Hildebrand)"}


def _definitions(cfg: dict) -> dict[str, str]:
    from .dictionnaire import dictionary_frame
    out = {}
    for r in dictionary_frame(cfg).itertuples(index=False):
        txt = re.sub(r"(\d)\.(\d)", r"\1,\2", str(r.definition))
        for jeu, nom in JEUX.items():
            txt = txt.replace(f"jeu « {jeu} »", f"seuils {nom}").replace(f"« {jeu} »", nom)
        out[str(r.variable)] = txt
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


MINUTE_COLS = ["participant", "source", "date", "t_ms", "minute", "has_data", "valide", "telephone_pose", "enmo_mg", "pas",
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
    if "source" not in minutes:
        minutes = minutes.assign(source="telephone")
    for (pid, src, date), m in minutes.groupby(["participant", "source", "date"], sort=False):
        enc = _encode_day(m)
        if enc:
            out[f"{pid}|{src}|{date}"] = enc
    return out


def minutes_from_results(results) -> pd.DataFrame:
    """Minutes des résultats d'analyse en mémoire (analyse ponctuelle)."""
    frames = []
    for r in results:
        for date, m in r.minutes.items():
            mm = m.loc[m["has_data"] | (m["pas"] > 0)].copy()
            mm["minute"] = mm["t_local"].dt.strftime("%Y-%m-%d %H:%M")
            mm["participant"], mm["source"], mm["date"] = r.participant, r.source, date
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


def quality_records(results) -> list[dict]:
    """Qualité du recueil par participant et par appareil : calibration, bruit, réglages du
    téléphone notés par l'appli, messages de l'analyse."""
    out = []
    for r in results:
        cal = r.calibration
        err = float("nan") if cal is None else (cal.error_after_mg if cal.applied else cal.error_before_mg)
        etat = r.meta.get("etat_telephone") or {}
        test = etat.get("dernier_test") or {}
        reg: dict = {}
        if etat:
            reg["batterie"] = bool(etat.get("optimisation_batterie_retiree"))
            if "reglages_marque_total" in etat:
                reg["marque"] = [len(etat.get("reglages_marque_coches", [])), int(etat["reglages_marque_total"])]
            reg["test"] = ({"reussi": bool(test.get("reussi")), "couverture": round(100 * float(test.get("couverture", 0)), 1)}
                           if test else None)
        reg["appli"] = r.meta.get("appli_version") or None
        out.append({
            "participant": r.participant, "source": r.source,
            "telephone": f"{r.meta.get('fabricant', '')} {r.meta.get('modele', '')}".strip(" -"),
            "emplacement": r.meta.get("emplacement_telephone", ""),
            "calibration_appliquee": int(bool(cal and cal.applied)),
            "calibration_remarque": "" if cal is None else cal.reason,
            "erreur_calibration_mg": None if math.isnan(err) else round(err, 2),
            "bruit_capteur_mg": None if math.isnan(r.noise_floor_mg) else round(r.noise_floor_mg, 2),
            "reglages": reg,
            "messages": " ; ".join(r.messages),
        })
    return out


def _pretty(key: str) -> str:
    m = re.fullmatch(r"cadence_(\d+)_(\d+)_min", key)
    if m:
        return f"Temps à {m[1]}–{m[2]} pas/min"
    m = re.fullmatch(r"cadence_(\d+)_plus_min", key)
    if m:
        return f"Temps à {m[1]} pas/min et plus"
    m = re.fullmatch(r"M(\d+)_mg", key)
    if m:
        return f"Seuil atteint pendant {m[1]} min (M{m[1]})"
    return re.sub(r"_(min|mg|ans|cm|kg|pct)$", "", key).replace("_", " ").capitalize()


def build_payload(days: pd.DataFrame, hourly: pd.DataFrame, cfg: dict, participants: pd.DataFrame | None = None,
                  minutes: pd.DataFrame | None = None, quality: list[dict] | None = None, titre: str = "",
                  archives: dict | None = None, parametres_courants: str = "", capteurs: list[dict] | None = None,
                  retraits: pd.DataFrame | None = None) -> dict:
    """Tout ce dont la page de résultats a besoin."""
    from . import accord
    from .capteurs import dump
    from .analyse import sensor_config
    days = days.drop(columns=[c for c in days.columns if c in _DROP], errors="ignore").copy()
    if "source" not in days:
        days["source"] = "telephone"
    if "exclu" not in days:
        days["exclu"], days["motif_exclusion"] = False, ""
    # journée restée calculée avec d'anciens réglages (archive absente lors d'un recalcul)
    if "parametres" in days:
        cur = parametres_courants
        days["anciens_reglages"] = [bool(cur) and p != cur for p in days["parametres"]]
        days = days.drop(columns=["parametres"])
    if "jour_valide" in days:
        days["jour_valide"] = days["jour_valide"].astype(bool)
    days["participant"] = days["participant"].astype(str)
    days["semaine_etude"] = _study_weeks(days, participants) if len(days) else pd.Series(dtype="Int64")
    defs = _definitions(cfg)
    defs.update({"age_ans": "Âge à la date d'inclusion (ou au jour de l'analyse), d'après la fiche des participants",
                 "taille_cm": "Taille, d'après la fiche des participants",
                 "poids_kg": "Poids, d'après la fiche des participants",
                 "imc": "Indice de masse corporelle (poids / taille²), calculé dans la fiche des participants"})

    # fiche des participants : critères (texte, peu de valeurs) et variables numériques
    info, groupings, register = None, [], []
    if participants is not None and not participants.empty:
        register = sorted(participants["participant"].astype(str))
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

    skip = {"participant", "source", "date", "jour_semaine", "debut", "fin", "jour_valide", "semaine_etude", "exclu",
            "anciens_reglages",
            # état du téléphone : montré dans Suivi du recueil, ce ne sont pas des résultats
            "optimisation_batterie_retiree", "dernier_test_reussi", "dernier_test_couverture_pct", "relances_capteur",
            "reprises_apres_fermeture", "nb_sessions"}
    numeric = [c for c in days.columns if c not in skip and pd.api.types.is_numeric_dtype(days[c])
               and not pd.api.types.is_bool_dtype(days[c])]
    known = {k for k, *_ in LABELS}
    order: dict[str, int] = {}
    for _, _, _, th in LABELS:
        order.setdefault(th, len(order))
    rows = [(k, lab, unit, theme) for k, lab, unit, theme in LABELS if k in numeric]
    for k in numeric:
        if k not in known:
            unit = "min" if k.endswith("_min") else "mg" if k.endswith("_mg") else ""
            rows.append((k, _pretty(k), unit, "Autres variables"))
    rows.sort(key=lambda r: order.get(r[3], 99))
    variables = [{"k": k, "label": lab, "unit": unit, "theme": theme, "def": _definition(k, defs),
                  "norm": bool(_SCALES.match(k))} for k, lab, unit, theme in rows]

    hcols = ["participant", "source", "date", "heure"] + [k for k, *_ in HOURLY_VARS]
    hourly = hourly[[c for c in hcols if c in hourly.columns]].copy() if not hourly.empty else hourly
    if not hourly.empty:
        hourly["participant"] = hourly["participant"].astype(str)
        if "source" not in hourly:
            hourly["source"] = "telephone"

    def thresholds(meta):
        c = sensor_config(meta, cfg)
        jeu = c["intensite"]["jeu_enmo"]
        return {"jeu": jeu, **{k: c["seuils_enmo"][jeu].get(k) for k in ("leger", "modere", "vigoureux")}}

    return {
        "version": __version__,
        "titre": titre,
        "genere_le": dt.datetime.now().strftime("%d/%m/%Y à %H:%M"),
        "jours": _records(days),
        "horaire": _records(hourly) if not hourly.empty else [],
        "horaire_vars": [{"k": k, "label": lab, "unit": u} for k, lab, u in HOURLY_VARS
                         if not hourly.empty and k in hourly.columns],
        "participants": _records(info) if info is not None else [],
        "fiche": register,
        "groupements": groupings,
        "variables": variables,
        "qualite": quality or [],
        "validation": {
            "jours": accord.encode(accord.paired_days(minutes, cfg, capteurs)), "capteurs": dump(capteurs or []),
            "retraits": [[*k, *v] for k, vs in accord.cuts_of(retraits).items() for v in vs],
            "indicateurs": [{"k": k, "label": lab, "unit": u} for k, lab, u in accord.INDICATORS], "regles": accord.rules(cfg)},
        "archives": archives or {},
        "minutes": encode_minutes(minutes),
        "seuils": {"telephone": thresholds({}), "axivity": thresholds({"source": "axivity"})},
        "reglages": {"port_min_h": cfg["jour_valide"]["port_min_h"], "periode": cfg["periode"],
                     "classification_s": cfg["epoques"]["classification_s"], "bout_mvpa_min": cfg["bouts"]["mvpa_min"],
                     "axivity_emplacement": cfg["axivity"]["emplacement"]},
    }


def render_page(payload: dict | None, vue: str = "") -> str:
    """Page complète. payload None : page du logiciel, les données arrivent par le serveur."""
    def static(name):
        return (STATIC / name).read_text(encoding="utf-8")
    font = base64.b64encode((STATIC / "atkinson-hyperlegible-next.woff2").read_bytes()).decode("ascii")
    data = "null" if payload is None else json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    scripts = static("graphes.js") + "\n" + static("resultats.js") + "\n" + static("validation.js") + "\n" + static("avance.js") + "\n" \
        + (static("etude.js") + "\n" + static("etudes.js") if payload is None else "if (DATA) App.start();")
    return (static("page.html")
            .replace("/*__CSS__*/", static("page.css").replace("__POLICE__", font))
            .replace("/*__STATS__*/", static("stats.js"))
            .replace("/*__APP__*/", scripts)
            .replace("/*__VUE__*/", json.dumps(vue))
            .replace("/*__DATA__*/null", data))


def write_page(payload: dict, out_html: str | Path, vue: str = "") -> Path:
    out_html = Path(out_html)
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(render_page(payload, vue), encoding="utf-8")
    return out_html


def write_explorer(days: pd.DataFrame, hourly: pd.DataFrame, out_html: str | Path, cfg: dict,
                   participants: pd.DataFrame | None = None, minutes: pd.DataFrame | None = None) -> Path:
    return write_page(build_payload(days, hourly, cfg, participants, minutes=minutes), out_html)
