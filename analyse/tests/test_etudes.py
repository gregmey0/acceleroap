"""Plusieurs études, remise à zéro, période du recueil et travail à plusieurs."""
import datetime as dt
import json
import shutil
import sqlite3
import threading
import time
from pathlib import Path

import pytest

from acceleroap import equipe, etude, fiche
from acceleroap.base import read_tables, set_exclusion, update_database
from acceleroap.capteurs import set_cut
from acceleroap.recueil import Window, parse_moment, window
from acceleroap.serveur import ApiError, Study
from acceleroap.simulation import simulate
from mock_webdav import serve_cloud

QUIET = lambda *_: None  # noqa: E731


@pytest.fixture(autouse=True)
def profil(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "profil"))
    monkeypatch.setenv("ACCELEROAP_HTTP_TEST", "1")
    monkeypatch.setattr(etude, "documents", lambda: tmp_path / "Documents" / "AcceleroAP")


@pytest.fixture(scope="module")
def archives(tmp_path_factory):
    """3 participants, 2 journées chacun (7 et 8 décembre 2026), une archive par jour."""
    d = tmp_path_factory.mktemp("archives")
    simulate(d, n_participants=3, n_days=2, seed=4, par_jour=True)
    return d


def rows(db, sql, *a):
    con = sqlite3.connect(db)
    try:
        return con.execute(sql, a).fetchall()
    finally:
        con.close()


def seen(db):
    """(participant, date) retenus par l'étude."""
    con = sqlite3.connect(db)
    try:
        j = read_tables(con, etude.study_config(db))["jours"]
    finally:
        con.close()
    return set() if j.empty else set(zip(j["participant"], j["date"]))


def wait(st, s=180):
    end = time.time() + s
    while st.job.running and time.time() < end:
        time.sleep(0.05)
    assert not st.job.running and not st.job.error, st.job.view()
    return st.job


def quiet_team(st, s=20):
    """Attend la fin de l'envoi en arrière-plan."""
    end = time.time() + s
    if st.team_timer:
        st.team_timer.join(s)
    while st.team.get("en_cours") and time.time() < end:
        time.sleep(0.02)


def make(tmp_path, name, **kw):
    st = Study()
    st.new_study(name, str(tmp_path / name))
    etude.save_study(st.db, kw)
    return st


# --------------------------------------------------------------------------- période
def test_periode_et_noms_d_archives():
    w = Window(0, "2026-12-08", "2026-12-20", frozenset({"ABC123"}))
    assert w.day("2026-12-08") and not w.day("2026-12-07") and not w.day("2026-12-21")
    assert w.archive("AcceleroAP_ABC123_2026-12-08_20261208-171500.zip")
    assert not w.archive("AcceleroAP_ABC123_2026-12-07_20261209-080000.zip")      # vieille journée envoyée tard
    assert not w.archive("AcceleroAP_XYZ789_2026-12-08_20261208-171500.zip")
    assert w.archive("AcceleroAP_ABC123_2026-12-01_2026-12-09.zip") and w.archive("nom libre.zip")
    assert parse_moment("2026-12-23T15:02:00+01:00") == parse_moment("2026-12-23T14:02:00Z")
    assert window(None).open and window({"recueil": {"debut": "", "fin": ""}}).open
    with pytest.raises(ValueError):
        etude.load_config.__globals__["validate"]({**etude.load_config(), "recueil": {"debut": "hier"}})


def test_debut_au_milieu_d_une_journee(archives, tmp_path):
    """Le matin d'avant le début est retiré du signal, des sessions et des compteurs."""
    st = make(tmp_path, "E", source="dossier", dossier=str(archives))
    st.refresh(None, False)
    wait(st)
    noon = "2026-12-07T12:00:00+01:00"
    ms = int(parse_moment(noon).timestamp() * 1000)
    full = rows(st.db, "SELECT SUM(pas) FROM minutes WHERE participant='P01' AND date='2026-12-07' AND t_ms >= ?", ms)[0][0]
    etude.save_study(st.db, {"debut": noon})
    st.refresh(None, False)
    wait(st)
    first, total = rows(st.db, "SELECT MIN(t_ms), SUM(pas) FROM minutes WHERE participant='P01' AND date='2026-12-07'")[0]
    assert first >= ms and abs(total - full) <= 5
    d = rows(st.db, "SELECT minutes_perdues_enregistrement FROM jours WHERE participant='P01' AND date='2026-12-07'") \
        if "minutes_perdues_enregistrement" in [r[1] for r in rows(st.db, "PRAGMA table_info(jours)")] else []
    assert not d or (d[0][0] or 0) < 60                       # le matin retiré n'est pas compté comme perdu


def test_periode_et_fiche_reversibles(archives, tmp_path):
    st = make(tmp_path, "E", source="dossier", dossier=str(archives))
    st.refresh(None, False)
    wait(st)
    every = seen(st.db)
    assert len(every) == 6
    etude.save_study(st.db, {"fin": "2026-12-07"})
    assert {d for _, d in seen(st.db)} == {"2026-12-07"}       # aussitôt, sans recalcul
    st.refresh(None, False)
    wait(st)
    etude.save_study(st.db, {"fin": "", "debut": "2026-12-08"})
    st.refresh(None, False)
    wait(st)
    assert {d for _, d in seen(st.db)} == {"2026-12-08"}
    etude.save_study(st.db, {"debut": "", "seulement_fiche": "1"})
    (st.db.parent / "participants.csv").write_text("participant;groupe\nP02;A\n", encoding="utf-8")
    st.refresh(None, False)
    wait(st)
    assert {p for p, _ in seen(st.db)} == {"P02"}
    etude.save_study(st.db, {"seulement_fiche": ""})
    st.refresh(None, False)
    wait(st)
    assert seen(st.db) == every


# --------------------------------------------------------------------------- remise à zéro
def test_remise_a_zero(archives, tmp_path):
    cloud = tmp_path / "cloud"
    (cloud / "depot").mkdir(parents=True)
    for f in archives.glob("*.zip"):
        shutil.copy2(f, cloud / "depot" / f.name)
    srv, url = serve_cloud(cloud, {"greg": "secret"})
    try:
        st = make(tmp_path, "Étude", webdav=url("greg", "depot"), utilisateur="greg")
        fiche.save_register(fiche.pd.DataFrame([{"participant": "P01", "groupe": "A"}]), st.register_path())
        st.refresh("secret", False)
        wait(st)
        set_exclusion(st.db, "P02", "telephone", "2026-12-07", "essai")
        before = seen(st.db)
        assert len(before) == 6

        old = Path(st.reset("2026-12-08T00:00:00+01:00", True)["ancienne"])
        # l'étude est vide, garde ses réglages et sa fiche
        assert seen(st.db) == set() and st.data() is None
        s = etude.load_study(st.db)
        assert s["webdav"] and s["utilisateur"] == "greg" and s["debut"].startswith("2026-12-08")
        assert "P01" in set(fiche.load_register(st.register_path())["participant"])
        assert rows(st.db, "SELECT COUNT(*) FROM exclusions") == [(0,)]
        assert not (st.db.parent / "explorateur.html").exists() and not st.db.with_suffix(".xlsx").exists()
        # l'ancienne version est complète, et se recalcule sans le dépôt
        assert seen(old) == before and "remise à zéro" in etude.study_title(old)
        assert (old.parent / "explorateur.html").exists() and old.with_suffix(".xlsx").exists()
        o = Study()
        o.open_study(str(old))
        o.refresh(None, True)
        assert not wait(o).result["en_erreur"] and seen(old) == before
        assert rows(old, "SELECT motif FROM exclusions") == [("essai",)]

        # à l'actualisation, les anciennes archives ne sont ni comptées ni même téléchargées
        srv.lus.clear()
        st.refresh("secret", False)
        job = wait(st)
        assert {d for _, d in seen(st.db)} == {"2026-12-08"} and len(seen(st.db)) == 3
        assert srv.lus and all("2026-12-08" in n for n in srv.lus)
        assert any("hors de l'étude" in line for line in job.lines)
        assert [v["jours"] for v in etude.old_versions(st.db)] == [6]
        with pytest.raises(ApiError):
            st.reset("n'importe quoi", True)
        assert len(etude.old_versions(st.db)) == 1             # un refus ne laisse rien derrière lui
        assert list(cloud.glob("depot/*.zip")) and len(list(cloud.glob("depot/*.zip"))) == 6
    finally:
        srv.shutdown()


# --------------------------------------------------------------------------- liste et nouvelle étude
def test_choix_de_l_etude(archives, tmp_path):
    a = make(tmp_path, "A", source="dossier", dossier=str(archives), debut="2026-12-08")
    etude.write_params(a.db, {"port_min_h": 6})
    etude.save_study(a.db, {"telephones": json.dumps({"u": "https://cloud.exemple.fr/s/A"})})
    a.refresh(None, False)
    wait(a)
    a.new_study("B", str(tmp_path / "Documents" / "AcceleroAP" / "B"), modele=str(a.db), reglages={"webdav": "https://x.fr/dav/B", "source": "nextcloud"})
    b = etude.load_study(a.db)
    assert b["titre"] == "B" and b["debut"] == "" and b["dossier"] == "" and "exemple.fr/s/A" in b["telephones"]
    assert etude.read_params(a.db)["port_min_h"] == 6

    st = Study()
    s = st.state()                                             # à l'ouverture : aucune étude ouverte d'office
    assert s["etude"] is None and [e["titre"] for e in s["etudes"]] == ["B", "A"]
    e = s["etudes"][1]
    assert (e["participants"], e["jours"], e["dernier"], e["debut"]) == (3, 3, "2026-12-08", "2026-12-08")
    assert e["parametres"]["port_min_h"] == 6 and e["depot"] == archives.name and s["etudes"][0]["depot"] == "B"
    etude.forget(e["chemin"])
    assert [x["titre"] for x in etude.known_studies()] == ["B"] and Path(e["chemin"]).exists()
    etude.forget(s["etudes"][0]["chemin"])
    assert [x["titre"] for x in etude.known_studies()] == ["B"]    # retrouvée dans le dossier conseillé
    shutil.rmtree(tmp_path / "A")
    st.open_study(s["etudes"][0]["chemin"])
    st.password = "secret"
    st.close_study()
    assert st.db is None and st.state()["etudes"]


# --------------------------------------------------------------------------- fusion
def test_fusion():
    base = {"reglage/titre": "T", "parametre/port_min_h": 8, "fiche/A": 1, "fiche/A/groupe": "x", "fiche/B": 1, "fiche/C": 1, "fiche/C/sexe": "F",
            "exclusion/A|telephone|2026-12-07": "oubli"}
    local = {**base, "reglage/titre": "Titre", "fiche/A/sexe": "F"}
    del local["fiche/B"], local["fiche/C"], local["fiche/C/sexe"]
    remote = {**base, "parametre/port_min_h": 6, "fiche/A/groupe": "y", "fiche/C/groupe": "z", "futur/inconnu": {"a": 1}}
    del remote["exclusion/A|telephone|2026-12-07"]
    out, clash = equipe.merge(local, base, remote)
    assert clash == []
    assert out == {"reglage/titre": "Titre", "parametre/port_min_h": 6, "fiche/A": 1, "fiche/A/groupe": "y", "fiche/A/sexe": "F",
                   "fiche/C": 1, "fiche/C/sexe": "F", "fiche/C/groupe": "z",   # retirée ici mais modifiée là-bas : gardée
                   "futur/inconnu": {"a": 1}}                                  # venu d'une version plus récente : laissé
    # les deux ont changé la même chose : la valeur partagée l'emporte, et on le dit
    out, clash = equipe.merge({"reglage/titre": "A"}, {"reglage/titre": "T"}, {"reglage/titre": "B"})
    assert out == {"reglage/titre": "B"} and clash == ["reglage/titre"]
    assert equipe.merge({"reglage/titre": "A"}, {"reglage/titre": "T"}, {"reglage/titre": "A"}) == ({"reglage/titre": "A"}, [])


# --------------------------------------------------------------------------- deux ordinateurs
@pytest.fixture
def cloud(archives, tmp_path):
    root = tmp_path / "cloud"
    (root / "Dépôt étude").mkdir(parents=True)
    for f in archives.glob("*.zip"):
        shutil.copy2(f, root / "Dépôt étude" / f.name)
    srv, url = serve_cloud(root, {"greg": "g-secret-1", "lea": "l-secret-2", "lecteur": "x"}, lecture_seule={"lecteur"})
    yield root, url
    srv.shutdown()


def test_deux_investigateurs(cloud, tmp_path):
    root, url = cloud
    a = make(tmp_path, "A", webdav=url("greg", "Dépôt étude"), utilisateur="greg", titre="Sédentarité")
    etude.write_params(a.db, {"port_min_h": 4})
    a.password = "g-secret-1"
    equipe.share(a.db, equipe.suggest(etude.load_study(a.db)), "Greg", a.password)
    shared = root / "Dépôt étude_equipe" / equipe.FILE
    assert shared.exists()
    a.refresh(None, False)
    wait(a)

    b = Study()
    db = equipe.join(url("lea", "Dépôt étude_equipe"), "lea", "l-secret-2", "Léa", tmp_path / "B")
    b.open_study(str(db))
    s = etude.load_study(db)
    assert s["titre"] == "Sédentarité" and s["webdav"] == url("lea", "Dépôt étude") and etude.read_params(db)["port_min_h"] == 4
    b.refresh("l-secret-2", False)
    wait(b)
    cols = "participant, date, pas_total, enmo_moyen_mg, duree_port_min, jour_valide"
    assert rows(a.db, f"SELECT {cols} FROM jours ORDER BY 1, 2") == rows(db, f"SELECT {cols} FROM jours ORDER BY 1, 2")   # mêmes résultats

    # chacun modifie de son côté, puis échange
    set_exclusion(a.db, "P01", "telephone", "2026-12-07", "téléphone oublié")
    fiche.save_register(fiche.pd.DataFrame([{"participant": "P01", "groupe": "A", "poids_kg": "70", "service": "Accueil"}, {"participant": "P02", "groupe": "B"}]), a.register_path())
    set_cut(db, "P02", "2026-12-07", 600, 640, True)
    etude.write_params(db, {"port_min_h": 5})
    r = a.team_sync()
    assert r["recu"] == [] and any("exclue : téléphone oublié" in x for x in r["envoye"]) and any("2 participants ajoutés" in x for x in r["envoye"])
    r = b.team_sync()
    assert not r["desaccords"] and not r["recalcul"] and any("P01" in x for x in r["recu"])
    r = a.team_sync()
    assert r["recalcul"] and any("4 → 5" in x.replace(",0", "") for x in r["recu"])
    assert equipe.collect(a.db) == equipe.collect(db)
    assert rows(db, "SELECT motif FROM exclusions") == [("téléphone oublié",)] and rows(a.db, "SELECT debut, fin FROM retraits") == [(600, 640)]
    reg = fiche.load_register(b.register_path()).set_index("participant")
    assert reg.loc["P01", "service"] == "Accueil" and reg.loc["P02", "groupe"] == "B"
    assert a.team_sync()["recu"] == b.team_sync()["recu"] == [] and a.team_sync()["envoye"] == []      # plus rien à échanger

    # même cellule changée des deux côtés
    for st, v in ((a, "71"), (b, "72")):
        df = fiche.load_register(st.register_path())
        df.loc[df["participant"] == "P01", "poids_kg"] = v
        fiche.save_register(df, st.register_path())
    a.team_sync()
    r = b.team_sync()
    assert r["desaccords"] == ["Fiche de P01, Poids (kg)"]
    assert set(fiche.load_register(b.register_path()).set_index("participant")["poids_kg"][:1]) == {"71"}
    # réintégration, et remise à zéro pour toute l'équipe
    set_exclusion(db, "P01", "telephone", "2026-12-07", None)
    b.team_sync()
    a.team_sync()
    assert rows(a.db, "SELECT COUNT(*) FROM exclusions") == [(0,)]
    a.reset("2026-12-08T00:00:00+01:00", True)
    quiet_team(a)
    assert not a.team.get("erreur"), a.team
    r = b.team_sync()
    assert r["recalcul"] and any("Début du recueil : 08/12/2026" in x for x in r["recu"])
    assert {d for _, d in seen(db)} == {"2026-12-08"}
    v = equipe.view(db)
    assert {m["nom"] for m in v["membres"]} == {"Greg", "Léa"} and v["journal"][0]["qui"] == "Greg"
    # ni mot de passe, ni valeur de la fiche dans le journal
    for f in tmp_path.rglob("*"):
        assert not f.is_file() or not any(p in f.read_bytes() for p in (b"g-secret-1", b"l-secret-2")), f
    assert "Accueil" not in json.dumps(json.loads(shared.read_text(encoding="utf-8"))["journal"], ensure_ascii=False)


def test_partage_protege(cloud, tmp_path):
    root, url = cloud
    a = make(tmp_path, "A", webdav=url("greg", "Dépôt étude"), utilisateur="greg", titre="Une")
    address = url("greg", "equipe")
    equipe.share(a.db, address, "Greg", "g-secret-1")
    shared = root / "equipe" / equipe.FILE
    # une autre étude ne peut pas s'y installer
    other = make(tmp_path, "B", utilisateur="greg", titre="Deux")
    with pytest.raises(equipe.TeamError, match="contient déjà l'étude partagée « Une »"):
        equipe.share(other.db, address, "Greg", "g-secret-1")
    assert etude.load_study(other.db)["equipe"] == ""
    # fichier disparu ou illisible : rien n'est perdu, rien n'est écrasé
    set_exclusion(a.db, "P01", "telephone", "2026-12-07", "essai")
    a.password, good = "g-secret-1", shared.read_bytes()
    shared.unlink()
    with pytest.raises(equipe.TeamError, match="n'est plus dans le dossier"):
        a.team_sync()
    shared.write_bytes(good[:200])
    with pytest.raises(equipe.TeamError, match="illisible"):
        a.team_sync()
    assert shared.read_bytes() == good[:200] and rows(a.db, "SELECT COUNT(*) FROM exclusions") == [(1,)]
    shared.write_bytes(good.replace(b'"format": 1', b'"format": 9'))
    with pytest.raises(equipe.TeamError, match="plus récente"):
        a.team_sync()
    shared.write_bytes(good)
    assert a.team_sync()["envoye"]
    # compte sans droit d'écriture, mauvais mot de passe, mauvaise adresse
    with pytest.raises(equipe.TeamError, match="pas y écrire"):
        equipe.join(url("lecteur", "equipe"), "lecteur", "x", "", tmp_path / "C")
    assert not (tmp_path / "C" / etude.DB_NAME).exists()
    with pytest.raises(Exception, match="refusé"):
        equipe.join(url("lea", "equipe"), "lea", "faux", "", tmp_path / "D")
    with pytest.raises(equipe.TeamError, match="Aucune étude partagée"):
        equipe.join(url("lea", "ailleurs"), "lea", "l-secret-2", "", tmp_path / "D")
    # panne du réseau pendant une actualisation : l'analyse continue
    etude.save_study(a.db, {"equipe": "https://127.0.0.1:9/dav/equipe", "source": "dossier", "dossier": str(root / "Dépôt étude")})
    a.refresh("g-secret-1", False)
    job = wait(a)
    assert any("Échange avec l'équipe impossible" in line for line in job.lines) and len(seen(a.db)) == 6


@pytest.mark.parametrize("mode", ["dossier", "web"])
def test_ecritures_simultanees(cloud, tmp_path, mode):
    """Quatre ordinateurs écrivent en même temps : aucune exclusion n'est perdue."""
    root, url = cloud
    address = str(tmp_path / "commun") if mode == "dossier" else url("greg", "commun")
    a = make(tmp_path, "A0", utilisateur="greg")
    equipe.share(a.db, address, "P0", "g-secret-1")
    dbs = [a.db] + [equipe.join(address, "greg", "g-secret-1", f"P{i}", tmp_path / f"A{i}") for i in range(1, 4)]
    errors = []

    def work(i, db):
        try:
            for k in range(4):
                set_exclusion(db, f"P{i}{k}", "telephone", "", f"motif {i}{k}")
                equipe.sync(db, equipe.store(address, "greg", "g-secret-1"))
        except Exception as e:  # noqa: BLE001
            errors.append(repr(e))
    ts = [threading.Thread(target=work, args=x) for x in enumerate(dbs)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert not errors
    for db in dbs:
        equipe.sync(db, equipe.store(address, "greg", "g-secret-1"))
        assert len(rows(db, "SELECT 1 FROM exclusions")) == 16


def test_envoi_automatique(cloud, tmp_path):
    """Une exclusion faite dans la page part toute seule ; sans mot de passe, elle attend sans se perdre."""
    from acceleroap.serveur import handle
    root, url = cloud
    a = make(tmp_path, "A", source="dossier", dossier=str(root / "Dépôt étude"), utilisateur="greg")
    a.refresh(None, False)
    wait(a)
    a.password = "g-secret-1"
    equipe.share(a.db, url("greg", "equipe"), "Greg", a.password)
    shared = root / "equipe" / equipe.FILE
    handle(a, "exclusion", {"participant": "P01", "source": "telephone", "date": "2026-12-07", "motif": "oubli"})
    quiet_team(a)
    assert "oubli" in shared.read_text(encoding="utf-8")
    a.password = ""
    handle(a, "exclusion", {"participant": "P02", "source": "telephone", "date": "2026-12-07", "motif": "attente"})
    quiet_team(a)
    assert "attente" not in shared.read_text(encoding="utf-8")
    a.password = "g-secret-1"
    a.team_sync()
    assert "attente" in shared.read_text(encoding="utf-8")
    assert dt.datetime.fromisoformat(json.loads(shared.read_text(encoding="utf-8"))["journal"][-1]["le"]).tzinfo


def test_ligne_de_commande_et_debut(archives, tmp_path):
    from acceleroap.__main__ import main
    (tmp_path / "p.toml").write_text('[recueil]\ndebut = "2026-12-08"\n', encoding="utf-8")
    assert main(["base", str(archives), "-b", str(tmp_path / "x" / "e.sqlite"), "-c", str(tmp_path / "p.toml")]) == 0
    assert {r[0] for r in rows(tmp_path / "x" / "e.sqlite", "SELECT DISTINCT date FROM jours")} == {"2026-12-08"}
    update_database(archives, tmp_path / "x" / "e.sqlite", etude.load_config(), log=QUIET)
    assert len(rows(tmp_path / "x" / "e.sqlite", "SELECT DISTINCT date FROM jours")) == 2
