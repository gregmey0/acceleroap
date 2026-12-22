"""Classes apprises à partir de minutes observées (assis, debout, marche, téléphone posé…).

1. `write_grid` écrit une grille CSV : une ligne par minute mesurée, une colonne « observation » à
   remplir d'après une observation indépendante.
2. `learn` ajuste une analyse discriminante linéaire régularisée sur quatre mesures par minute (ENMO,
   MAD, pas, inclinaison) et la teste en laissant de côté, tour à tour, chaque personne observée.

Ces classes restent à part : elles ne modifient ni la base ni les résultats habituels.
"""
from __future__ import annotations

import datetime as dt
import json
import sqlite3
from pathlib import Path

import numpy as np
import pandas as pd

FEATURES = ["enmo_mg", "mad_mg", "pas", "incl_deg"]
KEY = ["participant", "minute"]
FOLDER = "classes_apprises"


class LearningError(ValueError):
    """Message à montrer tel quel."""


def _csv(df: pd.DataFrame, path: Path) -> None:
    df.to_csv(path, sep=";", decimal=",", index=False, encoding="utf-8-sig")


def _stamp() -> str:
    return dt.datetime.now().strftime("%Y%m%d-%H%M%S")


def read_minutes(db: str | Path) -> pd.DataFrame:
    con = sqlite3.connect(db)
    try:
        m = pd.read_sql(f"SELECT participant, date, minute, {', '.join(FEATURES)} FROM minutes "
                        "WHERE source='telephone' AND has_data=1 ORDER BY participant, t_ms", con)
    finally:
        con.close()
    m[FEATURES] = m[FEATURES].apply(pd.to_numeric, errors="coerce")
    m = m[np.isfinite(m[FEATURES]).all(axis=1)]
    m["participant"] = m["participant"].astype(str)
    return m.drop_duplicates(KEY).reset_index(drop=True)


def write_grid(db: str | Path, days: list) -> Path:
    m = read_minutes(db)
    keep = {(str(p), str(d)) for p, d in days}
    m = m[[k in keep for k in zip(m["participant"], m["date"])]]
    if m.empty:
        raise LearningError("Aucune minute à annoter dans la sélection.")
    out = Path(db).parent / FOLDER
    out.mkdir(exist_ok=True)
    path = out / f"grille_a_remplir_{_stamp()}.csv"
    _csv(m[KEY].assign(observation=""), path)
    return path


def fit(x: np.ndarray, y: np.ndarray) -> dict:
    """Analyse discriminante linéaire, même poids a priori pour chaque classe, covariance commune pénalisée."""
    labels = sorted(set(y))
    mu, sd = x.mean(axis=0), x.std(axis=0)
    sd = np.where(sd < 1e-8, 1.0, sd)
    z = (x - mu) / sd
    centers = np.array([z[y == c].mean(axis=0) for c in labels])
    res = np.concatenate([z[y == c] - u for c, u in zip(labels, centers)])
    cov = res.T @ res / max(len(z) - len(labels), 1)
    w = np.linalg.solve(cov + 0.1 * np.eye(x.shape[1]), centers.T)
    return {"mesures": FEATURES, "classes": labels, "moyenne": mu.tolist(), "echelle": sd.tolist(), "poids": w.tolist(),
            "constante": (-0.5 * (centers * w.T).sum(axis=1)).tolist()}


def predict(model: dict, x: np.ndarray) -> np.ndarray:
    z = (x - np.asarray(model["moyenne"])) / np.asarray(model["echelle"])
    return np.asarray(model["classes"], dtype=object)[(z @ np.asarray(model["poids"]) + np.asarray(model["constante"])).argmax(axis=1)]


def _read_grid(path: Path) -> pd.DataFrame:
    try:
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252")                    # CSV réenregistré par Excel
        from io import StringIO
        a = pd.read_csv(StringIO(text), sep=None, engine="python", dtype=str, keep_default_na=False)
    except Exception as e:  # noqa: BLE001
        raise LearningError(f"{path.name} : tableau illisible ({e}).") from e
    a.columns = [str(c).strip().lower() for c in a.columns]
    if not set(KEY + ["observation"]) <= set(a.columns):
        raise LearningError("Le tableau doit avoir les colonnes participant, minute et observation.")
    a = a[KEY + ["observation"]].apply(lambda s: s.str.strip())
    a = a[a["observation"] != ""].copy()
    # Excel réécrit souvent les dates à la française
    t = pd.to_datetime(a["minute"], format="%Y-%m-%d %H:%M", errors="coerce")
    for f in ("%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y %H:%M:%S"):
        t = t.fillna(pd.to_datetime(a["minute"], format=f, errors="coerce"))
    if t.isna().any():
        raise LearningError(f"Date et heure non reconnues : « {a.loc[t.isna(), 'minute'].iloc[0]} ».")
    a["minute"] = t.dt.strftime("%Y-%m-%d %H:%M")
    return a


def learn(db: str | Path, grid: str | Path) -> dict:
    m, a = read_minutes(db), _read_grid(Path(grid))
    if a.empty:
        raise LearningError("La colonne « observation » est vide : remplissez au moins quelques minutes.")
    if a.duplicated(KEY).any():
        raise LearningError("Plusieurs observations pour une même minute.")
    d = m.merge(a, how="left", on=KEY)
    known = d["observation"].notna().to_numpy()
    if known.sum() != len(a):
        raise LearningError(f"{len(a) - int(known.sum())} ligne(s) de la grille ne correspondent à aucune minute de cette étude.")
    ids, subjects = d["participant"].to_numpy(), np.unique(d.loc[known, "participant"])
    per_class = a.groupby("observation")["participant"].nunique()
    if len(subjects) < 3 or len(per_class) < 2 or per_class.min() < 2:
        raise LearningError("Il faut au moins 3 participants annotés et 2 situations, chacune observée chez 2 personnes ou plus. "
                            f"Ici : {len(subjects)} participant(s) ; " + ", ".join(f"{c} chez {n}" for c, n in per_class.items()) + ".")
    x, y = d[FEATURES].to_numpy(float), d["observation"].fillna("").to_numpy(object)
    pred = np.empty(len(d), dtype=object)
    for pid in subjects:                                   # chaque personne est jugée par un modèle qui l'ignore
        train = known & (ids != pid)
        pred[ids == pid] = predict(fit(x[train], y[train]), x[ids == pid])
    model = fit(x[known], y[known])
    new = ~np.isin(ids, subjects)
    if new.any():
        pred[new] = predict(model, x[new])
    d["classe_reconnue"] = pred
    d["personne_deja_vue"] = np.where(new, "non", "non (exclue de l'apprentissage)")
    v = d[known]
    labels = list(per_class.index)
    cm = pd.crosstab(v["observation"], v["classe_reconnue"]).reindex(index=labels, columns=labels, fill_value=0)
    scores = []
    for c in labels:
        tp, real, said = int(cm.loc[c, c]), int((v["observation"] == c).sum()), int((v["classe_reconnue"] == c).sum())
        scores.append({"classe": c, "minutes": real, "personnes": int(per_class[c]), "rappel": tp / real,
                       "precision": tp / said if said else None, "f1": 2 * tp / (real + said)})
    who = v.assign(ok=v["observation"] == v["classe_reconnue"]).groupby("participant")["ok"].agg(["size", "mean"])
    out = Path(db).parent / FOLDER / f"resultat_{_stamp()}"
    out.mkdir(parents=True, exist_ok=True)
    _csv(d.drop(columns=["date"]), out / "minutes_classees.csv")
    _csv(cm.add_prefix("reconnu ").reset_index(), out / "tableau_croise.csv")
    _csv(pd.DataFrame(scores), out / "performances.csv")
    (out / "modele.json").write_text(json.dumps(model, ensure_ascii=False, indent=1), encoding="utf-8")
    return {"classes": labels, "confusion": cm.to_numpy().tolist(), "scores": scores, "personnes": len(subjects), "minutes": int(known.sum()),
            "accord_moyen": float(who["mean"].mean()), "accord_min": float(who["mean"].min()), "accord_max": float(who["mean"].max()),
            "par_personne": [{"participant": p, "minutes": int(r["size"]), "accord": float(r["mean"])} for p, r in who.iterrows()],
            "dossier": out.name}
