"""Capteurs ajoutés par participant : étude « Validation du logiciel »."""
import datetime as dt
import shutil
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from acceleroap import capteurs
from acceleroap.accord import INDICATORS, compare_day, indicators, masks, paired_days, rules, summary
from acceleroap.actigraph import Gt3xError, peek_gt3x, read_gt3x
from acceleroap.base import read_tables, study_payload, update_database
from acceleroap.config import load_config
from acceleroap.lecture import concat_raw
from acceleroap.resumes import summarize_day
from acceleroap.simulation import simulate
from cwa_synthetique import walking_signal, write_cwa
from gt3x_synthetique import write_gt3x

QUIET = lambda *_: None  # noqa: E731
DAY = dt.datetime(2026, 12, 7)


def rows(db, sql):
    con = sqlite3.connect(db)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def cfg_fast():
    c = load_config()
    c["sorties"]["excel"] = c["sorties"]["rapport_html"] = False
    return c


@pytest.fixture(scope="module")
def depot(tmp_path_factory):
    d = tmp_path_factory.mktemp("depot")
    simulate(d, n_participants=2, n_days=2, seed=4, par_jour=True)
    return d


@pytest.fixture
def etude(depot, tmp_path):
    d = tmp_path / "depot"
    shutil.copytree(depot, d)
    db = tmp_path / "e" / "etude.sqlite"
    update_database(d, db, cfg_fast(), log=QUIET)
    return d, db


@pytest.mark.parametrize("kind", [0, 26])
def test_lecture_gt3x(tmp_path, kind):
    rng = np.random.default_rng(1)
    xyz = np.stack([rng.uniform(-1, 1, 3000), rng.uniform(-1, 1, 3000), rng.uniform(0, 2, 3000)], 1)
    p = write_gt3x(tmp_path / "a.gt3x", dt.datetime(2026, 7, 1, 23, 59, 0), xyz, kind=kind)
    exp = read_gt3x(p, "ABC123", "Europe/Paris")
    assert sorted(exp.days) == ["2026-07-01", "2026-07-02"] and exp.source == "axivity"
    t, v = concat_raw(exp.days["2026-07-01"])
    assert t[0] == dt.datetime(2026, 7, 1, 21, 59, tzinfo=dt.timezone.utc).timestamp() * 1000      # heure d'été
    assert np.abs(v[:900] / 1000 - xyz[:900]).max() < 0.5 / 256 + 1e-6
    assert peek_gt3x(p)[1] == ["2026-07-01", "2026-07-02"]
    bad = tmp_path / "b.gt3x"
    bad.write_bytes(b"pas une archive")
    with pytest.raises(Gt3xError):
        read_gt3x(bad, "x")


def test_les_capteurs_du_dossier_sont_ignores(etude):
    """Par défaut, l'étude ne lit que les téléphones."""
    d, db = etude
    write_cwa(d / "P01.cwa", DAY.replace(hour=9), walking_signal(600, 50.0), rate_code=0x49)
    log = []
    r = update_database(d, db, cfg_fast(), log=log.append)
    assert r["participants_mis_a_jour"] == [] and any("laissé(s) de côté" in x for x in log)
    assert rows(db, "SELECT DISTINCT source FROM jours") == [("telephone",)]


def test_appariement_deux_minutes_suffisent(etude, tmp_path):
    d, db = etude
    before = rows(db, "SELECT participant, date, pas_total, enmo_moyen_mg FROM jours ORDER BY 1, 2")
    first = rows(db, "SELECT MIN(t_ms) FROM minutes WHERE participant='P01' AND date='2026-12-07' AND valide=1")[0][0]
    start = pd.Timestamp(first, unit="ms", tz="UTC").tz_convert("Europe/Paris").tz_localize(None).to_pydatetime()
    # capteur : commence 20 min avant, s'arrête 3 min après le début du port du téléphone
    f = write_gt3x(tmp_path / "capteur.gt3x", start - dt.timedelta(minutes=20), walking_signal(23 * 60, 30.0))
    r = capteurs.add(db, cfg_fast(), "P01", [str(f)], "hanche", 0, log=QUIET)
    assert r["journees"] == 1 and r["minutes"] == 3
    con = sqlite3.connect(db)
    t = read_tables(con)
    con.close()
    p = study_payload(t, cfg_fast())
    assert [v["participant"] for v in p["validation"]["jours"]] == ["P01"]
    assert p["validation"]["capteurs"][0]["modele"].startswith("ActiGraph")
    assert "chemin" not in p["validation"]["capteurs"][0]
    # le téléphone n'est pas modifié ; seuls les jours du téléphone sont lus chez le capteur
    assert rows(db, "SELECT participant, date, pas_total, enmo_moyen_mg FROM jours WHERE source='telephone' ORDER BY 1, 2") == before
    # retrait : le participant quitte l'étude de validation, le fichier reste
    capteurs.remove(db, "P01")
    assert rows(db, "SELECT COUNT(*) FROM jours WHERE source='axivity'") == [(0,)] and f.exists()


def test_refus_expliques(etude, tmp_path):
    _, db = etude
    f = write_cwa(tmp_path / "x.cwa", dt.datetime(2025, 1, 1, 9), walking_signal(600, 50.0), rate_code=0x49)
    with pytest.raises(capteurs.PairingError, match="Aucune journée commune"):
        capteurs.add(db, cfg_fast(), "P01", [str(f)], log=QUIET)
    g = write_cwa(tmp_path / "y.cwa", DAY.replace(hour=9), walking_signal(600, 50.0), rate_code=0x49)
    capteurs.add(db, cfg_fast(), "P01", [str(g)], log=QUIET)
    with pytest.raises(capteurs.PairingError, match="déjà apparié à P01"):
        capteurs.add(db, cfg_fast(), "P02", [str(g)], log=QUIET)
    with pytest.raises(capteurs.PairingError, match="format non reconnu"):
        capteurs.add(db, cfg_fast(), "P02", [str(db)], log=QUIET)
    assert rows(db, "SELECT participant, nom FROM capteurs") == [("P01", "y.cwa")]


def test_nouvelle_journee_du_telephone_relit_le_capteur(depot, tmp_path):
    d = tmp_path / "depot"
    d.mkdir()
    zips = sorted(depot.glob("*P01*.zip"))
    shutil.copy(zips[0], d)
    db = tmp_path / "e" / "etude.sqlite"
    update_database(d, db, cfg_fast(), log=QUIET)
    f = write_cwa(tmp_path / "semaine.cwa", DAY.replace(hour=9), walking_signal(26 * 3600, 12.5), rate_code=0x47)
    capteurs.add(db, cfg_fast(), "P01", [str(f)], log=QUIET)
    q = "SELECT date FROM jours WHERE source='axivity' ORDER BY 1"
    assert rows(db, q) == [("2026-12-07",)]
    shutil.copy(zips[1], d)
    update_database(d, db, cfg_fast(), log=QUIET)
    assert rows(db, q) == [("2026-12-07",), ("2026-12-08",)]
    f.unlink()                                             # fichier déplacé : rien n'est perdu
    log = []
    update_database(d, db, cfg_fast(), full=True, log=log.append)
    assert rows(db, q) == [("2026-12-07",), ("2026-12-08",)] and any("introuvable" in x for x in log)


def test_correction_de_l_horloge(etude, tmp_path):
    """Un capteur en retard de 5 min est recalé par la correction en secondes."""
    _, db = etude
    con = sqlite3.connect(db)
    m = pd.read_sql("SELECT * FROM minutes WHERE participant='P02' AND date='2026-12-08' ORDER BY t_ms", con)
    con.close()
    fs, start = 30, pd.Timestamp(int(m.t_ms.iloc[0]), unit="ms", tz="UTC").tz_convert("Europe/Paris").tz_localize(None)
    n = int((m.t_ms.iloc[-1] - m.t_ms.iloc[0]) // 60000) + 1
    enmo = np.zeros(n)
    enmo[((m.t_ms - m.t_ms.iloc[0]) // 60000).to_numpy()] = m.enmo_mg.fillna(0)
    t = np.arange(n * 60 * fs) / fs
    z = 1 + np.repeat(enmo / 1000 * np.pi, 60 * fs) * np.sin(2 * np.pi * 1.8 * t)
    xyz = np.stack([0 * z, 0 * z, z], 1) + np.random.default_rng(0).normal(0, .004, (len(z), 3))
    f = write_gt3x(tmp_path / "tard.gt3x", (start - pd.Timedelta(minutes=5)).to_pydatetime(), xyz)

    def lag():
        con = sqlite3.connect(db)
        try:
            return paired_days(read_tables(con)["minutes"], cfg_fast())[0]["decalage_min"]
        finally:
            con.close()
    capteurs.add(db, cfg_fast(), "P02", [str(f)], log=QUIET)
    assert lag() == -5
    capteurs.add(db, cfg_fast(), "P02", [str(f)], correction_s=300, log=QUIET)
    assert lag() == 0


def _pair(seed=0, n=300):
    rng = np.random.default_rng(seed)
    lev = np.repeat(rng.choice([5, 30, 55, 90, 180, 320], n // 10 + 1), 10)[:n]
    side = lambda k: {"enmo": np.round(lev * k * rng.uniform(.8, 1.2, n), 1), "mad": np.round(lev * 1.3 * k, 1),  # noqa: E731
                      "pas": np.round(np.clip(lev * .6 * k + rng.normal(0, 8, n), 0, 160)), "code": None}
    cfg = load_config()
    th = cfg["seuils_enmo"]["hanche_hildebrand"]
    from acceleroap.classification import classify_enmo
    out = {"participant": "P", "date": "2026-12-07", "s": 480, "n": n, "seuils": [th, th], "decalage_min": 0,
           "correlation": 1.0, "emplacement": "hanche", "tel": side(1.0), "ref": side(.9)}
    for s in ("tel", "ref"):
        c = classify_enmo(out[s]["enmo"], th).astype(np.uint8)
        gap = rng.integers(20, n - 60)
        c[gap:gap + 30] = [4, 5, 255][seed % 3] if s == "tel" else 4
        c[: 7 if s == "tel" else 12] = 255
        out[s]["code"] = c
    return out, cfg


@pytest.mark.parametrize("seed", range(6))
def test_indicateurs_comme_les_resumes_journaliers(seed):
    """Mêmes définitions que l'analyse principale, calculées sur les minutes choisies."""
    d, cfg = _pair(seed)
    mask, _ = masks(d, "port")
    got = indicators(d["tel"], mask, d["seuils"][0], rules(cfg))
    n = d["n"]
    m = pd.DataFrame({"has_data": True, "non_port": False, "periode": mask, "enmo_mg": d["tel"]["enmo"], "mad_mg": d["tel"]["mad"],
                      "pas": d["tel"]["pas"], "incl_deg": 0.0, "pas_compteur": np.nan,
                      "t_local": pd.date_range("2026-12-07 08:00", periods=n, freq="min", tz="Europe/Paris")})
    short = pd.DataFrame({"n": 150, "enmo_mg": np.repeat(d["tel"]["enmo"], 12)})
    ref, _ = summarize_day(m, short, cfg, False)
    names = {"nb_periodes_sed_longues": "nb_periodes_sed_30min_plus", "temps_sed_longues_min": "temps_sed_periodes_30min_plus"}
    checked = 0
    for k, *_ in INDICATORS:
        r = ref.get(names.get(k, k))
        if r is not None:
            assert got[k] == pytest.approx(r, abs=0.051), k
            checked += 1
    assert checked >= 20


def test_choix_des_minutes():
    d, cfg = _pair(1)
    r = rules(cfg)
    a, b = d["tel"]["code"], d["ref"]["code"]
    port, enr, tout = (compare_day(d, r, m) for m in ("port", "enr", "tout"))
    assert port["minutes"] == int(((a < 4) & (b < 4)).sum()) < enr["minutes"]
    assert port["tel"]["temps_sedentaire_min"] + port["tel"]["temps_leger_min"] + port["tel"]["temps_mvpa_min"] == port["minutes"]
    assert tout["tel"]["pas_total"] == d["tel"]["pas"][a < 4].sum() > port["tel"]["pas_total"]
    cut = compare_day(d, r, "port", [(480 + 100, 480 + 109)])
    assert cut["minutes"] == port["minutes"] - int(((a < 4) & (b < 4))[100:110].sum())
    assert summary([d])["journees"] == 1


def test_page_calcule_comme_python(tmp_path):
    """La page (validation.js) et l'Excel (accord.py) donnent les mêmes indicateurs."""
    import json
    import subprocess
    from acceleroap.accord import encode
    static = Path(capteurs.__file__).with_name("static")
    days, cuts = [], []
    for s in range(6):
        d, cfg = _pair(s)
        d["date"] = f"2026-12-{7 + s:02d}"
        days.append(d)
        cuts.append([] if s % 2 else [(520, 540), (600, 601)])
    r = rules(cfg)
    want = [[compare_day(d, r, m, c) for m in ("port", "enr", "tout")] for d, c in zip(days, cuts)]
    js = f"""
    const V = require({json.dumps(str(static / 'validation.js'))});
    const days = {json.dumps(encode(days))}, cuts = {json.dumps(cuts)}, r = {json.dumps(r)};
    console.log(JSON.stringify(days.map((d, i) => ["port","enr","tout"].map(m => V.compareDay(V.decode(d), r, m, cuts[i])))));"""
    f = tmp_path / "t.js"
    f.write_text(js, encoding="utf-8")
    got = json.loads(subprocess.run(["node", str(f)], capture_output=True, text=True, check=True).stdout)
    n = 0
    for gd, wd in zip(got, want):
        for g, w in zip(gd, wd):
            assert g["minutes"] == w["minutes"]
            for side in ("tel", "ref"):
                for k, v in w[side].items():
                    assert g[side][k] == (None if v is None else pytest.approx(v, abs=1e-9)), k
                    n += 1
    assert n == 6 * 3 * 2 * len(INDICATORS)


def test_classes_apprises(tmp_path):
    """Chaque personne est jugée par un modèle qui ne l'a jamais vue ; la base n'est pas modifiée."""
    from acceleroap.classes import LearningError, learn, write_grid
    d = tmp_path / "depot"
    simulate(d, n_participants=3, n_days=1, seed=9, par_jour=True)
    db = tmp_path / "e" / "etude.sqlite"
    update_database(d, db, cfg_fast(), log=QUIET)
    before = db.read_bytes()
    grid = write_grid(db, rows(db, "SELECT DISTINCT participant, date FROM jours"))
    a = pd.read_csv(grid, sep=";", dtype=str, keep_default_na=False)
    assert set(a["participant"]) == {"P01", "P02", "P03"} and (a["observation"] == "").all()
    with pytest.raises(LearningError, match="vide"):
        learn(db, grid)
    m = pd.DataFrame(rows(db, "SELECT participant, minute, pas FROM minutes"), columns=["participant", "minute", "pas"])
    a = a.merge(m, on=["participant", "minute"])
    a["observation"] = np.where(a["pas"].astype(float) > 60, "marche", "immobile")
    a.loc[::3, "observation"] = ""                                    # minutes incertaines laissées vides
    a["minute"] = pd.to_datetime(a["minute"]).dt.strftime("%d/%m/%Y %H:%M")         # réécrit par Excel
    a.drop(columns="pas").to_csv(tmp_path / "remplie.csv", sep=";", index=False, encoding="cp1252")
    r = learn(db, tmp_path / "remplie.csv")
    assert r["personnes"] == 3 and r["accord_min"] > 0.9 and np.sum(r["confusion"]) == r["minutes"]
    assert (db.parent / "classes_apprises" / r["dossier"] / "modele.json").exists()
    assert db.read_bytes() == before
    a[a["participant"] == "P01"].to_csv(tmp_path / "une.csv", sep=";", index=False)
    with pytest.raises(LearningError, match="au moins 3 participants"):
        learn(db, tmp_path / "une.csv")
