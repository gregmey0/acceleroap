"""Lecture des fichiers Axivity .cwa et analyse avec la chaîne AccéléroAP."""
import datetime as dt
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from acceleroap.analyse import run_analysis
from acceleroap.axivity import peek_cwa, read_cwa
from acceleroap.base import update_database
from acceleroap.config import load_config
from acceleroap.lecture import concat_raw, find_exports
from acceleroap.simulation import simulate

from cwa_synthetique import walking_signal, write_cwa


def _day(seconds_walk, seconds_still, fs=100.0, seed=0):
    return walking_signal(seconds_walk + seconds_still, fs, still_from=seconds_walk, seed=seed)


@pytest.mark.parametrize("encoding", ["packed", "int16"])
def test_decodage_valeurs_et_horloge(tmp_path, encoding):
    fs = 100.0
    xyz = walking_signal(600, fs, seed=1)
    start = dt.datetime(2024, 9, 3, 9, 0, 0)          # horloge du capteur = heure de Paris (UTC+2)
    p = write_cwa(tmp_path / "ABC123.cwa", start, xyz, encoding=encoding, drift=0.97)
    exp = read_cwa(p, "Europe/Paris")
    assert exp.participant == "ABC123"
    assert exp.meta["source"] == "axivity" and exp.meta["modele"] == "AX3 n°89917"
    assert exp.meta["decalage_horloge_capteur_h"] == 2.0
    assert list(exp.days) == ["2024-09-03"]
    t, a = concat_raw(exp.days["2024-09-03"])
    n = len(a)
    assert n == (len(xyz) // (120 if encoding == "packed" else 80)) * (120 if encoding == "packed" else 80)
    # quantification : 1/256 g (int16) ; compressé : 1/256 g jusqu'à 2 g
    assert np.abs(a / 1000.0 - xyz[:n]).max() < 0.006
    t0_utc = dt.datetime(2024, 9, 3, 7, 0, 0, tzinfo=dt.timezone.utc).timestamp() * 1000
    assert abs(t[0] - t0_utc) <= 15
    # fréquence réelle (dérive de l'horloge) retrouvée à partir des horodatages
    fs_obs = (n - 1) / ((t[-1] - t[0]) / 1000.0)
    assert fs_obs == pytest.approx(97.0, rel=0.01)


def test_nom_omgui_et_peek(tmp_path):
    xyz = walking_signal(120, 100.0)
    p = write_cwa(tmp_path / "89917_0000000000.cwa", dt.datetime(2024, 9, 3, 23, 59, 30), xyz)
    pid, dates = peek_cwa(p, "Europe/Paris")
    assert pid == "AX3_89917"
    assert dates == ["2024-09-03", "2024-09-04"]
    exp = read_cwa(p, "Europe/Paris")
    assert sorted(exp.days) == dates
    n = sum(len(concat_raw(d)[0]) for d in exp.days.values())
    assert n == (len(xyz) // 120) * 120             # chaque mesure dans une seule journée


def test_changement_heure_horloge_fixe(tmp_path):
    """Programmé en heure d'été, le capteur ne passe pas à l'heure d'hiver (27 oct. 2024)."""
    fs = 12.5
    xyz = walking_signal(2 * 86400, fs, amp_g=0.0)
    p = write_cwa(tmp_path / "DST001.cwa", dt.datetime(2024, 10, 26, 12, 0, 0), xyz, rate_code=0x47)   # 12,5 Hz
    exp = read_cwa(p, "Europe/Paris")
    assert exp.meta["decalage_horloge_capteur_h"] == 2.0
    t, _ = concat_raw(exp.days["2024-10-27"])
    loc = pd.to_datetime(t, unit="ms", utc=True).tz_convert("Europe/Paris")
    # journée locale réelle complète : de 00:00 à 23:59, soit 25 h ce jour-là
    assert loc.min().strftime("%H:%M") == "00:00" and loc.max().strftime("%H:%M") == "23:59"
    assert (t[-1] - t[0]) / 3.6e6 == pytest.approx(25.0, abs=0.01)


def test_fichier_abime(tmp_path):
    xyz = walking_signal(300, 100.0)
    p = write_cwa(tmp_path / "ABI001.cwa", dt.datetime(2024, 9, 3, 10, 0, 0), xyz)
    raw = bytearray(p.read_bytes())
    raw[1024 + 512 * 5 + 100] ^= 0xFF               # un bloc corrompu : somme de contrôle fausse
    p.write_bytes(bytes(raw))
    t, _ = concat_raw(read_cwa(p).days["2024-09-03"])
    assert len(t) == (len(xyz) // 120 - 1) * 120
    bad = tmp_path / "pas_un_cwa.cwa"
    bad.write_bytes(b"\x00" * 4096)
    with pytest.raises(ValueError):
        read_cwa(bad)


def test_chaine_complete_avec_telephones(tmp_path):
    """Un dossier mélangeant archives de téléphones et fichiers .cwa est analysé d'un bloc."""
    data = tmp_path / "depot"
    simulate(data, n_participants=1, n_days=1, seed=3)
    fs = 100.0
    # 1 h de marche puis 5 h immobile (non porté) à partir de 9 h
    write_cwa(data / "AXH001.cwa", dt.datetime(2024, 9, 3, 9, 0, 0), _day(3600, 5 * 3600, fs))
    assert any(p.suffix == ".cwa" for p in find_exports(data))
    cfg = load_config(None)
    res = run_analysis(data, tmp_path / "res", cfg, log=lambda *_: None)
    d = res["jours"].set_index("participant")
    ax = d.loc["AXH001"]
    assert ax["appareil"] == "Axivity AX3 n°89917"
    assert ax["duree_telephone_pose_min"] == 0            # règle propre au téléphone coupée
    assert 55 <= ax["duree_port_min"] <= 65               # l'immobilité totale est du non-port
    assert ax["temps_mvpa_min"] >= 50
    assert ax["pas_total"] == pytest.approx(110 * 60, rel=0.1)
    phones = d[d["appareil"] == "téléphone"]
    assert len(phones) >= 1
    q = (tmp_path / "res" / "participants" / "AXH001" / "qualite.json").read_text(encoding="utf-8")
    assert "capteur (hanche)" in q


def test_emplacement_poignet_change_les_seuils(tmp_path):
    data = tmp_path / "d"
    data.mkdir()
    fs = 100.0
    # intensité intermédiaire : MVPA pour les seuils hanche, pas pour les seuils poignet
    xyz = walking_signal(3600, fs, amp_g=0.27, seed=2)   # ENMO ≈ 0,27/π ≈ 86 mg
    write_cwa(data / "AXP001.cwa", dt.datetime(2024, 9, 3, 9, 0, 0), xyz)
    out = {}
    for empl in ("hanche", "poignet"):
        cfg = load_config(None)
        cfg["axivity"]["emplacement"] = empl
        r = run_analysis(data, tmp_path / empl, cfg, log=lambda *_: None)
        out[empl] = r["jours"].iloc[0]
    enmo = out["hanche"]["enmo_moyen_mg"]
    assert 69.1 < enmo < 100.6, enmo
    assert out["hanche"]["temps_mvpa_min"] > 50 and out["poignet"]["temps_mvpa_min"] < 5


def test_base_etude_avec_cwa(tmp_path):
    data = tmp_path / "depot"
    data.mkdir()
    write_cwa(data / "AXB001.cwa", dt.datetime(2024, 9, 3, 9, 0, 0), _day(1800, 4 * 3600))
    db = tmp_path / "etude" / "etude.sqlite"
    cfg = load_config(None)
    update_database(data, db, cfg, log=lambda *_: None)
    update_database(data, db, cfg, log=lambda *_: None)    # rien de nouveau : pas de doublon
    with sqlite3.connect(db) as con:
        rows = con.execute("SELECT participant, date, appareil FROM jours").fetchall()
        q = con.execute("SELECT telephone, emplacement FROM qualite").fetchall()
    assert rows == [("AXB001", "2024-09-03", "Axivity AX3 n°89917")]
    assert q == [("Axivity AX3 n°89917", "capteur (hanche)")]
