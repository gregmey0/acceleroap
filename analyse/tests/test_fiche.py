"""Fiche des participants : validation, calculs, lecture/écriture, lien avec l'explorateur."""
import datetime as dt
import json

import pandas as pd

from acceleroap.config import load_config
from acceleroap.explorateur import read_participants, write_explorer
from acceleroap.fiche import age_years, bmi, complete_row, load_register, save_register, validate_row


def test_calculs_et_validation():
    assert age_years(dt.date(1984, 6, 15), dt.date(2026, 6, 14)) == 41
    assert age_years(dt.date(1984, 6, 15), dt.date(2026, 6, 15)) == 42
    assert bmi(175, 70) == 22.9
    r = complete_row({"participant": " abc123 ", "date_naissance": "15/06/1984",
                      "date_inclusion": "2026-12-11", "taille_cm": "175", "poids_kg": "70,5", "sexe": "femme"})
    assert r["participant"] == "ABC123" and r["age_ans"] == "42" and r["imc"] == "23,0" and r["sexe"] == "F"
    assert r["date_inclusion"] == "11/12/2026"
    assert validate_row({"participant": "AB1234"})  # mauvais format
    assert validate_row({"participant": "ABC123"}, {"ABC123"})  # doublon
    assert validate_row({"participant": "ABC123", "taille_cm": "17"})  # hors limites
    assert validate_row({"participant": "ABC123", "date_naissance": "31/02/1990"})
    assert not validate_row({"participant": "abc123", "taille_cm": "172,5", "date_naissance": "01/01/1990"})


def test_fichier_et_explorateur(tmp_path):
    p = tmp_path / "participants.csv"
    df = pd.DataFrame([
        {"participant": "ABC123", "groupe": "APA", "sexe": "F", "date_naissance": "15/06/1984",
         "date_inclusion": "01/12/2026", "taille_cm": "165", "poids_kg": "60", "remarques": "RAS"},
        {"participant": "DEF456", "groupe": "Témoin", "sexe": "H", "date_naissance": "02/03/1990",
         "date_inclusion": "01/12/2026", "taille_cm": "180", "poids_kg": "82", "remarques": ""},
    ])
    save_register(df, p)
    assert p.read_bytes().startswith(b"\xef\xbb\xbf")  # BOM : s'ouvre dans Excel
    back = load_register(p)
    assert list(back["imc"]) == ["22,0", "25,3"] and list(back["age_ans"]) == ["42", "36"]
    days = pd.DataFrame({"participant": ["ABC123", "DEF456"], "date": ["2026-12-07"] * 2,
                         "jour_semaine": ["lundi"] * 2, "jour_valide": [True, True], "temps_mvpa_min": [30.0, 20.0]})
    html = write_explorer(days, pd.DataFrame(), tmp_path / "e.html", load_config(None),
                          read_participants(p)).read_text(encoding="utf-8")
    data = json.loads(html.split("const DATA = ", 1)[1].split(";</script>", 1)[0])
    assert sorted(data["groupements"]) == ["groupe", "sexe"]
    assert data["jours"][0]["imc"] == 22.0 and data["jours"][1]["age_ans"] == 36
    assert "1984" not in html and "RAS" not in html  # ni date de naissance ni remarques dans la page
