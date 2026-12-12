"""Contrôle du transfert des journées vers le module embarqué."""
import html
import json
import re
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from acceleroap.config import load_config
from acceleroap.explorateur import write_explorer


def test_recherche_embarquee(tmp_path):
    days = pd.DataFrame([
        dict(participant="ABC012", date="2026-10-01", duree_port_min=480,
             temps_sedentaire_min=240, jour_valide=True, remarque="CHAMP_PRIVE"),
        dict(participant="ABC012", date="2026-10-02", duree_port_min=120,
             temps_sedentaire_min=30, jour_valide=False, remarque="CHAMP_PRIVE"),
    ])
    out = write_explorer(days, pd.DataFrame(), tmp_path / "explorateur.html", load_config())
    page = out.read_text(encoding="utf-8")
    module = html.unescape(re.search(r'srcdoc="([^"]*)"', page).group(1))
    assert "CHAMP_PRIVE" not in module
    assert "/*__STUDY__*/" not in module
    embedded = json.loads(re.search(r"const embedded=(.*)", module).group(1))
    assert [r["duree_port_min"] for r in embedded] == [480, 120]
    assert embedded[0]["temps_sedentaire_min"] == 240
