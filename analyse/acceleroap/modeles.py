"""ActiPoche Lab · méthodes expérimentales indépendantes des indicateurs de production."""
from __future__ import annotations

import json
import math
from pathlib import Path
import numpy as np
import pandas as pd

FEATURES = ["enmo_mg", "mad_mg", "pas", "incl_deg"]
KEY = ["participant", "minute"]
METRICS = {"pct_sedentaire": "Faible activité (% du port)",
           "temps_mvpa_min": "Activité modérée à vigoureuse (min/j)",
           "enmo_moyen_mg": "ENMO (mg)", "pas_total": "Pas par jour",
           "pas_par_heure_port": "Pas par heure de port",
           "nb_interruptions_sedentarite": "Interruptions par jour"}


def csv(df, path):
    df.to_csv(path, sep=";", encoding="utf-8-sig", index=False, decimal=",")


def samples(minutes):
    missing = set(KEY + FEATURES + ["has_data"]) - set(minutes)
    if missing:
        raise ValueError("Mesures manquantes : " + ", ".join(sorted(missing)))
    m = minutes.loc[minutes.has_data.astype(str).str.lower().isin(["1", "true", "1.0"]), KEY+FEATURES].copy()
    m[FEATURES] = m[FEATURES].apply(pd.to_numeric, errors="coerce")
    m = m.loc[np.isfinite(m[FEATURES]).all(axis=1)].reset_index(drop=True)
    if m.empty or m.duplicated(KEY).any() or m[KEY].isna().any().any():
        raise ValueError("Minutes absentes ou ambiguës. Vérifier les horodatages et les doublons.")
    m["participant"] = m.participant.astype(str)
    return m


def train(x, y):
    # Analyse discriminante linéaire régularisée, probabilités a priori égales.
    labels = sorted(set(y))
    mu, sd = x.mean(axis=0), x.std(axis=0)
    sd[sd < 1e-8] = 1
    z = (x - mu) / sd
    centroids = np.array([z[y == c].mean(axis=0) for c in labels])
    residuals = np.concatenate([z[y == c] - u for c, u in zip(labels, centroids)])
    cov = residuals.T @ residuals / max(len(z)-len(labels), 1)
    weights = np.linalg.solve(cov + .1*np.eye(x.shape[1]), centroids.T)
    return dict(features=FEATURES, labels=labels, mean=mu.tolist(), scale=sd.tolist(),
                weights=weights.tolist(), offset=(-.5*(centroids*weights.T).sum(axis=1)).tolist())


def predict(model, x):
    z = (x - model["mean"]) / model["scale"]
    scores = z @ np.asarray(model["weights"]) + model["offset"]
    return np.asarray(model["labels"])[scores.argmax(axis=1)]


def classify(minutes, annotations, folder):
    m = samples(minutes)
    a = annotations[KEY+["observation"]].fillna("").astype(str).apply(lambda s: s.str.strip())
    a = a.loc[a.observation != ""]
    if a.duplicated(KEY).any():
        raise ValueError("Plusieurs observations pour une même minute.")
    d = m.merge(a, how="left", on=KEY, validate="one_to_one")
    known = d.observation.notna().to_numpy()
    if known.sum() != len(a):
        raise ValueError("Des annotations ne correspondent à aucune minute exploitable.")
    ids = d.participant.to_numpy()
    subjects = np.unique(ids[known])
    counts = a.groupby("observation").participant.nunique()
    if len(subjects) < 3 or len(counts) < 2 or counts.min() < 2:
        raise ValueError("Il faut au moins trois participants annotés et deux classes, chacune observée chez au moins deux personnes.")
    x = d[FEATURES].to_numpy(dtype=float)
    y = d.observation.fillna("").to_numpy()
    pred = np.empty(len(x), dtype=object)
    # Inclut les minutes non annotées des sujets connus dans leur pli de test.
    for pid in subjects:
        fit = known & (ids != pid)
        test = ids == pid
        pred[test] = predict(train(x[fit], y[fit]), x[test])
    model = train(x[known], y[known])
    new = ~np.isin(ids, subjects)
    if new.any():
        pred[new] = predict(model, x[new])
    d["prediction"] = pred
    d["mode"] = np.where(new, "nouveau participant", "participant exclu de l’apprentissage")
    csv(d, folder/"predictions.csv")
    v = d.loc[known]
    cm = pd.crosstab(v.observation, v.prediction).reindex(index=counts.index, columns=counts.index, fill_value=0)
    cm.columns = ["prédit " + c for c in cm.columns]
    csv(cm.reset_index(), folder/"confusion.csv")
    scores = []
    for c in counts.index:
        actual, guessed = v.observation == c, v.prediction == c
        tp = int((actual & guessed).sum())
        scores.append([c, int(actual.sum()), int(counts[c]), tp/actual.sum(),
                       tp/guessed.sum() if guessed.any() else None, 2*tp/(actual.sum()+guessed.sum())])
    csv(pd.DataFrame(scores, columns=["classe", "minutes", "personnes", "rappel", "precision", "F1"]), folder/"performances.csv")
    acc = v.assign(correct=v.observation == v.prediction).groupby("participant").correct.mean()
    csv(acc.rename("accord").reset_index(), folder/"accord_individuel.csv")
    (folder/"modele.json").write_text(json.dumps(model, ensure_ascii=False, indent=2), encoding="utf-8")
    return f"{len(subjects)} personnes annotées · {len(v)} minutes de référence · accord moyen par personne {acc.mean():.1%}. Validation interne uniquement."


def reml(x, y, ids):
    """REML profilé, intercept aléatoire. V / sigma² = I + lambda ZZ'."""
    _, ix = np.unique(ids, return_inverse=True)
    sizes = np.bincount(ix)
    n, p = x.shape
    if n <= p or np.linalg.matrix_rank(x) < p or sizes.max() < 2:
        raise ValueError("Plan non identifiable ou mesures répétées absentes.")
    sums = np.zeros((len(sizes), p+1))
    xy = np.column_stack((x, y))
    np.add.at(sums, ix, xy)
    def profile(u):
        ratio = math.expm1(u)
        precision_xy = xy - sums[ix] * (ratio / (1 + ratio*sizes[ix]))[:, None]
        info = x.T @ precision_xy[:, :p]
        b = np.linalg.solve(info, x.T @ precision_xy[:, -1])
        e = y - x @ b
        variance = float(e @ (precision_xy[:, -1]-precision_xy[:, :p] @ b))/(n-p)
        if variance <= 1e-14 or not np.isfinite(variance):
            raise ValueError("Variance résiduelle trop faible pour ce modèle.")
        obj = (n-p)*math.log(variance) + np.log1p(ratio*sizes).sum() + np.linalg.slogdet(info)[1]
        return obj, b, np.linalg.inv(info)*variance, variance, ratio*variance
    # Recherche globale sur grille puis affinement dans le meilleur intervalle.
    grid = np.linspace(0, 16, 81)
    k = int(np.argmin([profile(t)[0] for t in grid]))
    if k == len(grid)-1:
        raise ValueError("Rapport des variances en limite supérieure. Contrôler les données.")
    lo, hi = grid[max(0, k-1)], grid[k+1]
    for _ in range(50):
        a,b = (2*lo+hi)/3, (lo+2*hi)/3
        if profile(a)[0] < profile(b)[0]:
            hi = b
        else:
            lo = a
    result = profile((lo+hi)/2)
    zero = profile(0)
    return (zero if zero[0] <= result[0]+1e-9 else result)[1:]


def mixed(days, info, metric, reference, first, last, minimum, folder):
    from .fiche import parse_date
    if not (1 <= first < last and minimum in range(1,8)):
        raise ValueError("Vérifiez les semaines et le nombre de jours (1 à 7).")
    if info is None or not {"participant","groupe","date_inclusion"} <= set(info):
        raise ValueError("Compléter la fiche avec participant, groupe et date_inclusion.")
    f = info[["participant","groupe","date_inclusion"]].copy()
    f["date_inclusion"] = pd.to_datetime(f.date_inclusion.map(parse_date), errors="coerce")
    f["groupe"] = f.groupe.fillna("").astype(str).str.strip()
    if f.participant.duplicated().any() or days.duplicated(["participant","date"]).any():
        raise ValueError("Codes ou journées en double.")
    d = days[["participant","date","jour_valide",metric]].merge(f, how="left", on="participant")
    d["semaine"] = (pd.to_datetime(d.date, errors="coerce")-d.date_inclusion).dt.days // 7 + 1
    d[metric] = pd.to_numeric(d[metric], errors="coerce")
    d["decision"] = np.select([
        d.groupe.fillna("").eq(""), d.semaine.isna(), ~d.semaine.between(first,last),
        ~d.jour_valide.astype(str).str.lower().isin(["true","1","1.0"]), ~np.isfinite(d[metric])],
        ["groupe absent", "date absente", "hors période", "jour invalide", "mesure manquante"], default="retenu")
    keys = ["participant","groupe","semaine"]
    ok = d.decision == "retenu"
    size = d.loc[ok].groupby(keys)[metric].transform("size")
    d.loc[size.index[size < minimum], "decision"] = "semaine incomplète"
    csv(d,folder/"inclusions.csv")
    w = d[d.decision == "retenu"].groupby(keys, as_index=False)[metric].mean()
    arms = sorted(w.groupe.unique())
    if len(arms) != 2 or reference not in arms:
        raise ValueError("Deux groupes éligibles requis. Groupes trouvés : " + ", ".join(arms))
    other = next(g for g in arms if g != reference)
    for arm in arms:
        subset = w[w.groupe == arm]
        both = set(subset[subset.semaine == first].participant) & set(subset[subset.semaine == last].participant)
        if len(both)<2:
            raise ValueError("Deux personnes au minimum par groupe avec départ et fin. Vérifier inclusions.csv.")
    t = w.semaine.to_numpy(float)-first
    g = (w.groupe == other).to_numpy(float)
    x = np.column_stack((np.ones(len(t)), g, t, t*g))
    beta, cov, residual, random = reml(x, w[metric].to_numpy(float), w.participant)
    rows = []
    for title, v in zip(["niveau initial référence","écart initial","pente référence","interaction par semaine","écart des évolutions"],
                        [*np.eye(4),np.array([0,0,0,last-first])]):
        value, se = float(v@beta), math.sqrt(v@cov@v)
        rows.append([title,value,se,value-1.959964*se,value+1.959964*se,math.erfc(abs(value/se)/math.sqrt(2))])
    csv(pd.DataFrame(rows,columns=["terme","estimation","erreur_type","IC95_inf","IC95_sup","p_Wald"]),folder/"effets.csv")
    csv(w,folder/"semaines.csv")
    csv(w.groupby(["groupe","semaine"])[metric].agg(["count","mean","std"]).reset_index(),folder/"effectifs.csv")
    n = w.participant.nunique()
    msg = (f"{metric} · {other} moins {reference}, S{first} à S{last}. {n} personnes, {len(w)} personnes-semaines. "
           f"Différence des évolutions estimée {rows[-1][1]:.3g} [IC 95 % {rows[-1][3]:.3g} ; {rows[-1][4]:.3g}]. "
           f"Modèle linéaire mixte REML, temps continu, groupe et interaction, intercept aléatoire individuel. "
           f"Variances individuelle {random:.4g} et résiduelle {residual:.4g}. Minimum {minimum} jour(s) valide(s) par semaine. "
           "Pas d’imputation. IC et tests de Wald asymptotiques, prudence sur les petits effectifs. Vérifier la linéarité et les résidus.")
    if random == 0:
        msg += " Variance individuelle à la frontière zéro."
    (folder/"methode.txt").write_text(msg,encoding="utf-8")
    csv(pd.DataFrame({"participant":w.participant,"semaine":w.semaine,"ajuste_fixe":x@beta,
                      "residu_marginal":w[metric]-x@beta}),folder/"residus.csv")
    return msg,w,other
