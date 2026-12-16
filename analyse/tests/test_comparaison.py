from pathlib import Path
import json
import struct
import zipfile
import numpy as np
import pandas as pd
from acceleroap.appariement import inventory,run_pairs,agreement
from acceleroap.gt3x import read_gt3x


def packet(kind,s,data):
    b=struct.pack('<BBIH',30,kind,s,len(data))+data
    return b+bytes([255^int(np.bitwise_xor.reduce(np.frombuffer(b,'u1')))])


def fake(folder,code,index,kind):
    t0=1704456000
    stamp=pd.Timestamp(t0,unit='s')
    n=30*60*5
    i=np.arange(n)
    v=(np.sin(i*2*np.pi/15)*np.repeat([4,22,32,55,120],1800)).astype(int)
    phone=pd.DataFrame({'t_ms':np.rint(i*1000/30).astype(int),'x':0,'y':0,'z':np.rint(1000+(v*4.0+index*2*np.sin(i*2*np.pi/15)))})
    # One missing minute on the phone.
    phone=phone[(i<1800)|(i>=3600)]
    with zipfile.ZipFile(folder/(code+'.zip'),'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('meta.json',json.dumps({'participant':code,'fuseau':'UTC'}))
        z.writestr(f'{stamp.date()}/raw_{t0*1000}.csv',phone.to_csv(index=False))
    file=folder/(code+'.gt3x')
    with zipfile.ZipFile(file,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('info.txt','Serial Number: MOS0TEST\nSample Rate: 30\n')
        items=[packet(21,t0,struct.pack('<HHI',0,55,0x09400000))]
        for sec in range(300):
            raw=np.zeros((30,3),'<i2')
            raw[:,0]=-1
            raw[:,2]=256+v[sec*30:(sec+1)*30]+index
            if kind==0:
                a=raw[:,[1,0,2]].reshape(-1,2).astype(int)&4095
                data=np.column_stack([a[:,0]>>4,((a[:,0]&15)<<4)|(a[:,1]>>8),a[:,1]&255]).astype('u1').tobytes()
            else:
                data=raw.tobytes()
            items.append(packet(kind,t0+sec-7,data))
        z.writestr('log.bin',b''.join(items))
    return file,7


def test_pairs(tmp_path):
    links={p:fake(tmp_path,p,i,0 if i%2 else 26) for i,p in enumerate(['AAA001','BBB002','CCC003'])}
    phones=inventory(tmp_path)
    assert sorted(phones)==sorted(links)
    for p,(f,o) in links.items():
        exp=read_gt3x(f,p,o)
        t,x=next(iter(exp.days.values())).raw[0].read()
        assert t[0]==1704456000000 and x[0,0]==-4 and x[0,1]==0
    cfg=tmp_path/'test.toml'
    cfg.write_text('[comptes]\nactif=false\n[sorties]\nrapport_html=false\n',encoding='utf8')
    res=run_pairs(phones,links,tmp_path,2,str(cfg))
    out=res['dossier']
    assert res['explorateur'].exists() and res['excel'].exists()
    df=pd.read_csv(out/'jours.csv')
    assert df.commun_min.tolist()==[4,4,4]
    assert (df.port_ceinture_min==5).all()
    assert len(pd.read_csv(out/'minutes_communes.csv'))==12
    assert pd.read_csv(out/'confusion.csv').minutes.sum()==12
    for side in ['telephone','ceinture']:
        assert (out/side/'explorateur.html').is_file()
        assert (out/side/'synthese.xlsx').is_file()
        assert np.allclose(sum(df[f'pct_{k}_{side}'] for k in ['sedentaire','leger','modere','vigoureux']),100)
    assert (df.pas_total_ecart==df.pas_total_telephone-df.pas_total_ceinture).all()
    for pid in links:
        links[pid]=(links[pid][0],3600)
    no=run_pairs(phones,links,tmp_path,1,str(cfg))
    assert pd.read_csv(no['dossier']/'jours.csv').commun_min.sum()==0
    assert no['explorateur'].exists()


def test_icc():
    a=pd.DataFrame({'pas_total_telephone':[10,20,30],'pas_total_ceinture':[10,20,30]})
    assert agreement(a).iloc[0].ICC_A1==1
    a.pas_total_telephone+=5
    s=agreement(a).iloc[0]
    assert s.biais==5 and s.RMSE==5 and s.limite_basse==5 and s.ICC_A1<1

def test_cwa_pair(tmp_path):
    fake(tmp_path,'ABC123',0,26)
    p=tmp_path/'ABC123.cwa'
    h=bytearray(1024)
    h[:4]=b'MD\xfc\x03'
    assert pd.Timestamp(1704456000,unit='s').hour==12
    with p.open('wb') as f:
        f.write(h)
        for i in range(250):
            block=bytearray(512)
            sec,frac=divmod(i*120,100)
            stamp=(24<<26)|(1<<22)|(5<<17)|(12<<12)|((sec//60)<<6)|(sec%60)
            struct.pack_into('<2sHHIII',block,0,b'AX',508,17,0,i,stamp)
            struct.pack_into('<BBhH',block,24,0x4a,0x30,-frac,120)
            block[30:510]=struct.pack('<I',256<<20)*120
            struct.pack_into('<H',block,510,(-sum(struct.unpack('<256H',block)))&65535)
            f.write(block)
    cfg=tmp_path/'test.toml'
    cfg.write_text('[comptes]\nactif=false\n[sorties]\nrapport_html=false\n',encoding='utf8')
    res=run_pairs(inventory(tmp_path),{'ABC123':(p,0)},tmp_path,5,str(cfg))
    row=pd.read_csv(res['dossier']/'jours.csv').iloc[0]
    assert row.commun_min==4 and not row.retenu
    assert row.temps_sedentaire_min_ceinture==4
