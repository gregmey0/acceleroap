from types import SimpleNamespace
import numpy as np
import pandas as pd
from actipoche.appariement import restrict_cwa


def test_sparse_clock_and_dst():
    class Reader:
        start = 0
        def read(self):
            return np.array([self.start]), np.array([[self.end, 0, 0]])
    day = SimpleNamespace(raw=[Reader()])
    belt = SimpleNamespace(days={'A':day,'B':None})
    frame = pd.DataFrame(dict(t_local=pd.to_datetime([
        '2025-10-26 00:01','2025-10-26 00:02','2025-10-26 00:03',
        '2025-10-26 02:12','2025-10-26 02:12','2025-10-26 08:00','2025-10-26 08:01']),
        has_data=[True,True,False,True,True,True,True],
        periode=[True]*6+[False]))
    restrict_cwa(belt, SimpleNamespace(minutes={'A':frame}), print)
    assert list(belt.days)==['A']
    times, axes = day.raw[0].read()
    assert list(times)==[60000,480*60000]
    assert list(axes[:,0])==[180000,481*60000]


def test_cloud_only_current_files(tmp_path, monkeypatch):
    from actipoche import nextcloud, duo_ui
    files = [{'nom':'new.zip'}]
    monkeypatch.setattr(nextcloud,'list_zips',lambda *args:files)
    monkeypatch.setattr(nextcloud,'sync_folder',lambda *args,**kwargs:None)
    monkeypatch.setattr(duo_ui,'inventory',lambda folder,files:files)
    (tmp_path/'old.zip').touch()
    assert duo_ui.cloud_phones(dict(webdav='url',utilisateur='a'),'x',tmp_path)==[tmp_path/'new.zip']
