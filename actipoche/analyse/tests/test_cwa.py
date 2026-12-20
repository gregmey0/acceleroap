import struct
import numpy as np
import pytest
from actipoche.lecture import read_export, peek_export, find_exports, concat_raw
from actipoche.analyse import run_analysis
from actipoche.config import load_config


def example(path, packed=True):
    header = bytearray(1024)
    header[:4] = b'MD\xfc\x03'
    with path.open('wb') as f:
        f.write(header)
        n = 120 if packed else 80
        for seq in range(120):
            b = bytearray(512)
            sec, part = divmod(seq*n,100)
            day = 5 if sec < 60 else 6
            stamp = (24<<26)|(1<<22)|(day<<17)
            if day==5:
                stamp |= (23<<12)|(59<<6)|sec
            else:
                stamp |= ((sec-60)//60<<6)|((sec-60)%60)
            struct.pack_into('<2sHHIII', b,0,b'AX',508,17,0,seq,stamp)
            struct.pack_into('<BBhH', b,24,0x4a,0x30 if packed else 0x32,-part,n)
            b[30:510] = (struct.pack('<I',(1<<30)|(128<<20)|1023) if packed else
                         struct.pack('<hhh',-2,0,256))*n
            struct.pack_into('<H', b,510,(-sum(struct.unpack('<256H',b)))&65535)
            f.write(b)


@pytest.mark.parametrize('packed',[True,False])
def test_cwa(tmp_path,packed):
    p=tmp_path/'P01.CWA'
    example(p,packed)
    assert find_exports(tmp_path)==[p]
    assert peek_export(p)==[('CWA_P01',['2024-01-05','2024-01-06'])]
    exp=read_export(p)[0]
    t,x=concat_raw(exp.days['2024-01-05'])
    assert len(t)==6000
    np.testing.assert_allclose(x[0],[-2000/256,0,1000])
    assert np.allclose(np.diff(t),10,atol=0.001,rtol=0)  # tolérance de 1 µs sur des millisecondes Unix
    if packed:
        cfg=load_config()
        cfg['sorties'].update(excel=False,rapport_html=False)
        cfg['comptes']['actif']=False
        result=run_analysis(p,tmp_path/'results',cfg)
        assert len(result['jours'])==2
        assert (tmp_path/'results'/'explorateur.html').exists()
    with p.open('r+b') as f:
        f.seek(1024+32)
        f.write(b'X')
    with pytest.raises(ValueError,match='contrôle'):
        read_export(p)


@pytest.mark.parametrize('packed',[True,False])
def test_cwa_restart(tmp_path,packed):
    from actipoche.cwa import read_cwa
    from actipoche.analyse import analyse_participant
    path = tmp_path/'resume.cwa'
    example(path,packed)
    data = path.read_bytes()
    # Une interruption de moins d'une seconde doit aussi exclure la minute touchée.
    i = 1024 + 20*512
    tail = bytearray(data[i+512:])
    for j in range(len(tail)//512):
        struct.pack_into('<I',tail,512*j+10,j)
        check = -sum(struct.unpack_from('<255H',tail,512*j)) & 65535
        struct.pack_into('<H',tail,512*j+510,check)
    path.write_bytes(data[:i]+tail)
    exp = read_cwa(path)
    assert exp.meta['sequences_cwa']==2
    assert exp.meta['interruption_s']==pytest.approx(1.2 if packed else 0.8)
    t,_ = concat_raw(exp.days['2024-01-05'])
    assert np.max(np.diff(t))==pytest.approx(exp.meta['interruption_s']*1000+10,abs=0.01)
    cfg = load_config()
    cfg['comptes']['actif']=False
    res = analyse_participant(exp,cfg)
    assert '2024-01-05' not in res.minutes
    assert '2024-01-06' in res.minutes


def test_repeated_recording_rejected(tmp_path):
    from actipoche.cwa import read_cwa
    path = tmp_path/'overlap.cwa'
    example(path)
    data = path.read_bytes()
    path.write_bytes(data+data[1024:])
    with pytest.raises(ValueError,match='chevauchent'):
        read_cwa(path)
