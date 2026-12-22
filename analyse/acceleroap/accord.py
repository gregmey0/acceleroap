"""Accord entre le téléphone et un capteur Axivity portés le même jour par la même personne.

Les deux appareils doivent porter le même code de participant (archive de l'appli et fichier
`ABC123.cwa`). La comparaison ne porte que sur les minutes COMMUNES : enregistrées et portées
sur les deux appareils à la fois. Comparer les totaux de la journée mêlerait l'écart de
mesure et la différence de durée de port.

Ce module prépare, pour chaque participant et chaque jour, les totaux des deux appareils sur
les minutes communes, le tableau croisé des classes d'intensité et le décalage apparent des
horloges. Les statistiques (biais, limites d'agrément) sont calculées dans la page de
résultats, pour suivre les filtres.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

MAX_LAG_MIN = 10
MIN_COMMON = 30        # minutes communes minimales pour retenir une journée


def clock_lag(a: pd.Series, b: pd.Series, max_lag: int = MAX_LAG_MIN) -> tuple[int | None, float | None]:
    """Décalage (min) de b par rapport à a qui maximise la corrélation des ENMO par minute.

    0 = horloges d'accord ; 2 = le capteur b est en avance de 2 min (ses événements portent
    une heure 2 min plus tardive). None si le signal ne permet pas de conclure.
    """
    best, best_r = None, -np.inf
    for lag in range(-max_lag, max_lag + 1):
        shifted = b.copy()
        shifted.index = shifted.index - lag * 60_000
        j = pd.concat([a, shifted], axis=1, join="inner").dropna()
        if len(j) < MIN_COMMON:
            continue
        x, y = j.iloc[:, 0].to_numpy(float), j.iloc[:, 1].to_numpy(float)
        if x.std() == 0 or y.std() == 0:
            continue
        r = float(np.corrcoef(x, y)[0, 1])
        if r > best_r + 1e-12:
            best, best_r = lag, r
    if best is None or best_r < 0.3:
        return None, None
    return best, round(best_r, 3)


def _totals(m: pd.DataFrame) -> dict:
    c = m["classe_enmo"].to_numpy(float)
    return {
        "enmo_moyen_mg": round(float(m["enmo_mg"].mean()), 2),
        "temps_sedentaire_min": int((c == 0).sum()),
        "temps_leger_min": int((c == 1).sum()),
        "temps_mvpa_min": int((c >= 2).sum()),
        "pas_total": int(m["pas"].sum()),
    }


def agreement_days(minutes: pd.DataFrame | None) -> list[dict]:
    """Une ligne par participant et par jour mesuré par les deux appareils."""
    need = {"participant", "source", "date", "t_ms", "valide", "enmo_mg", "classe_enmo", "pas"}
    if minutes is None or minutes.empty or not need <= set(minutes.columns):
        return []
    out = []
    both = minutes.groupby(["participant", "date"])["source"].nunique()
    for pid, date in both[both > 1].index:
        g = minutes[(minutes["participant"] == pid) & (minutes["date"] == date)]
        tel = g[g["source"] == "telephone"].drop_duplicates("t_ms").set_index("t_ms")
        ref = g[g["source"] == "axivity"].drop_duplicates("t_ms").set_index("t_ms")
        lag, r = clock_lag(tel["enmo_mg"].astype(float), ref["enmo_mg"].astype(float))
        tel, ref = tel[tel["valide"].astype(bool)], ref[ref["valide"].astype(bool)]
        common = tel.index.intersection(ref.index)
        row = {"participant": str(pid), "date": str(date), "minutes_communes": int(len(common)),
               "minutes_telephone": int(len(tel)), "minutes_axivity": int(len(ref)),
               "decalage_min": lag, "correlation": r, "retenu": bool(len(common) >= MIN_COMMON)}
        if len(common) >= MIN_COMMON:
            a, b = tel.loc[common], ref.loc[common]
            row["tel"], row["ref"] = _totals(a), _totals(b)
            # tableau croisé : lignes = Axivity, colonnes = téléphone (sédentaire, léger, MVPA)
            ca = np.clip(a["classe_enmo"].to_numpy(int), 0, 2)
            cb = np.clip(b["classe_enmo"].to_numpy(int), 0, 2)
            tab = np.zeros((3, 3), int)
            np.add.at(tab, (cb, ca), 1)
            row["croise"] = tab.tolist()
        out.append(row)
    return out
