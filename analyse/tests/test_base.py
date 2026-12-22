"""La base ne perd rien toute seule ; téléphone et Axivity restent séparés ; exclusions tracées."""
import datetime as dt
import shutil
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from acceleroap.accord import agreement_days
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


def test_telephone_et_axivity_meme_code(tmp_path):
    """Même code sur le téléphone et sur le capteur : deux mesures distinctes, puis comparées."""
    d = tmp_path / "d"
    simulate(d, n_participants=1, n_days=1, seed=3, par_jour=True)
    alone = tmp_path / "seul" / "etude.sqlite"
    update_database(d, alone, cfg_fast(), log=QUIET)
    ref = rows(alone, "SELECT pas_total, enmo_moyen_mg, duree_port_min FROM jours")
    write_cwa(d / "P01.cwa", dt.datetime(2026, 12, 7, 9, 0, 0), walking_signal(4 * 3600, 100.0, still_from=1800, seed=1))
    db = tmp_path / "e" / "etude.sqlite"
    update_database(d, db, cfg_fast(), log=QUIET)
    got = rows(db, "SELECT source, pas_total, enmo_moyen_mg, duree_port_min FROM jours ORDER BY source DESC")
    assert [g[0] for g in got] == ["telephone", "axivity"]
    assert got[0][1:] == ref[0]                    # le capteur ne change rien à la mesure du téléphone
    with sqlite3.connect(db) as con:
        p = study_payload(read_tables(con), load_config())
    assert {x["source"] for x in p["qualite"]} == {"telephone", "axivity"}
    assert p["seuils"]["telephone"]["leger"] == 47.4 and len(p["accord"]) == 1


def test_accord_minutes_communes_et_decalage():
    import numpy as np
    rng = np.random.default_rng(0)
    n, t0 = 200, 1_800_000_000_000
    e = np.where((np.arange(n) // 13) % 2, 90.0, 10.0) + rng.normal(0, 2, n)
    base = {"participant": "ABC123", "date": "2027-01-04", "pas": 0}
    cls = (e > 69).astype(int) * 2
    tel = pd.DataFrame({**base, "source": "telephone", "t_ms": t0 + np.arange(n) * 60000, "valide": np.arange(n) >= 20, "enmo_mg": e, "classe_enmo": cls})
    ref = tel.assign(source="axivity", valide=np.arange(n) < 180, enmo_mg=e * 1.1)
    r = agreement_days(pd.concat([tel, ref]))[0]
    assert r["minutes_communes"] == 160 and r["decalage_min"] == 0
    assert r["tel"]["temps_mvpa_min"] == int((cls[20:180] == 2).sum()) == r["ref"]["temps_mvpa_min"]
    assert sum(map(sum, r["croise"])) == 160 and r["croise"][0][2] == 0
    late = ref.assign(t_ms=ref["t_ms"] + 3 * 60000)                       # capteur en avance de 3 min
    assert agreement_days(pd.concat([tel, late]))[0]["decalage_min"] == 3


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
        con.execute("DROP TABLE exclusions")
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
    con.execute("DROP TABLE exclusions")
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
    write_cwa(d / "P03.cwa", dt.datetime(2026, 12, 7, 9, 0, 0), walking_signal(4 * 3600, 100.0, still_from=1800, seed=1))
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
