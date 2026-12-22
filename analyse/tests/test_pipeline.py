"""Tests de l'outil d'analyse (pytest).

    cd analyse
    python -m pytest tests -q
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from acceleroap.analyse import run_analysis  # noqa: E402
from acceleroap.classification import mvpa_bouts, runs  # noqa: E402
from acceleroap.config import load_config  # noqa: E402
from acceleroap.lecture import _gunzip_tolerant, concat_raw, read_export  # noqa: E402
from acceleroap.pas import detect_steps  # noqa: E402
from acceleroap.resumes import intensity_gradient, mx_metrics  # noqa: E402
from acceleroap.simulation import JOURNEE_TYPE, simulate  # noqa: E402
from acceleroap.traitement import resample  # noqa: E402


@pytest.fixture(scope="module")
def sim(tmp_path_factory):
    d = tmp_path_factory.mktemp("sim")
    simulate(d, n_participants=1, n_days=1, seed=3)
    return d


def test_resample_grid_and_gaps():
    t = np.r_[np.arange(0, 2000, 20), np.arange(5000, 7000, 20)].astype(np.int64)
    xyz = np.tile([0, 0, 1000], (len(t), 1)).astype(np.float32)
    r = resample(t, xyz, 30, 1.0)
    assert r.n_gaps == 1
    assert len(np.unique(r.seg)) == 2
    # grille absolue : multiples de 1000/30 ms
    k = r.t_ms * 30 / 1000
    assert np.allclose(k, np.round(k))
    assert np.allclose(np.linalg.norm(r.xyz_g, axis=1), 1.0)


def test_steps_on_synthetic_walk():
    cfg = load_config()
    fs = 30
    t = np.arange(0, 120_000, 1000 / fs)
    f = 110 / 60
    vert = 1 + 0.3 * np.sin(2 * np.pi * f * t / 1000)
    xyz = np.column_stack([np.zeros_like(t), np.zeros_like(t), vert])
    steps = detect_steps(t, xyz, np.zeros(len(t), int), fs, cfg)
    assert abs(len(steps) - 220) <= 2


def test_no_steps_when_still():
    cfg = load_config()
    rng = np.random.default_rng(0)
    t = np.arange(0, 600_000, 1000 / 30)
    xyz = np.column_stack([rng.normal(0, 0.003, len(t)), rng.normal(0, 0.003, len(t)),
                           1 + rng.normal(0, 0.003, len(t))])
    assert len(detect_steps(t, xyz, np.zeros(len(t), int), 30, cfg)) == 0


def test_bouts_tolerance():
    m = np.array([1] * 3 + [0] + [1] * 7 + [0] * 5, bool)  # 11 min dont 1 non MVPA
    b = mvpa_bouts(m, np.ones(len(m), bool), 10, 0.8)
    assert b == [(0, 11)]
    assert runs(np.array([0, 1, 1, 0, 1], bool)) == [(1, 3), (4, 5)]


def test_intensity_metrics():
    rng = np.random.default_rng(1)
    e = rng.exponential(30, 12 * 60 * 8)
    ig, a, r2 = intensity_gradient(e, 5, 25, 4000)
    assert ig < 0 and 0 < r2 <= 1
    mx = mx_metrics(e, 5, [30, 60])
    assert mx["M30_mg"] >= mx["M60_mg"]


def test_truncated_gzip_is_readable():
    import gzip, zlib
    raw = ("t_ms,x,y,z\n" + "".join(f"{i},1,2,3\n" for i in range(5000))).encode()
    comp = zlib.compressobj(6, zlib.DEFLATED, 31)
    data = comp.compress(raw[:40000]) + comp.flush(zlib.Z_SYNC_FLUSH) + comp.compress(raw[40000:])
    out, complete = _gunzip_tolerant(data)  # pas de fin de flux : fichier tronqué
    assert not complete and out.startswith(b"t_ms") and len(out) >= 40000


def test_full_pipeline(sim, tmp_path):
    cfg = load_config()
    cfg["sorties"]["rapport_html"] = True
    res = run_analysis(sim, tmp_path / "res", cfg, log=lambda *a: None)
    days = res["jours"]
    truth = pd.read_csv(sim / "verite_terrain.csv")
    assert len(days) == 1
    true_steps = truth["pas"].sum()
    assert abs(days["pas_total"].iloc[0] - true_steps) / true_steps < 0.02
    walk_min = sum(d for a, d, c in JOURNEE_TYPE if c)
    assert abs(days["temps_mvpa_min"].iloc[0] - walk_min) <= 3
    assert days["duree_telephone_pose_min"].iloc[0] >= 70  # 80 min posé sur le bureau
    for f in ("synthese_jours.csv", "synthese_participants.csv", "profil_horaire.csv",
              "synthese.xlsx", "explorateur.html", "rapports/index.html", "rapports/bilan_P01.html"):
        assert (tmp_path / "res" / f).exists()


def test_realtime_port_matches_tool(sim):
    """Le portage Python de l'appli (temps réel) donne les mêmes pas que l'outil."""
    from appli_reference import run_reference
    cfg = load_config()
    exp = read_export(next(sim.glob("*.zip")))[0]
    t, xyz = concat_raw(exp.days[sorted(exp.days)[0]])
    t, xyz = t[: 30 * 60 * 50], xyz[: 30 * 60 * 50]  # 30 premières minutes
    _, steps_ref = run_reference(t, xyz)
    r = resample(t, xyz, 30, 1.0)
    steps = detect_steps(r.t_ms, r.xyz_g, r.seg, 30, cfg)
    assert np.allclose(np.sort(steps_ref), np.sort(steps))


def test_study_database_no_duplicates(tmp_path):
    """Base cumulée : renvoi d'une journée et nouvel arrivant, sans doublon."""
    import shutil
    import sqlite3
    from acceleroap.base import update_database
    depot, db = tmp_path / "depot", tmp_path / "etude" / "etude.sqlite"
    simulate(depot, n_participants=1, n_days=1, seed=4, par_jour=True)
    cfg = load_config()
    cfg["sorties"]["rapport_html"] = False
    quiet = lambda *a: None  # noqa: E731
    r1 = update_database(depot, db, cfg, log=quiet)
    assert r1["participants_mis_a_jour"] == ["P01"]
    assert update_database(depot, db, cfg, log=quiet)["participants_mis_a_jour"] == []
    z = next(depot.glob("*.zip"))
    shutil.copy(z, depot / (z.stem + " (2).zip"))  # renvoi renommé par Nextcloud
    simulate(depot, n_participants=1, n_days=1, seed=8, par_jour=True, premier_participant=2)
    r3 = update_database(depot, db, cfg, log=quiet)
    assert sorted(r3["participants_mis_a_jour"]) == ["P01", "P02"]
    con = sqlite3.connect(db)
    n, n_unique = con.execute("SELECT COUNT(*), COUNT(DISTINCT participant || date) FROM jours").fetchone()
    assert n == n_unique == 2
    dup = con.execute("SELECT COUNT(*) - COUNT(DISTINCT participant || t_ms) FROM minutes").fetchone()[0]
    assert dup == 0
    con.close()
    assert db.with_suffix(".xlsx").exists()


def test_direct_nextcloud_retrieval(tmp_path, monkeypatch):
    """Récupération directe sur un serveur WebDAV factice puis mise à jour de la base."""
    import sqlite3
    from mock_webdav import serve
    from acceleroap.__main__ import main
    remote = tmp_path / "nextcloud_depot"
    simulate(remote, n_participants=1, n_days=1, seed=6, par_jour=True)
    (remote / "test_connexion_P01.txt").write_text("test")
    (remote / "verite_terrain.csv").unlink()
    srv, url = serve(remote)
    try:
        db = tmp_path / "etude" / "etude.sqlite"
        monkeypatch.setenv("ACCELEROAP_MDP", "secret")
        assert main(["base", "--nextcloud", url, "--utilisateur", "greg", "-b", str(db)]) == 0
        local = tmp_path / "etude" / "archives_recues"
        assert len(list(local.glob("*.zip"))) == 1 and not list(local.glob("*.txt"))
        con = sqlite3.connect(db)
        assert con.execute("SELECT COUNT(*) FROM jours").fetchone()[0] == 1
        con.close()
        # deuxième passage : rien à télécharger
        assert main(["base", "--nextcloud", url, "--utilisateur", "greg", "-b", str(db)]) == 0
        monkeypatch.setenv("ACCELEROAP_MDP", "mauvais")
        assert main(["base", "--nextcloud", url, "--utilisateur", "greg", "-b", str(db)]) == 1
    finally:
        srv.shutdown()


def test_deuxieme_investigateur_dossier_partage(tmp_path, monkeypatch):
    """Un 2e investigateur lit le dépôt partagé avec son compte : chemin avec espaces et accents."""
    from mock_webdav import serve
    from acceleroap.__main__ import main
    from acceleroap.nextcloud import normalize_url
    assert normalize_url("https://c.fr/dav/files/x/Partagés avec moi/D/") == "https://c.fr/dav/files/x/Partag%C3%A9s%20avec%20moi/D/"
    assert normalize_url("https://c.fr/dav/files/x/A%20B") == "https://c.fr/dav/files/x/A%20B"
    remote = tmp_path / "depot"
    simulate(remote, n_participants=1, n_days=1, seed=8, par_jour=True)
    (remote / "verite_terrain.csv").unlink()
    srv, url = serve(remote, user="inv2", password="mdp2",
                     prefix="/remote.php/dav/files/inv2/Partagés avec moi/AcceleroAP_depot")
    try:
        monkeypatch.setenv("ACCELEROAP_MDP", "mdp2")
        db = tmp_path / "inv2" / "etude.sqlite"
        assert main(["base", "--nextcloud", url, "--utilisateur", "inv2", "-b", str(db)]) == 0
        assert len(list((tmp_path / "inv2" / "archives_recues").glob("*.zip"))) == 1
    finally:
        srv.shutdown()
