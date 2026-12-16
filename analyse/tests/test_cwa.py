import struct
import numpy as np
import pytest
from acceleroap.lecture import read_export, peek_export, find_exports, concat_raw
from acceleroap.analyse import run_analysis
from acceleroap.config import load_config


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
