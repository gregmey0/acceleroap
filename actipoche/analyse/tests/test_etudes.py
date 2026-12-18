from unittest.mock import patch
from actipoche.interface import cloud_diff, save_settings, recent_studies
from actipoche.nextcloud import STATE


def test_etudes_recentes(tmp_path):
    with patch('actipoche.interface._settings_path', return_value=tmp_path/'interface.json'):
        for name in ['A','B','A']:
            save_settings(dict(sortie='base',base=name,password='secret',dossier='imports'+name))
        studies=recent_studies()
        assert [x['base'] for x in studies]==['A','B']
        assert studies[1]['dossier']=='importsB'
        assert 'secret' not in (tmp_path/'etudes.json').read_text()


def test_apercu_sans_modification(tmp_path):
    (tmp_path/STATE).write_text('{"A.zip":"1","B.zip":"2"}')
    for file in ('A.zip','B.zip','C.zip'):
        (tmp_path/file).write_bytes(b'x')
    remote=[dict(nom=k+'.zip',taille=1,etag='1') for k in 'ABD']
    assert {i['nom']:i['etat'] for i in cloud_diff(remote,tmp_path)}=={
        'A.zip':'À jour','B.zip':'À actualiser','C.zip':'Local seul','D.zip':'Nouveau'}
    assert (tmp_path/'C.zip').read_bytes()==b'x' and not (tmp_path/'D.zip').exists()
