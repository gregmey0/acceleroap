"""La base ne perd rien toute seule ; téléphone et Axivity restent séparés ; exclusions tracées."""
import datetime as dt
import shutil
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from acceleroap import capteurs
from acceleroap.accord import compare_day, paired_days, rules
from acceleroap.base import Cancelled, read_tables, set_exclusion, study_payload, update_database, upgrade
from acceleroap.config import load_config
from acceleroap.simulation import simulate
from cwa_synthetique import walking_signal, write_cwa

QUIET = lambda *_: None  # noqa: E731


def rows(db, sql):
    with sqlite3.connect(db) as con:
        return con.execute(sql).fetchall()


@pytest.fixture(scope="module")
def depot(tmp_path_factory):
    d = tmp_path_factory.mktemp("depot")
    simulate(d, n_participants=2, n_days=2, seed=4, par_jour=True)
    return d


def cfg_fast():
    c = load_config()
    c["sorties"]["excel"] = c["sorties"]["rapport_html"] = False
    return c


def test_autre_dossier_ne_vide_pas_la_base(depot, tmp_path):
    """Choisir un autre dossier d'archives ne retire aucun participant (défaut de la version 1)."""
    db = tmp_path / "e" / "etude.sqlite"
    cfg = cfg_fast()
    update_database(depot, db, cfg, log=QUIET)
    before = rows(db, "SELECT participant, date, pas_total FROM jours ORDER BY 1, 2")
    assert len(before) == 4
    other = tmp_path / "autre"
    other.mkdir()
    shutil.copy(sorted(depot.glob("*P01*.zip"))[0], other)         # une seule journée de P01
    r = update_database(other, db, cfg, log=QUIET)
    assert rows(db, "SELECT participant, date, pas_total FROM jours ORDER BY 1, 2") == before
    assert r["archives_absentes"] >= 3
    # même après un recalcul complet demandé depuis ce dossier
    update_database(other, db, cfg, full=True, log=QUIET)
    assert rows(db, "SELECT participant, date FROM jours ORDER BY 1, 2") == [x[:2] for x in before]
    empty = tmp_path / "vide"
    empty.mkdir()
    update_database(empty, db, cfg, log=QUIET)
    assert len(rows(db, "SELECT 1 FROM jours")) == 4


def test_dossier_deplace_sans_recalcul(depot, tmp_path):
    a, b, db = tmp_path / "a", tmp_path / "b", tmp_path / "e" / "etude.sqlite"
    shutil.copytree(depot, a)
    cfg = cfg_fast()
    update_database(a, db, cfg, log=QUIET)
    a.rename(b)
    r = update_database(b, db, cfg, log=QUIET)
    assert r["participants_mis_a_jour"] == [] and r["archives_absentes"] == 0


def test_capteur_apparie_ne_change_pas_le_telephone(tmp_path):
    """Un capteur ajouté à un participant : deux mesures distinctes, puis comparées."""
    d = tmp_path / "d"
    simulate(d, n_participants=1, n_days=1, seed=3, par_jour=True)
    db = tmp_path / "e" / "etude.sqlite"
    update_database(d, db, cfg_fast(), log=QUIET)
    ref = rows(db, "SELECT pas_total, enmo_moyen_mg, duree_port_min FROM jours")
    f = write_cwa(tmp_path / "capteur.cwa", dt.datetime(2026, 12, 7, 9, 0, 0), walking_signal(4 * 3600, 100.0, still_from=1800, seed=1))
    capteurs.add(db, cfg_fast(), "P01", [str(f)], log=QUIET)
    got = rows(db, "SELECT source, pas_total, enmo_moyen_mg, duree_port_min FROM jours ORDER BY source DESC")
    assert [g[0] for g in got] == ["telephone", "axivity"] and got[0][1:] == ref[0]
    con = sqlite3.connect(db)
    p = study_payload(read_tables(con), load_config())
    con.close()
    assert {x["source"] for x in p["qualite"]} == {"telephone", "axivity"}
    assert p["seuils"]["telephone"]["leger"] == 47.4 and len(p["validation"]["jours"]) == 1


def test_minutes_communes_et_decalage():
    import numpy as np
    rng = np.random.default_rng(0)
    n, t0 = 200, 1_800_000_000_000
    e = np.where((np.arange(n) // 13) % 2, 90.0, 10.0) + rng.normal(0, 2, n)
    base = {"participant": "ABC123", "date": "2027-01-04", "pas": 0, "mad_mg": 0.0}
    cls = (e > 69).astype(int) * 2
    tel = pd.DataFrame({**base, "source": "telephone", "t_ms": t0 + np.arange(n) * 60000, "valide": np.arange(n) >= 20, "enmo_mg": e, "classe_enmo": cls})
    ref = tel.assign(source="axivity", valide=np.arange(n) < 180, enmo_mg=e * 1.1)
    cfg = load_config()
    d = paired_days(pd.concat([tel, ref]), cfg)[0]
    r = compare_day(d, rules(cfg))
    assert r["minutes"] == 160 and d["decalage_min"] == 0
    assert r["tel"]["temps_mvpa_min"] == int((cls[20:180] == 2).sum()) == r["ref"]["temps_mvpa_min"]
    late = ref.assign(t_ms=ref["t_ms"] + 3 * 60000)                       # capteur en avance de 3 min
    assert paired_days(pd.concat([tel, late]), cfg)[0]["decalage_min"] == 3


def test_exclusion_tracee_et_reversible(depot, tmp_path):
    db = tmp_path / "e" / "etude.sqlite"
    update_database(depot, db, cfg_fast(), log=QUIET)
    set_exclusion(db, "P01", "telephone", "2026-12-07", "téléphone oublié")
    with sqlite3.connect(db) as con:
        t = read_tables(con)
    d = t["jours"].set_index(["participant", "date"])
    assert bool(d.loc[("P01", "2026-12-07"), "exclu"]) and d.loc[("P01", "2026-12-07"), "motif_exclusion"] == "téléphone oublié"
    assert int(d["exclu"].sum()) == 1 and len(d) == 4
    update_database(depot, db, cfg_fast(), full=True, log=QUIET)          # survit à un recalcul
    assert len(rows(db, "SELECT 1 FROM exclusions")) == 1
    set_exclusion(db, "P01", "telephone", "2026-12-07", None)
    assert rows(db, "SELECT 1 FROM exclusions") == []


def test_arret_et_reprise(depot, tmp_path):
    db = tmp_path / "e" / "etude.sqlite"
    calls = {"n": 0}

    def stop():
        calls["n"] += 1
        return len(rows(db, "SELECT name FROM sqlite_master WHERE name='jours'")) > 0
    with pytest.raises(Cancelled):
        update_database(depot, db, cfg_fast(), log=QUIET, cancelled=stop)
    assert {r[0] for r in rows(db, "SELECT DISTINCT participant FROM jours")} == {"P01"}
    r = update_database(depot, db, cfg_fast(), log=QUIET)
    assert r["participants_mis_a_jour"] == ["P02"]                        # P01 n'est pas refait


def test_base_version_1_mise_a_niveau(depot, tmp_path):
    """Une base de la version 1 (sans colonne « source ») s'ouvre et garde ses journées."""
    db = tmp_path / "e" / "etude.sqlite"
    update_database(depot, db, cfg_fast(), log=QUIET)
    with sqlite3.connect(db) as con:
        for t, key in (("jours", "participant, date"), ("minutes", "participant, t_ms"), ("profil_horaire", "participant, date, heure"), ("qualite", "participant")):
            df = pd.read_sql(f"SELECT * FROM {t}", con).drop(columns="source")
            con.execute(f"DROP TABLE {t}")
            con.execute(pd.io.sql.get_schema(df, t, keys=key.split(", "), con=con))
            df.to_sql(t, con, if_exists="append", index=False)
        con.execute("DROP TABLE fichiers")
        con.execute("CREATE TABLE fichiers (chemin TEXT PRIMARY KEY, empreinte TEXT, participants TEXT, dates TEXT, vu_le TEXT)")
        for t in ("exclusions", "capteurs", "retraits"):
            con.execute(f"DROP TABLE {t}")
        con.execute("UPDATE infos SET valeur='1.5.0' WHERE cle='version_outil'")
    # `con` reste ouverte exprès : un autre programme lit la base (Windows interdit alors de la remplacer)
    vide = tmp_path / "vide"
    vide.mkdir()
    update_database(vide, db, cfg_fast(), log=QUIET)
    assert rows(db, "SELECT source, COUNT(*) FROM jours GROUP BY source") == [("telephone", 4)]
    assert rows(db, "SELECT COUNT(*) FROM minutes")[0][0] > 1000
    con.close()


def en_version_1(db):
    """Remet une base au format de la version 1.5 : ni source, ni suivi des archives absentes."""
    con = sqlite3.connect(db)
    keys = {"jours": "participant, date", "profil_horaire": "participant, date, heure",
            "minutes": "participant, t_ms", "qualite": "participant"}
    for t, k in keys.items():
        df = pd.read_sql(f"SELECT * FROM {t}", con).drop(columns=["source"])
        if t == "qualite":
            df = df.drop(columns=[c for c in df if c not in (
                "participant", "telephone", "emplacement", "calibration_appliquee", "erreur_calibration_mg",
                "bruit_capteur_mg", "nb_archives", "messages", "analyse_le")])
        con.execute(f"DROP TABLE {t}")
        con.execute(pd.io.sql.get_schema(df, t, keys=k.split(", "), con=con))
        df.to_sql(t, con, if_exists="append", index=False)
    f = pd.read_sql("SELECT chemin, empreinte, participants, dates, vu_le FROM fichiers", con)
    con.execute("DROP TABLE fichiers")
    con.execute("CREATE TABLE fichiers (chemin TEXT PRIMARY KEY, empreinte TEXT, participants TEXT, dates TEXT, vu_le TEXT)")
    f.to_sql("fichiers", con, if_exists="append", index=False)
    for t in ("exclusions", "capteurs", "retraits"):
        con.execute(f"DROP TABLE {t}")
    con.execute("DELETE FROM infos WHERE cle='schema'")
    con.execute("INSERT OR REPLACE INTO infos VALUES ('version_outil', '1.5.0')")
    con.commit()
    con.close()


def test_etude_version_1_ouverte_dans_le_logiciel(depot, tmp_path, monkeypatch):
    """Ouvrir une étude de la version 1 : lisible aussitôt, sauvegardée, puis recalculée sans perte."""
    from acceleroap.serveur import Study
    monkeypatch.setenv("APPDATA", str(tmp_path / "prefs"))
    d = tmp_path / "depot"
    shutil.copytree(depot, d)
    db = tmp_path / "e" / "etude.sqlite"
    update_database(d, db, cfg_fast(), log=QUIET)
    ref = rows(db, "SELECT participant, source, date, pas_total FROM jours ORDER BY 1, 2, 3")
    en_version_1(db)
    old = db.read_bytes()

    s = Study()
    s.open_study(str(db))
    st = s.state()["etude"]
    assert st["a_recalculer"] is True
    assert {(j["participant"], j["source"]) for j in s.data()["jours"]} == {(r[0], r[1]) for r in ref}
    assert (db.parent / "etude.sqlite.sauvegarde-v1").read_bytes() == old
    assert not list(db.parent.glob("*.mise-a-niveau"))

    for f in d.glob("*P02*2026-12-08*"):          # une archive a disparu depuis
        f.unlink()
    update_database(d, db, cfg_fast(), log=QUIET)
    assert rows(db, "SELECT participant, source, date, pas_total FROM jours ORDER BY 1, 2, 3") == ref
    assert s.state()["etude"]["a_recalculer"] is False
    assert upgrade(db) is None                     # déjà à niveau : rien à faire


def test_capteurs_du_dossier_d_une_version_2_0(depot, tmp_path):
    """Les .cwa que la version 2.0 lisait dans le dossier : appariés si le participant a un téléphone,
    sinon mis de côté sans être effacés."""
    d = tmp_path / "depot"
    shutil.copytree(depot, d)
    db = tmp_path / "e" / "etude.sqlite"
    update_database(d, db, cfg_fast(), log=QUIET)
    f = write_cwa(d / "P01.cwa", dt.datetime(2026, 12, 7, 9, 0, 0), walking_signal(2 * 3600, 50.0, seed=1), rate_code=0x49)
    capteurs.add(db, cfg_fast(), "P01", [str(f)], log=QUIET)
    con = sqlite3.connect(db)
    con.execute("DROP TABLE capteurs")
    con.execute("DROP TABLE retraits")
    for name, pid in (("P01.cwa", "P01"), ("P09.cwa", "P09")):
        con.execute("INSERT INTO fichiers (chemin, empreinte, participants, sources, dates, absente) VALUES (?, 'x', ?, 'axivity', '2026-12-07', 0)",
                    (str(d / name), pid))
    con.execute("INSERT INTO jours (participant, source, date, pas_total) VALUES ('P09', 'axivity', '2026-12-07', 10)")
    con.commit()
    con.close()
    upgrade(db)
    assert rows(db, "SELECT participant, nom FROM capteurs") == [("P01", "P01.cwa")]
    update_database(d, db, cfg_fast(), log=QUIET)
    con = sqlite3.connect(db)
    p = study_payload(read_tables(con), load_config())
    con.close()
    assert [v["participant"] for v in p["validation"]["jours"]] == ["P01"]
    assert "P09" not in {j["participant"] for j in p["jours"]}
    assert rows(db, "SELECT COUNT(*) FROM jours WHERE participant='P09'") == [(1,)]


def test_mise_a_niveau_interrompue_laisse_la_base_intacte(depot, tmp_path, monkeypatch):
    db = tmp_path / "etude.sqlite"
    update_database(depot, db, cfg_fast(), log=QUIET)
    en_version_1(db)
    old = db.read_bytes()
    import acceleroap.base as base
    monkeypatch.setattr(base, "_prepare", lambda *_: (_ for _ in ()).throw(sqlite3.OperationalError("coupure")))
    with pytest.raises(sqlite3.OperationalError):
        upgrade(db)
    assert db.read_bytes() == old
    assert not list(tmp_path.glob("*.mise-a-niveau"))
