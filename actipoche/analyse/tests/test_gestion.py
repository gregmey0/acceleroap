from contextlib import closing
from pathlib import Path
import sqlite3

from actipoche.gestion import TABLES, database, manage, new_study, planned, roster


def study(tmp_path):
    settings = new_study(tmp_path / "etude A")
    db = database(settings)
    with closing(sqlite3.connect(db)) as con, con:
        con.execute("CREATE TABLE infos(cle TEXT PRIMARY KEY, valeur TEXT)")
        con.execute("CREATE TABLE fichiers(chemin TEXT PRIMARY KEY, empreinte TEXT, participants TEXT)")
        con.execute("INSERT INTO fichiers VALUES ('test.zip','hash','P1|P2')")
        for table in TABLES:
            con.execute(f"CREATE TABLE {table}(participant TEXT)")
            con.executemany(f"INSERT INTO {table} VALUES (?)", [('P1',), ('P2',)])
    return settings, db


def test_retrait_et_retour(tmp_path):
    s, db = study(tmp_path)
    source = Path(s['dossier']) / 'test.zip'
    source.touch()
    db.with_suffix('.xlsx').touch()
    backup = manage(s, 'remove', tmp_path, planned(s, 'remove')[1], 'P1')
    assert roster(backup / db.name) == (['P1', 'P2'], [])
    assert roster(db) == (['P2'], ['P1'])
    assert source.exists() and not db.with_suffix('.xlsx').exists()
    with closing(sqlite3.connect(db)) as con:
        for table in TABLES + ('fichiers',):
            column = 'participants' if table == 'fichiers' else 'participant'
            assert con.execute(f"SELECT {column} FROM {table}").fetchall() == [('P2',)]
    manage(s, 'restore', tmp_path, planned(s, 'restore')[1], 'P1')
    assert roster(db) == (['P2'], [])


def test_cache_et_protection(tmp_path):
    s, db = study(tmp_path)
    cache = db.parent / 'archives_recues'
    cache.mkdir()
    (cache / '.actipoche_etags.json').write_text('{"cloud.zip":"abc"}')
    for name in ['cloud.zip','manuel.zip','source.cwa']:
        (cache / name).touch()
    files = planned(s,'clear')[1]
    for folder, preview in [(cache,files), (tmp_path,[])]:
        try:
            manage(s,'clear',folder,preview)
        except ValueError:
            pass
        else:
            raise AssertionError('Opération non protégée')
        assert db.exists()
    backup = manage(s,'clear',tmp_path,files)
    assert (backup / 'archives_recues' / 'cloud.zip').exists()
    assert not db.exists() and not (cache / 'cloud.zip').exists()
    assert (cache / 'manuel.zip').exists() and (cache / 'source.cwa').exists()


def test_comparaison(tmp_path):
    s, db = study(tmp_path)
    folder = Path(s['resultats']) / 'Comparaison_20261218_131210_000001'
    folder.mkdir()
    for name in ['appariement.csv','comparaison.html','notes.csv','original.cwa']:
        (folder / name).touch()
    manage(s,'results',tmp_path,planned(s,'results')[1])
    assert db.exists() and (folder/'notes.csv').exists() and (folder/'original.cwa').exists()
    assert not (folder/'comparaison.html').exists()
