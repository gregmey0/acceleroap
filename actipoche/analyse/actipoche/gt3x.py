"""GT3X log.bin, ACTIVITY and ACTIVITY2 per actigraph/GT3X-File-Format."""
from __future__ import annotations
from datetime import date, timedelta
from pathlib import Path
import math
import struct
import zipfile
import numpy as np
from .lecture import DayData, ExportData


class ActivityDay:
    def __init__(self, hz, kind):
        self.hz, self.kind = hz, kind
        self.payload = bytearray()
        self.seconds = []

    def read(self):
        if self.kind == 0:
            b = np.frombuffer(self.payload, 'u1').reshape(-1,3).astype(np.int16)
            x = np.empty((len(b),2),dtype=np.int16)
            x[:,0] = (b[:,0]<<4) | (b[:,1]>>4)
            x[:,1] = ((b[:,1]&15)<<8) | b[:,2]
            x = ((x^2048)-2048).reshape(-1,3)[:,[1,0,2]]
        else:
            x = np.frombuffer(self.payload,'<i2').reshape(-1,3)
        t = np.asarray(self.seconds,dtype=np.float64)[:,None]*1000 + np.arange(self.hz)*1000/self.hz
        return t.ravel(), np.rint(x.astype(np.float64)*(1000/self.scale)).astype(np.float32)


def read_gt3x(path, code, correction_s=0):
    path = Path(path)
    chunks = {}
    scales = set()
    last = None
    kind = None
    with zipfile.ZipFile(path) as z:
        names = {p.lower():p for p in z.namelist()}
        if not {'info.txt','log.bin'} <= names.keys():
            raise ValueError(f"{path.name} · GT3X sans info.txt et log.bin, format non pris en charge")
        info = z.read(names['info.txt']).decode('utf-8-sig',errors='replace')
        fields = {a.strip().lower():b.strip() for line in info.splitlines()
                  for a,sep,b in [line.partition(':')] if sep}
        hz = float(fields.get('sample rate','0'))
        if hz not in range(30,101,10):
            raise ValueError("Fréquence GT3X non prise en charge")
        hz = int(hz)
        with z.open(names['log.bin']) as f:
            while True:
                head = f.read(8)
                if not head:
                    break
                if len(head)!=8 or head[0]!=30:
                    raise ValueError("En-tête GT3X invalide")
                typ,sec,n = struct.unpack_from('<BIH',head,1)
                buf = f.read(n+1)
                if len(buf)!=n+1 or np.bitwise_xor.reduce(np.frombuffer(head+buf,'u1'))!=255:
                    raise ValueError("Enregistrement GT3X tronqué ou somme de contrôle invalide")
                if typ==21:
                    for space,key,val in struct.iter_unpack('<HHI',buf[:-1]):
                        if (space,key)==(0,55):
                            scales.add(math.ldexp(((val&0xffffff)^0x800000)-0x800000,
                                                  ((val>>24)^128)-128-23))
                if typ not in (0,26) or n<=1:
                    continue
                if n!=(hz*9//2 if typ==0 else hz*6) or kind not in (None,typ):
                    raise ValueError("GT3X incomplet ou codage variable")
                kind = typ
                sec += correction_s
                if last is not None and sec<=last:
                    raise ValueError("Doublon ou recul d’horloge GT3X")
                last = sec
                d = sec//86400
                if d not in chunks:
                    chunks[d] = ActivityDay(hz,typ)
                chunks[d].payload.extend(buf[:-1])
                chunks[d].seconds.append(sec)
    if not chunks or len(scales)>1:
        raise ValueError("GT3X sans activité ou échelle variable")
    default = {'NEO':341,'CLE':341,'MOS':256}.get(fields.get('serial number','')[:3],0)
    scale = next(iter(scales)) if scales else float(fields.get('acceleration scale',default))
    if not 1<=scale<=32768:
        raise ValueError("Échelle GT3X inconnue")
    meta = dict(participant=code, source_capteur="ActiGraph GT3X", fuseau="UTC",
                horloge="horodatage log.bin sans conversion de fuseau", correction_s=correction_s,
                frequence_nominale_hz=hz, echelle_lsb_g=scale)
    result = ExportData(meta,{},[str(path)])
    for d,chunk in chunks.items():
        chunk.scale=scale
        name=(date(1970,1,1)+timedelta(days=d)).isoformat()
        result.days[name]=DayData(name,raw=[chunk])
    return result
