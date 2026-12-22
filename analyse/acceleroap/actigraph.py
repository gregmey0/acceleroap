"""Lecture des fichiers ActiGraph .gt3x (archive contenant info.txt et log.bin).

Format décrit par ActiGraph (github.com/actigraph/GT3X-File-Format) : chaque enregistrement de
log.bin a un en-tête de 8 octets (0x1E, type, seconde, taille), son contenu et une somme de
contrôle. Sont lus les enregistrements d'accélération ACTIVITY (type 0, 12 bits) et ACTIVITY2
(type 26, 16 bits) : une seconde de mesures chacun.

Comme pour l'Axivity, l'horloge du capteur est à l'heure locale de l'ordinateur qui l'a
programmé et ne suit pas les changements d'heure ; elle est convertie en temps universel.
"""
from __future__ import annotations

import math
import re
import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .axivity import _day_bounds_utc, _local_dates, utc_offset_s
from .lecture import DayData, ExportData

_SCALES = {"NEO": 341.0, "CLE": 341.0, "MOS": 256.0}     # à défaut d'échelle dans le fichier
_TICKS = 621_355_968_000_000_000                          # 1er janvier 1970 en « ticks » .NET


class Gt3xError(ValueError):
    pass


@dataclass
class Gt3xChunk:
    """Secondes d'une journée, décodées à la demande (mêmes champs que RawChunk)."""
    payload: bytearray
    seconds_utc: np.ndarray
    hz: int
    kind: int
    scale: float
    name: str
    complete: bool = True

    def load(self) -> tuple[np.ndarray, np.ndarray]:
        if self.kind == 0:                    # couples de valeurs sur 12 bits, axes y, x, z
            b = np.frombuffer(self.payload, "u1").reshape(-1, 3).astype(np.int16)
            v = np.empty((len(b), 2), np.int16)
            v[:, 0] = (b[:, 0] << 4) | (b[:, 1] >> 4)
            v[:, 1] = ((b[:, 1] & 15) << 8) | b[:, 2]
            v = ((v ^ 2048) - 2048).reshape(-1, 3)[:, [1, 0, 2]]
        else:                                 # 16 bits, axes x, y, z
            v = np.frombuffer(self.payload, "<i2").reshape(-1, 3)
        t = self.seconds_utc[:, None] * 1000.0 + np.arange(self.hz) * 1000.0 / self.hz
        return np.round(t.ravel()).astype(np.int64), (v.astype(np.float32) * (1000.0 / self.scale)).astype(np.float32)


def _info(z: zipfile.ZipFile, path: Path) -> tuple[dict, str]:
    names = {n.lower(): n for n in z.namelist()}
    if not {"info.txt", "log.bin"} <= set(names):
        raise Gt3xError(f"{path.name} : fichier GT3X d'un ancien format (sans log.bin), non pris en charge")
    text = z.read(names["info.txt"]).decode("utf-8-sig", errors="replace")
    fields = {}
    for line in text.splitlines():
        k, sep, v = line.partition(":")
        if sep:
            fields[k.strip().lower()] = v.strip()
    return fields, names["log.bin"]


def _open(path: Path) -> zipfile.ZipFile:
    try:
        return zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as e:
        raise Gt3xError(f"{path.name} : ce n'est pas un fichier ActiGraph .gt3x lisible") from e


def peek_gt3x(path: str | Path, tz: str = "Europe/Paris", correction_s: float = 0) -> tuple[str, list[str]]:
    """Modèle et dates couvertes, d'après info.txt (rapide)."""
    path = Path(path)
    with _open(path) as z:
        f, _ = _info(z, path)
    model = f"n°{f['serial number']}" if f.get("serial number") else ""

    def ticks(key):
        v = f.get(key, "")
        s = (int(v) - _TICKS) / 1e7 if re.fullmatch(r"\d{17,19}", v) else None
        return s if s and s > 9e8 else None
    a = ticks("start date")
    b = ticks("last sample time") or ticks("download date") or ticks("stop date")
    if a is None or b is None or b < a:
        exp = read_gt3x(path, "x", tz, correction_s)
        return model, sorted(exp.days)
    off = utc_offset_s(a, tz)
    d0, d1 = _local_dates(np.array([a, b]) - off + correction_s, tz)
    return model, [str(np.datetime64(int(d), "D")) for d in range(int(d0), int(d1) + 1)]


def read_gt3x(path: str | Path, code: str, tz: str = "Europe/Paris", correction_s: float = 0) -> ExportData:
    path = Path(path)
    seconds: list[int] = []
    payload = bytearray()
    scale, kind, bad = None, None, 0
    with _open(path) as z:
        fields, log = _info(z, path)
        hz = float(fields.get("sample rate", "0").replace(",", ".") or 0)
        if hz not in range(30, 101, 10):
            raise Gt3xError(f"{path.name} : fréquence de {hz:g} Hz non prise en charge (30 à 100 Hz)")
        hz = int(hz)
        with z.open(log) as fh:
            while True:
                head = fh.read(8)
                if len(head) < 8:
                    break
                if head[0] != 0x1E:
                    raise Gt3xError(f"{path.name} : structure de log.bin inattendue")
                typ, sec, n = struct.unpack_from("<BIH", head, 1)
                body = fh.read(n + 1)
                if len(body) != n + 1:
                    break                                          # fin de fichier tronquée
                if typ not in (0, 21, 26):
                    continue
                if (int(np.bitwise_xor.reduce(np.frombuffer(head + body, "u1"))) ^ 0xFF) != 0:
                    bad += 1
                    continue
                if typ == 21:                                      # paramètres : échelle du capteur
                    for space, key, val in struct.iter_unpack("<HHI", body[: n - n % 8]):
                        if (space, key) == (0, 55):
                            frac = ((val & 0xFFFFFF) ^ 0x800000) - 0x800000
                            scale = math.ldexp(frac, ((val >> 24) ^ 128) - 128 - 23)
                    continue
                if n <= 1:                                         # capteur en veille (immobile)
                    continue
                if n != (hz * 9 // 2 if typ == 0 else hz * 6) or kind not in (None, typ):
                    bad += 1
                    continue
                if seconds and sec <= seconds[-1]:
                    bad += 1                                       # horloge qui recule ou doublon
                    continue
                kind = typ
                seconds.append(sec)
                payload += body[:-1]
    if not seconds:
        raise Gt3xError(f"{path.name} : aucune mesure d'accélération")
    if scale is None:
        txt = fields.get("acceleration scale", "").replace(",", ".")
        scale = float(txt) if re.fullmatch(r"\d+(\.\d+)?", txt) else _SCALES.get(fields.get("serial number", "")[:3], 0.0)
    if not 1 <= scale <= 32768:
        raise Gt3xError(f"{path.name} : échelle du capteur inconnue")
    s = np.asarray(seconds, dtype=np.float64)
    off = utc_offset_s(float(s[0]), tz)
    utc = s - off + correction_s
    size = hz * 9 // 2 if kind == 0 else hz * 6
    day_of = _local_dates(utc, tz)
    days = {}
    for d in np.unique(day_of):
        i = np.flatnonzero(day_of == d)
        date = str(np.datetime64(int(d), "D"))
        chunk = Gt3xChunk(payload[int(i[0]) * size:(int(i[-1]) + 1) * size], utc[i[0]:i[-1] + 1], hz, kind, scale, path.name)
        days[date] = DayData(date=date, raw=[chunk])
    meta = {"participant": code, "source": "axivity", "fuseau": tz, "fabricant": "ActiGraph",
            "modele": f"n°{fields.get('serial number', '?')}", "frequence_nominale_hz": hz,
            "decalage_horloge_capteur_h": off / 3600.0, "blocs_invalides": bad, "fichier": path.name}
    return ExportData(meta=meta, days=days, sources=[str(path)])
