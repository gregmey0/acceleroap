import json
from zipfile import ZipFile

from actipoche.duo_ui import mixed_folder, sources, suggestions


def export(path, code):
    with ZipFile(path, "w") as archive:
        archive.writestr("meta.json", json.dumps({"participant": code}))
        archive.writestr("2026-12-01/raw_123.csv", "t_ms,x,y,z\\n")


def test_dossier_commun(tmp_path):
    export(tmp_path / "export_1.zip", "P01")
    export(tmp_path / "export_2.zip", "P01")
    export(tmp_path / "P01.zip", "P02")
    assert not mixed_folder(tmp_path)
    (tmp_path / "p01.CWA").touch()
    (tmp_path / "89917_0000000000.cwa").touch()
    assert mixed_folder(tmp_path)
    temp = tmp_path / "scratch"
    phones, belts = sources(str(tmp_path), "", temp)
    assert len(phones["P01"]) == 2
    assert suggestions(phones, belts, temp) == {"P01": ["p01.CWA"], "P02": []}
    nested = tmp_path / "session"
    nested.mkdir()
    (nested / "P01.cwa").touch()
    phones, belts = sources(str(tmp_path), "", temp)
    assert len(suggestions(phones, belts, temp)["P01"]) == 2
