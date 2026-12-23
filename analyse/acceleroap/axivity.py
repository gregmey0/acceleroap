"""Lecture des fichiers des capteurs Axivity AX3 / AX6 (.cwa).

Format décrit par Open Movement (openmovement/Docs/ax3/ax3-technical.md) :

* un en-tête « MD » (1024 octets en général ; sa longueur est donnée par les octets 2-3) ;
* des blocs de 512 octets « AX » : horodatage de l'horloge du capteur, code de fréquence,
  nombre d'axes et codage des mesures, puis 480 octets de mesures et une somme de contrôle.

Deux codages sont lus : 3 axes compressés sur 32 bits (120 mesures par bloc, cas habituel de
l'AX3) et entiers 16 bits (80 mesures à 3 axes par bloc ; pour l'AX6 avec gyroscope, seules
les 3 composantes de l'accélération sont gardées).

L'horloge du capteur est réglée à l'heure de l'ordinateur au moment de la programmation
(OmGui) et ne suit pas les changements d'heure : elle est convertie en temps universel avec
le décalage du fuseau `[axivity] fuseau` au début de l'enregistrement, puis les journées sont
découpées selon l'heure locale réelle, comme pour les téléphones.

Le signal n'est décodé qu'au moment où l'analyse traite la journée (`CwaChunk.load`) : un
enregistrement d'une semaine à 100 Hz n'est jamais entièrement en mémoire.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .lecture import DayData, ExportData

BLOCK = 512
_OMGUI_NAME = re.compile(r"^\d+_\d+$")      # nom donné par OmGui : <n° du capteur>_<session>


class CwaError(ValueError):
    pass


# --------------------------------------------------------------------------- en-tête et blocs
def _blocks(path: Path) -> tuple[np.ndarray, np.ndarray]:
    raw = np.memmap(path, dtype=np.uint8, mode="r")
    if len(raw) < 1024 + BLOCK or bytes(raw[:2]) != b"MD":
        raise CwaError(f"{path.name} : ce n'est pas un fichier Axivity .cwa (en-tête « MD » absent)")
    hlen = int(raw[2]) | int(raw[3]) << 8
    skip = hlen + 4 if (hlen + 4) % BLOCK == 0 else 1024
    n = (len(raw) - skip) // BLOCK
    if n <= 0:
        raise CwaError(f"{path.name} : aucun bloc de mesures")
    return raw[:skip], raw[skip:skip + n * BLOCK].reshape(n, BLOCK)


def _u16(b: np.ndarray, off: int) -> np.ndarray:
    return b[:, off].astype(np.int64) | (b[:, off + 1].astype(np.int64) << 8)


def _u32(b: np.ndarray, off: int) -> np.ndarray:
    return _u16(b, off) | (_u16(b, off + 2) << 16)


def _valid(b: np.ndarray) -> np.ndarray:
    """Blocs « AX » complets dont la somme de contrôle est juste."""
    ax = (b[:, 0] == ord("A")) & (b[:, 1] == ord("X"))
    ok = (np.ascontiguousarray(b).view("<u2").sum(axis=1, dtype=np.uint64) & 0xFFFF) == 0
    return ax & ok & (_u16(b, 28) > 0)


@dataclass
class CwaInfo:
    device_id: int
    modele: str
    frequence_hz: float
    plage_g: int


def _header_info(h: np.ndarray, first_block: np.ndarray) -> CwaInfo:
    hw = int(h[4])
    dev = int(h[5]) | int(h[6]) << 8
    upper = int(h[11]) | int(h[12]) << 8
    if upper != 0xFFFF:
        dev |= upper << 16
    modele = {0x64: "AX6", 0x17: "AX3", 0x00: "AX3", 0xFF: "AX3"}.get(hw, f"AX (type {hw:#04x})")
    rate = int(first_block[24])
    return CwaInfo(dev, modele, 3200.0 / (1 << (15 - (rate & 0x0F))), 16 >> (rate >> 6))


def participant_id(path: Path, info: CwaInfo) -> str:
    """Code du participant : le nom du fichier, sauf nom automatique d'OmGui (n° du capteur)."""
    stem = path.stem
    if _OMGUI_NAME.match(stem):
        return f"{info.modele}_{info.device_id}"
    return re.sub(r"[^\w-]", "_", stem) or f"{info.modele}_{info.device_id}"


# --------------------------------------------------------------------------- horloge
def _block_times(b: np.ndarray, fs: float, n_per_block: int) -> np.ndarray:
    """Heure locale (s, horloge du capteur) de la première mesure de chaque bloc.

    L'horodatage d'un bloc est une seconde entière, valable pour la mesure n° `offset`
    du bloc (octets 26-27) ; la partie fractionnaire (octets 4-5) correspond au même instant
    et ne change pas ce repère. Les blocs aberrants (horloge qui recule ou qui saute) sont
    remplacés par l'extrapolation à la fréquence nominale.
    """
    ts = _u32(b, 14)
    sec = pd.to_datetime(dict(
        year=(ts >> 26) + 2000, month=(ts >> 22) & 0x0F, day=(ts >> 17) & 0x1F,
        hour=(ts >> 12) & 0x1F, minute=(ts >> 6) & 0x3F, second=ts & 0x3F), errors="coerce")
    if sec.isna().any():
        raise CwaError("horodatage de bloc invalide")
    sec = sec.to_numpy().astype("datetime64[ns]").astype(np.int64) / 1e9
    off = _u16(b, 26)
    off = np.where(off >= 32768, off - 65536, off).astype(np.float64)
    t0 = sec - off / fs
    return t0


# --------------------------------------------------------------------------- mesures
def _decode_block_samples(b: np.ndarray, hw_ax6: bool) -> np.ndarray:
    """Accélérations (g) de blocs de même codage : tableau (n_blocs * n, 3)."""
    axes_bps = int(b[0, 25])
    n_axes, bps = axes_bps >> 4, axes_bps & 0x0F
    data = np.ascontiguousarray(b[:, 30:510])
    if bps == 0:                                    # 3 axes compressés sur 32 bits
        if n_axes != 3:
            raise CwaError("codage compressé avec un nombre d'axes inattendu")
        p = data.view("<u4").reshape(-1)
        e = (p >> 30).astype(np.int32)
        out = np.empty((len(p), 3), np.float32)
        for k in range(3):
            v = ((p >> (10 * k)) & 0x3FF).astype(np.int32)
            v = np.where(v >= 512, v - 1024, v)
            out[:, k] = (v << e).astype(np.float32) / 256.0
        return out
    if bps == 2:                                    # entiers 16 bits
        v = data.view("<i2").reshape(len(b), -1)
        n = int(_u16(b[:1], 28)[0])
        v = v[:, : n * n_axes].reshape(len(b), n, n_axes)
        acc = v[:, :, 3:6] if n_axes >= 6 else v[:, :, 0:3]      # AX6 : gyro puis accéléro
        light = _u16(b, 18)
        if hw_ax6:
            scale = (1 << (8 + ((light >> 13) & 0x07))).astype(np.float32)
        else:
            scale = np.full(len(b), 256.0, np.float32)
        return (acc.astype(np.float32) / scale[:, None, None]).reshape(-1, 3)
    raise CwaError(f"codage des mesures non pris en charge ({axes_bps:#04x})")


@dataclass
class CwaChunk:
    """Morceau de signal d'une journée, décodé à la demande (mêmes champs que RawChunk)."""
    path: Path
    block_start: int
    block_stop: int
    day_start_utc: float         # bornes de la journée (heure locale réelle), en s UTC
    day_end_utc: float
    t_block_utc: np.ndarray      # heure UTC de la première mesure de chaque bloc de la plage
    hw_ax6: bool
    name: str
    complete: bool = True

    def load(self) -> tuple[np.ndarray, np.ndarray]:
        _, b = _blocks(self.path)
        b = b[self.block_start:self.block_stop]
        keep = _valid(b)
        b = b[keep]
        t0 = self.t_block_utc[keep]
        if not len(b):
            return np.zeros(0, np.int64), np.zeros((0, 3), np.float32)
        xyz_parts, t_parts = [], []
        # par groupe de blocs de même codage (un fichier n'en a normalement qu'un)
        codes = b[:, 25].astype(np.int32) * 65536 + _u16(b, 28).astype(np.int32)
        cuts = np.flatnonzero(np.diff(codes)) + 1
        for s, e in zip(np.r_[0, cuts], np.r_[cuts, len(b)]):
            bb = b[s:e]
            n = int(_u16(bb[:1], 28)[0])
            fs = 3200.0 / (1 << (15 - (int(bb[0, 24]) & 0x0F)))
            tb = t0[s:e]
            step = np.append(np.diff(tb), n / fs) / n
            # trou d'enregistrement ou horloge déréglée : fréquence nominale dans le bloc
            step = np.where((step > 0.5 / fs) & (step < 2.0 / fs), step, 1.0 / fs)
            t = (tb[:, None] + np.arange(n)[None, :] * step[:, None]).ravel()
            sel = (t >= self.day_start_utc) & (t < self.day_end_utc)
            xyz_parts.append(_decode_block_samples(bb, self.hw_ax6)[sel])
            t_parts.append(np.round(t[sel] * 1000.0).astype(np.int64))
        t_ms = np.concatenate(t_parts)
        xyz = np.concatenate(xyz_parts) * 1000.0
        return t_ms, xyz.astype(np.float32)

    # compatibilité avec le code qui lit directement RawChunk.t_ms / xyz_mg
    @property
    def t_ms(self) -> np.ndarray:
        return self.load()[0]

    @property
    def xyz_mg(self) -> np.ndarray:
        return self.load()[1]


def utc_offset_s(t_local_first: float, tz: str) -> float:
    """Décalage UTC (s) du fuseau à l'heure locale donnée (début de l'enregistrement)."""
    naive = pd.Timestamp(int(round(t_local_first)), unit="s")
    loc = naive.tz_localize(tz, ambiguous=True, nonexistent="shift_forward")
    return float((naive.tz_localize("UTC") - loc.tz_convert("UTC")).total_seconds())


def _local_dates(t_utc: np.ndarray, tz: str) -> np.ndarray:
    """Date locale réelle (jours depuis 1970) de chaque instant UTC (s)."""
    loc = pd.to_datetime(np.round(t_utc * 1000).astype(np.int64), unit="ms", utc=True).tz_convert(tz)
    return (loc.tz_localize(None).normalize().to_numpy().astype("datetime64[D]").astype(np.int64))


def _day_bounds_utc(day: int, tz: str) -> tuple[float, float]:
    d = pd.Timestamp(int(day), unit="D")
    a = d.tz_localize(tz, ambiguous=True, nonexistent="shift_forward")
    b = (d + pd.Timedelta(days=1)).tz_localize(tz, ambiguous=True, nonexistent="shift_forward")
    return a.timestamp(), b.timestamp()


# --------------------------------------------------------------------------- API
def _scan(path: Path, tz: str):
    h, b = _blocks(path)
    keep = _valid(b)
    if not keep.any():
        raise CwaError(f"{path.name} : aucun bloc de mesures valide")
    first = b[np.argmax(keep)]
    info = _header_info(h, first)
    t0 = np.full(len(b), np.nan)
    # repères de temps calculés par groupe de codage, sur les blocs valides
    vb = b[keep]
    n = int(_u16(vb[:1], 28)[0])
    t0[keep] = _block_times(vb, info.frequence_hz, n)
    # blocs invalides : on garde une heure plausible pour le découpage en jours
    t0 = pd.Series(t0).interpolate(limit_direction="both").to_numpy()
    return info, b, keep, t0


def read_cwa(path: str | Path, tz: str = "Europe/Paris", correction_s: float = 0) -> ExportData:
    """`correction_s` est ajouté à l'heure du capteur (horloge mal réglée)."""
    path = Path(path)
    info, b, keep, t0 = _scan(path, tz)
    off = utc_offset_s(float(t0[keep][0]), tz)
    t_utc = t0 - off + correction_s
    day_of_block = _local_dates(t_utc, tz)
    days: dict[str, DayData] = {}
    n_last = int(_u16(b[keep][-1:], 28)[0])
    for d in np.unique(day_of_block[keep]):
        d0, d1 = _day_bounds_utc(int(d), tz)
        # blocs dont une mesure peut tomber dans la journée (le bloc précédent déborde)
        idx = np.flatnonzero(day_of_block == d)
        start = max(int(idx[0]) - 1, 0)
        stop = int(idx[-1]) + 1
        date = str(np.datetime64(int(d), "D"))
        chunk = CwaChunk(path, start, stop, d0, d1, t_utc[start:stop],
                         info.modele == "AX6", name=path.name)
        days[date] = DayData(date=date, raw=[chunk])
    duree_h = (t0[keep][-1] - t0[keep][0] + n_last / info.frequence_hz) / 3600.0
    meta = {
        "participant": participant_id(path, info),
        "source": "axivity",
        "fuseau": tz,
        "fabricant": "Axivity",
        "modele": f"{info.modele} n°{info.device_id}",
        "frequence_nominale_hz": info.frequence_hz,
        "plage_g": info.plage_g,
        "decalage_horloge_capteur_h": off / 3600.0,
        "blocs_valides": int(keep.sum()),
        "blocs_invalides": int((~keep).sum()),
        "duree_enregistree_h": round(float(duree_h), 2),
        "fichier": path.name,
    }
    return ExportData(meta=meta, days=days, sources=[str(path)])


def peek_cwa(path: str | Path, tz: str = "Europe/Paris", correction_s: float = 0) -> tuple[str, list[str]]:
    """Participant et dates d'un .cwa, en ne lisant que l'en-tête, le premier et le dernier
    bloc valides (rapide même pour un gros fichier)."""
    path = Path(path)
    h, b = _blocks(path)
    n = len(b)
    probe = list(range(min(n, 64))) + list(range(max(n - 64, 0), n))
    pb = b[probe]
    keep = _valid(pb)
    if not keep.any():
        raise CwaError(f"{path.name} : aucun bloc de mesures valide")
    pb = pb[keep]
    info = _header_info(h, pb[0])
    t = _block_times(pb, info.frequence_hz, int(_u16(pb[:1], 28)[0]))
    t = t - utc_offset_s(float(t[0]), tz) + correction_s
    d0, d1 = _local_dates(np.array([t.min(), t.max()]), tz)
    dates = [str(np.datetime64(int(d), "D")) for d in range(d0, d1 + 1)]
    return participant_id(path, info), dates
