"""Statistiques de la page de résultats : comparées à scipy et vérifiées par simulation."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from scipy import optimize, stats

JS = Path(__file__).resolve().parents[1] / "acceleroap" / "static" / "stats.js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node absent")


def js(tmp_path, expr, data=None):
    f = tmp_path / "t.js"
    f.write_text(f"const S=require({json.dumps(str(JS))});const D={json.dumps(data)};console.log(JSON.stringify({expr}));", encoding="utf-8")
    return json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)


def nc_ci(t, df):
    f = lambda p: optimize.brentq(lambda nc: stats.nct.cdf(t, df, nc) - p, t - 15, t + 15)  # noqa: E731
    return f(0.975), f(0.025)


def test_lois(tmp_path):
    cases = [(1.3, 7, 0.4), (4.2, 5, 2.9), (-2.1, 12, 0.7), (0.0, 9, 1.1), (6.5, 30, 6.0), (2.0, 3, -1.5)]
    got = js(tmp_path, "D.map(c=>S.nctcdf(c[0],c[1],c[2]))", cases)
    assert np.allclose(got, [stats.nct.cdf(*c) for c in cases], atol=1e-8)
    q = [(0.025, 3), (0.975, 3), (0.025, 45), (0.975, 120)]
    assert np.allclose(js(tmp_path, "D.map(c=>S.chi2q(c[0],c[1]))", q), [stats.chi2.ppf(*c) for c in q], rtol=1e-8)


def test_ic_des_tailles_d_effet(tmp_path):
    rng = np.random.default_rng(5)
    a, b = rng.normal(12, 4, 9), rng.normal(8, 5, 7)
    r = js(tmp_path, "S.welch(D[0],D[1])", [a.tolist(), b.tolist()])
    k = np.sqrt(9 * 7 / 16)
    sp = np.sqrt((8 * a.var(ddof=1) + 6 * b.var(ddof=1)) / 14)
    d = (a.mean() - b.mean()) / sp
    lo, hi = nc_ci(d * k, 14)
    J = 1 - 3 / (4 * 16 - 9)
    assert np.allclose([r["g"], r["glo"], r["ghi"]], [J * d, J * lo / k, J * hi / k], atol=1e-6)
    p = js(tmp_path, "S.paired(D[0],D[1])", [a[:7].tolist(), b.tolist()])
    lo, hi = nc_ci(p["t"], 6)
    assert np.allclose([p["dzlo"], p["dzhi"]], [lo / np.sqrt(7), hi / np.sqrt(7)], atol=1e-6)


def test_benjamini_hochberg(tmp_path):
    p = [0.001, 0.04, 0.03, 0.6, 0.012]
    assert np.allclose(js(tmp_path, "S.bh(D)", p), stats.false_discovery_control(p))


def test_bland_altman_une_mesure_par_participant(tmp_path):
    """Sans répétition : biais ± 1,96 écart-type, IC du biais de Student."""
    rng = np.random.default_rng(2)
    d = rng.normal(3, 5, 14)
    r = js(tmp_path, "S.blandAltman(D)", [{"p": f"P{i}", "d": x, "m": 50 + i} for i, x in enumerate(d)])
    s = d.std(ddof=1)
    assert np.isclose(r["lower"], d.mean() - 1.959964 * s, atol=1e-5) and np.isclose(r["upper"], d.mean() + 1.959964 * s, atol=1e-5)
    lo, hi = stats.t.interval(0.95, 13, d.mean(), s / np.sqrt(14))
    assert np.allclose([r["blo"], r["bhi"]], [lo, hi])


def test_bland_altman_couverture_des_ic(tmp_path):
    """Mesures répétées en nombre inégal : les IC à 95 % des limites contiennent la vraie limite
    dans environ 95 % des études simulées."""
    rng = np.random.default_rng(11)
    sb, sw, bias, sims = 6.0, 4.0, 2.0, 1500
    studies = []
    for _ in range(sims):
        rows = []
        for i, m in enumerate(rng.integers(1, 6, 12)):
            mu = bias + rng.normal(0, sb)
            rows += [{"p": f"P{i}", "d": mu + rng.normal(0, sw), "m": 100.0 + i} for _ in range(m)]
        studies.append(rows)
    res = js(tmp_path, "D.map(r=>{const b=S.blandAltman(r);return [b.blo,b.bhi,b.llo,b.lhi,b.ulo,b.uhi]})", studies)
    r = np.array(res)
    true = 1.959964 * np.sqrt(sb ** 2 + sw ** 2)
    cover = [np.mean((r[:, 0] <= bias) & (bias <= r[:, 1])),
             np.mean((r[:, 2] <= bias - true) & (bias - true <= r[:, 3])),
             np.mean((r[:, 4] <= bias + true) & (bias + true <= r[:, 5]))]
    print("couverture", cover)
    assert all(0.925 <= c <= 0.975 for c in cover), cover


def test_kappa(tmp_path):
    r = js(tmp_path, "S.kappa(D)", [[20, 5], [10, 15]])
    assert np.isclose(r["po"], 0.7) and np.isclose(r["k"], 0.4)


def test_accord_absolu(tmp_path):
    """ICC(A,1) et son IC : valeurs de référence calculées avec pingouin."""
    x = [301.4, 354.4, 349.0, 279.6, 288.1, 278.9, 322.8, 297.8, 329.9]
    y = [259.2, 350.5, 325.4, 268.8, 267.1, 255.4, 307.2, 287.8, 306.0]
    r = js(tmp_path, "S.agreement(D)", list(zip(x, y)))
    assert np.isclose(r["icc"], 0.784825, atol=1e-6) and np.allclose([r["lo"], r["hi"]], [-0.07, 0.96], atol=0.005)
    d = np.subtract(x, y)
    assert np.isclose(r["mae"], np.abs(d).mean()) and np.isclose(r["rmse"], np.sqrt((d ** 2).mean()))
    # deux appareils identiques : accord parfait, sans intervalle calculable
    same = js(tmp_path, "S.agreement(D)", list(zip(x, x)))
    assert same["icc"] == 1 and same["lo"] is None
    q = [(0.975, 8, 8), (0.975, 3.7, 12), (0.5, 2, 30)]
    assert np.allclose(js(tmp_path, "D.map(c=>S.fq(c[0],c[1],c[2]))", q), [stats.f.ppf(*c) for c in q], rtol=1e-7)


def test_modele_mixte(tmp_path):
    """Ordonnée aléatoire par participant, REML : comparé au calcul matriciel direct."""
    rng = np.random.default_rng(3)
    X, y, ids = [], [], []
    for i in range(12):
        u = rng.normal(0, 20)
        for w in range(1, 5):
            if (i * 7 + w) % 6 == 0:
                continue                                            # des semaines manquent
            g = i % 2
            X.append([1, g, w, g * w])
            y.append(round(280 + 5 * g + 2 * w + 6 * g * w + u + rng.normal(0, 10), 1))
            ids.append(f"P{i:02d}")
    r = js(tmp_path, "S.mixed(D[0],D[1],D[2])", [X, y, ids])
    A, v, same = np.array(X, float), np.array(y), np.equal.outer(ids, ids)

    def reml(t, full=False):
        Vi = np.linalg.inv(np.exp(t[0]) * np.eye(len(v)) + np.exp(t[1]) * same)
        M = A.T @ Vi @ A
        b = np.linalg.solve(M, A.T @ Vi @ v)
        e = v - A @ b
        return (b, np.linalg.inv(M)) if full else np.linalg.slogdet(M)[1] - np.linalg.slogdet(Vi)[1] + e @ Vi @ e
    best = optimize.minimize(reml, [5, 6], method="Nelder-Mead", options={"xatol": 1e-9, "fatol": 1e-11, "maxiter": 4000})
    b, cov = reml(best.x, True)
    assert np.allclose(r["beta"], b, atol=1e-3) and np.allclose(r["cov"], cov, rtol=1e-3)
    assert np.allclose([r["s2"], r["su2"]], np.exp(best.x), rtol=1e-3)
    assert np.allclose(b, [282.726, -3.331, 3.718, 5.875], atol=2e-3)        # mêmes effets avec statsmodels
