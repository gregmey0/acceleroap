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
    assert "Chart.js v4" in html and "var Stats" in html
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
