"""Écriture de fichiers Axivity .cwa synthétiques pour les tests (format Open Movement)."""
from __future__ import annotations

import datetime as dt
import struct
from pathlib import Path

import numpy as np


def _packed_ts(t: dt.datetime) -> int:
    return ((t.year - 2000) << 26) | (t.month << 22) | (t.day << 17) | (t.hour << 12) | (t.minute << 6) | t.second


def _checksum(block: bytearray) -> None:
    s = sum(struct.unpack("<255H", bytes(block[:510]))) & 0xFFFF
    block[510:512] = struct.pack("<H", (-s) & 0xFFFF)


def _pack_sample(xyz_units: np.ndarray) -> int:
    m = int(np.abs(xyz_units).max())
    e = 0
    while e < 3 and m >= (512 << e):
        e += 1
    word = e << 30
    for k, v in enumerate(xyz_units):
        v = int(v) >> e
        v = max(-512, min(511, v))
        word |= (v & 0x3FF) << (10 * k)
    return word


def write_cwa(path: str | Path, start_local: dt.datetime, xyz_g: np.ndarray, rate_code: int = 0x4A,
              encoding: str = "packed", device_id: int = 89917, hw: int = 0x00,
              drift: float = 1.0) -> Path:
    """Écrit `xyz_g` (n, 3, en g) à partir de `start_local` (horloge du capteur).

    encoding : "packed" (3 × 10 bits, 120 mesures/bloc) ou "int16" (80 mesures/bloc).
    drift : fréquence réelle / fréquence nominale (l'AX3 n'est jamais exactement à 100 Hz).
    """
    path = Path(path)
    fs_nom = 3200.0 / (1 << (15 - (rate_code & 0x0F)))
    fs = fs_nom * drift
    n = 120 if encoding == "packed" else 80
    nb = len(xyz_g) // n
    hdr = bytearray(b"\xff" * 1024)
    hdr[0:2] = b"MD"
    hdr[2:4] = struct.pack("<H", 1020)
    hdr[4] = hw
    hdr[5:7] = struct.pack("<H", device_id & 0xFFFF)
    hdr[7:11] = struct.pack("<I", 0)
    hdr[11:13] = struct.pack("<H", device_id >> 16)
    hdr[36] = rate_code
    out = bytearray(hdr)
    t0 = start_local.timestamp() if start_local.tzinfo else (start_local - dt.datetime(1970, 1, 1)).total_seconds()
    for k in range(nb):
        b = bytearray(512)
        b[0:2] = b"AX"
        b[2:4] = struct.pack("<H", 508)
        b[4:6] = struct.pack("<H", 0)
        b[10:14] = struct.pack("<I", k)
        ts_block = t0 + k * n / fs
        whole = np.floor(ts_block) + (1 if ts_block % 1 else 0)
        off = int(round((whole - ts_block) * fs))
        b[14:18] = struct.pack("<I", _packed_ts(dt.datetime(1970, 1, 1) + dt.timedelta(seconds=int(whole))))
        b[24] = rate_code
        b[26:28] = struct.pack("<h", off)
        b[28:30] = struct.pack("<H", n)
        seg = np.round(xyz_g[k * n:(k + 1) * n] * 256).astype(np.int64)
        if encoding == "packed":
            b[25] = 0x30
            b[30:510] = struct.pack("<120I", *[_pack_sample(s) for s in seg])
        else:
            b[25] = 0x32
            b[30:510] = struct.pack("<240h", *np.clip(seg, -32768, 32767).ravel().tolist())
        _checksum(b)
        out += b
    path.write_bytes(bytes(out))
    return path


def walking_signal(seconds: float, fs: float, cadence_spm: float = 110.0, amp_g: float = 0.35,
                   still_from: float | None = None, seed: int = 0) -> np.ndarray:
    """Capteur vertical (z ≈ 1 g) : marche puis, si demandé, immobilité totale."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * fs)) / fs
    z = 1.0 + amp_g * np.sin(2 * np.pi * cadence_spm / 60.0 * t)
    x = 0.05 * np.sin(2 * np.pi * cadence_spm / 120.0 * t)
    y = np.zeros_like(t)
    xyz = np.stack([x, y, z], 1) + rng.normal(0, 0.003, (len(t), 3))
    if still_from is not None:
        xyz[t >= still_from] = [0.0, 0.0, 1.0] + rng.normal(0, 0.002, ((t >= still_from).sum(), 3))
    return xyz
