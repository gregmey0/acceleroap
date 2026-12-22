"""Écriture de fichiers ActiGraph .gt3x synthétiques pour les tests."""
from __future__ import annotations

import datetime as dt
import struct
import zipfile
from pathlib import Path

import numpy as np


def _packet(kind: int, sec: int, data: bytes) -> bytes:
    b = struct.pack("<BBIH", 0x1E, kind, sec, len(data)) + data
    return b + bytes([0xFF ^ int(np.bitwise_xor.reduce(np.frombuffer(b, "u1")))])


def write_gt3x(path: str | Path, start_local: dt.datetime, xyz_g: np.ndarray, hz: int = 30, kind: int = 26,
               scale: int = 256, serial: str = "MOS2A000001", with_dates: bool = True) -> Path:
    """`xyz_g` (n, 3) à `hz`, à partir de `start_local` (horloge du capteur)."""
    path = Path(path)
    t0 = int((start_local - dt.datetime(1970, 1, 1)).total_seconds())
    n = len(xyz_g) // hz
    v = np.clip(np.round(xyz_g[: n * hz] * scale), -2048 if kind == 0 else -32768, 2047 if kind == 0 else 32767).astype(int)
    ticks = lambda s: int(s * 10_000_000) + 621_355_968_000_000_000  # noqa: E731
    info = f"Serial Number: {serial}\nSample Rate: {hz}\n"
    if with_dates:
        info += f"Start Date: {ticks(t0)}\nLast Sample Time: {ticks(t0 + n)}\nAcceleration Scale: {scale}.0\n"
    out = [_packet(21, t0, struct.pack("<HHI", 0, 55, ((9 & 0xFF) << 24) | 0x400000) if scale == 256 else b"")]
    for s in range(n):
        w = v[s * hz:(s + 1) * hz]
        if kind == 26:
            data = w.astype("<i2").tobytes()
        else:                                             # 12 bits, axes y, x, z
            a = (w[:, [1, 0, 2]].reshape(-1, 2) & 4095)
            data = np.column_stack([a[:, 0] >> 4, ((a[:, 0] & 15) << 4) | (a[:, 1] >> 8), a[:, 1] & 255]).astype("u1").tobytes()
        out.append(_packet(kind, t0 + s, data))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("info.txt", info)
        z.writestr("log.bin", b"".join(out))
    return path
