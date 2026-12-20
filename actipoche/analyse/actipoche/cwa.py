"""Import local Axivity CWA triaxial. Horloge du capteur sans conversion de fuseau.
Format : openmovementproject/openmovement, Docs/ax3/ax3-technical.md.
"""
from pathlib import Path
import datetime as dt
import re
import numpy as np
from .lecture import DayData, ExportData


class CwaDay:
    def __init__(self, path, start, end, times, widths, count, packing, scale):
        self.path, self.start, self.end = path, start, end
        self.times, self.widths = times, widths
        self.count, self.packing, self.scale = count, packing, scale

    def read(self):
        # Décode uniquement les blocs qui croisent cette journée.
        i = max(0, np.searchsorted(self.times, self.start) - 1)
        j = np.searchsorted(self.times, self.end)
        b = blocks(self.path)[i:j]
        t = (self.times[i:j,None] + self.widths[i:j,None] *
             (np.arange(self.count) / self.count)).ravel()
        lo, hi = np.searchsorted(t, [self.start, self.end])
        if self.packing == 0x30:
            u = b[:,30:510].view('<u4').reshape(-1)[lo:hi]
            scale = (1 << (u >> 30)).astype(np.float32) * (1000.0 / self.scale)
            xyz = np.empty((len(u),3), np.float32)
            for k in range(3):
                signed = ((u >> (10*k)) & 1023).astype(np.int16)
                xyz[:,k] = ((signed ^ 512) - 512) * scale
        else:
            xyz = b[:,30:510].view('<i2').reshape(-1,3)[lo:hi].astype(np.float32)
            xyz *= 1000.0 / self.scale
        return t[lo:hi], xyz


def blocks(path):
    raw = np.memmap(path, dtype='u1', mode='r')
    if len(raw)<1536 or len(raw)%512 or bytes(raw[:2])!=b'MD':
        raise ValueError('CWA tronqué ou en-tête MD absent')
    skip = int.from_bytes(raw[2:4], 'little') + 4
    if skip%512 or skip>=len(raw):
        raise ValueError('En-tête CWA invalide')
    return raw[skip:].reshape(-1,512)


def _segment(offset, secs, n, hz):
    """Calculer les bords des blocs sans interpoler entre deux enregistrements."""
    # Interpolation locale entre les horodatages corrigés de deux blocs.
    anchors = np.arange(len(offset))*n + offset
    # À 100 Hz, deux blocs de 80 mesures peuvent partager la même seconde.
    distinct = np.r_[True, np.diff(anchors)!=0]
    if np.any((~distinct[1:]) & (np.diff(secs)!=0)):
        raise ValueError('Horodatages CWA contradictoires')
    anchors, secs = anchors[distinct], secs[distinct]
    if np.any(np.diff(anchors)<=0):
        raise ValueError('Repères temporels non croissants')
    samples = np.arange(len(offset)+1)*n
    times = np.interp(samples, anchors, secs)
    for k in (0,-1):
        outside = samples<anchors[0] if k==0 else samples>anchors[-1]
        times[outside]=secs[k]+(samples[outside]-anchors[k])/hz
    widths = np.diff(times)*1000
    if np.any((widths<0.8*n*1000/hz)|(widths>1.2*n*1000/hz)):
        raise ValueError('Rupture temporelle CWA, vérifier le fichier original')
    return times


def read_cwa(path, correction_s=0):
    path = Path(path)
    b = blocks(path)
    def field(i, dtype):
        return np.ndarray(len(b), dtype, buffer=b, offset=i, strides=(512,)).astype(np.int64)
    def constant(a):
        if np.any(a!=a[0]):
            raise ValueError('Format ou session CWA variable, séparer les enregistrements')
        return int(a[0])
    if not np.all(field(0,'<u4')==0x01fc5841) or np.any(b.view('<u2').sum(axis=1)%65536):
        raise ValueError('Bloc AX absent ou somme de contrôle CWA invalide')
    seq = field(10,'<u4')
    constant(field(6,'<u4'))
    packing = constant(b[:,25])
    n = constant(field(28,'<u2'))
    if (packing,n) not in ((0x30,120),(0x32,80)):
        raise ValueError('Seuls les blocs AX complets à 3 axes (10 ou 16 bits) sont pris en charge')
    scale = 1 << (8 + constant((field(18,'<u2')>>13)&7))
    code = constant(b[:,24]) & 15
    hz = 3200.0 / (1 << (15-code))
    if hz<25:
        raise ValueError('Fréquence CWA inférieure à 25 Hz')
    stamp = field(14,'<u4')
    dates,index = np.unique(stamp>>17, return_inverse=True)
    epoch = dt.date(1970,1,1)
    days = [(dt.date(2000+int(d>>9),int(d>>5)&15,int(d)&31)-epoch).days for d in dates]
    hh,mm,ss = (stamp>>12)&31,(stamp>>6)&63,stamp&63
    if np.any((hh>=24)|(mm>=60)|(ss>=60)):
        raise ValueError('Heure CWA invalide')
    raw = field(4,'<u2')
    fraction = np.where(raw&32768,(raw&32767)/32768.,0.)
    offset = field(26,'<i2') + np.floor(fraction*hz)
    secs = np.asarray(days)[index]*86400 + hh*3600 + mm*60 + ss + fraction
    cuts = np.flatnonzero(np.diff(seq) != 1) + 1
    bounds = np.r_[0, cuts, len(b)]
    times = np.empty(len(b))
    widths = np.empty(len(b))
    gaps = []
    end = None
    for lo, hi in zip(bounds, bounds[1:]):
        edges = (_segment(offset[lo:hi], secs[lo:hi], n, hz) + correction_s)*1000
        if end is not None:
            if edges[0] < end - 0.001:
                raise ValueError("Séquences CWA qui se chevauchent ou horloge en recul. Vérifiez le fichier original.")
            if edges[0] > end + 0.001:
                gaps.append((float(end), float(edges[0])))
        times[lo:hi] = edges[:-1]
        widths[lo:hi] = np.diff(edges)
        end = edges[-1]
    duration = float(end - times[0])
    lost = sum(stop-start for start, stop in gaps)
    code_id = 'CWA_' + re.sub(r'[^A-Za-z0-9_-]', '_', path.stem)
    meta = dict(participant=code_id, source_capteur='Axivity CWA', fuseau='UTC',
                horloge='heure du capteur, sans conversion', frequence_nominale_hz=hz,
                interruptions_cwa=gaps, sequences_cwa=len(bounds)-1,
                interruption_s=round(lost/1000,3), interruption_pct=round(100*lost/duration,5),
                correction_s=correction_s, blocs_ax=len(b), mesures=len(b)*n, echelle_lsb_g=scale)
    result = ExportData(meta,{},[str(path)])
    for d in range(int(times[0]//86400000),int((times[-1]+widths[-1]*(n-1)/n)//86400000)+1):
        date = (epoch+dt.timedelta(days=d)).isoformat()
        chunk = CwaDay(path,d*86400000,(d+1)*86400000,times,widths,n,packing,scale)
        result.days[date] = DayData(date,raw=[chunk])
    return result
