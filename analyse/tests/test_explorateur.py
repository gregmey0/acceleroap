"""Explorateur : page générée, données intégrées, fichier des participants, statistiques JS = scipy."""
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from acceleroap.config import load_config
from acceleroap.explorateur import read_participants, write_explorer

STATIC = Path(__file__).resolve().parents[1] / "acceleroap" / "static"


def _days():
    return pd.DataFrame({
        "participant": ["P01", "P01", "P02", "P02"],
        "date": ["2026-12-07", "2026-12-08", "2026-12-07", "2026-12-08"],
        "jour_semaine": ["lundi", "mardi", "lundi", "mardi"],
        "jour_valide": [True, True, True, False],
        "temps_mvpa_min": [30.0, 40.0, 20.0, np.nan],
        "temps_sedentaire_min": [300, 280, 320, 100],
        "temps_sed_assis_min": [200, 190, 250, 60],
        "temps_debout_immobile_min": [80, 70, 50, 30],
        "analyse_le": ["x"] * 4,
    })


def test_page_generee(tmp_path):
    csv = tmp_path / "participants.csv"
    csv.write_text("id;groupe\nP01;APA\nP02;Témoin\n", encoding="utf-8")
    info = read_participants(csv)
    assert list(info.columns) == ["participant", "groupe"]
    hourly = pd.DataFrame({"participant": ["P01"], "date": ["2026-12-07"], "heure": [9], "pas": [500]})
    out = write_explorer(_days(), hourly, tmp_path / "explorateur.html", load_config(None), info)
    html = out.read_text(encoding="utf-8")
    assert "var Stats" in html and "var App" in html and "/*__" not in html
    assert "http://" not in html.replace("http://www.w3.org", "") and "src=\"http" not in html   # rien n'est chargé du réseau
    payload = html.split("const DATA = ", 1)[1].split(";</script>", 1)[0]
    data = json.loads(payload)
    assert len(data["jours"]) == 4 and data["groupements"] == ["groupe"]
    assert data["jours"][3]["temps_mvpa_min"] is None
    assert "analyse_le" not in data["jours"][0]
    assert any(v["k"] == "temps_mvpa_min" for v in data["variables"])


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_stats_js_comme_scipy(tmp_path):
    from scipy import stats
    a = [12.1, 15.3, 9.8, 22.4, 18.0, 14.2, 11.7]
    b = [8.2, 10.1, 7.7, 13.9, 9.4, 12.2]
    js = tmp_path / "t.js"
    js.write_text(f"const S=require({json.dumps(str(STATIC / 'stats.js'))});"
                  f"console.log(JSON.stringify({{w:S.welch({a},{b}),p:S.paired({a[:6]},{b})}}));")
    r = json.loads(subprocess.run(["node", str(js)], capture_output=True, text=True, check=True).stdout)
    w = stats.ttest_ind(a, b, equal_var=False)
    assert abs(r["w"]["p"] - w.pvalue) < 1e-9 and abs(r["w"]["lo"] - w.confidence_interval().low) < 1e-9
    pr = stats.ttest_rel(a[:6], b)
    assert abs(r["p"]["p"] - pr.pvalue) < 1e-9 and abs(r["p"]["hi"] - pr.confidence_interval().high) < 1e-9


def test_minutes_encodage_aller_retour():
    import base64
    from acceleroap.explorateur import encode_minutes
    m = pd.DataFrame({
        "participant": ["P01"] * 4, "date": ["2026-12-07"] * 4,
        "minute": ["2026-12-07 09:00", "2026-12-07 09:01", "2026-12-07 09:03", "2026-12-07 09:04"],
        "enmo_mg": [12.4, 300.6, 80.0, 0.0], "has_data": [True, True, True, False],
        "valide": [True, True, False, False], "telephone_pose": [False, False, True, False],
        "classe_enmo": [0, 3, 1, np.nan], "posture": [1, 0, np.nan, np.nan], "pas": [0, 120, 999, 0],
    })
    enc = encode_minutes(m)["P01|telephone|2026-12-07"]
    assert enc["s"] == 540 and enc["n"] == 5
    b, n = base64.b64decode(enc["b"]), enc["n"]
    enmo = np.frombuffer(b[:2 * n], "<u2")
    code, post, steps = list(b[2 * n:3 * n]), list(b[3 * n:4 * n]), list(b[4 * n:5 * n])
    assert list(enmo) == [12, 301, 0, 80, 0]
    assert code == [0, 3, 255, 5, 6]          # 09:02 absente ; posé ; minute sans données
    assert post == [1, 0, 255, 255, 255]
    assert steps == [0, 120, 0, 255, 0]       # pas plafonnés à 255


def test_semaines_etude():
    from acceleroap.explorateur import _study_weeks
    days = pd.DataFrame({"participant": ["A", "A", "A", "B", "B"],
                         "date": ["2027-01-04", "2027-01-10", "2027-01-11", "2027-01-06", "2027-01-20"]})
    fiche = pd.DataFrame({"participant": ["A"], "date_inclusion": ["04/01/2027"]})
    w = list(_study_weeks(days, fiche))
    assert w == [1, 1, 2, 1, 3]               # B : à partir de son premier jour mesuré
    days.loc[0, "date"] = "2027-01-01"
    assert _study_weeks(days, fiche).iloc[0] == 0   # avant inclusion


@pytest.mark.skipif(shutil.which("node") is None, reason="node absent")
def test_ancova_js_comme_moindres_carres(tmp_path):
    from scipy import stats
    rng = np.random.default_rng(3)
    x = rng.normal(50, 10, 24); g = np.r_[np.ones(12), np.zeros(12)]
    y = 5 + 0.8 * x + 4 * g + rng.normal(0, 3, 24)
    js = tmp_path / "a.js"
    js.write_text(f"const S=require({json.dumps(str(STATIC / 'stats.js'))});"
                  f"console.log(JSON.stringify(S.ancova({json.dumps(y.tolist())},{json.dumps(g.tolist())},{json.dumps(x.tolist())})));")
    r = json.loads(subprocess.run(["node", str(js)], capture_output=True, text=True, check=True).stdout)
    X = np.c_[np.ones(24), g, x]
    beta, res, *_ = np.linalg.lstsq(X, y, rcond=None)
    s2 = res[0] / (24 - 3)
    se = np.sqrt(s2 * np.linalg.inv(X.T @ X)[1, 1])
    assert abs(r["diff"] - beta[1]) < 1e-9 and abs((r["hi"] - r["lo"]) / 2 - stats.t.ppf(0.975, 21) * se) < 1e-9
    assert r["df"] == 21
