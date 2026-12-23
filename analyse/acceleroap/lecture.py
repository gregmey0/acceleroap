"""Lecture des exports de l'appli (archives .zip ou dossiers décompressés).

Format (version 1), voir docs/format_export.md :

    <racine>/meta.json
    <racine>/AAAA-MM-JJ/raw_<t0_ms>.csv.gz      signal brut, mg, t_ms relatif à t0
    <racine>/AAAA-MM-JJ/session_<debut_ms>.json  une entrée par enregistrement
    <racine>/AAAA-MM-JJ/epochs_60s.csv           calculs faits sur le téléphone
    <racine>/AAAA-MM-JJ/pas_compteur.csv         compteur de pas matériel (cumul)

Les fichiers .cwa des capteurs Axivity AX3 / AX6 sont aussi acceptés (voir axivity.py) :
ils donnent le même objet ExportData, avec meta["source"] = "axivity".
"""
from __future__ import annotations

import gzip
import io
import json
import re
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

import numpy as np
import pandas as pd

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RAW_RE = re.compile(r"^raw_(\d+)\.csv(\.gz)?$")


# --------------------------------------------------------------------------- sources
class _Source:
    """Accès uniforme aux fichiers d'un export (zip ou dossier)."""

    def __init__(self, path: Path):
        self.path = path
        if path.is_file() and path.suffix.lower() == ".zip":
            self._zip = zipfile.ZipFile(path)
            self._names = [n for n in self._zip.namelist() if not n.endswith("/")]
        else:
            self._zip = None
            self._names = [
                p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file()
            ]

    def names(self) -> list[str]:
        return self._names

    def read(self, name: str) -> bytes:
        if self._zip is not None:
            return self._zip.read(name)
        return (self.path / name).read_bytes()

    def close(self) -> None:
        if self._zip is not None:
            self._zip.close()


def _gunzip_tolerant(data: bytes) -> tuple[bytes, bool]:
    """Décompresse un gzip même tronqué (appli arrêtée brutalement).

    Renvoie (données, complet). Les blocs gzip sont vidés régulièrement par
    l'appli, donc on récupère tout jusqu'au dernier vidage.
    """
    try:
        return gzip.decompress(data), True
    except (EOFError, OSError, zlib.error):
        pass
    out = bytearray()
    complete = False
    while data:
        dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
        try:
            out += dec.decompress(data)
        except zlib.error:
            break
        if not dec.eof:
            break
        complete = True
        data = dec.unused_data
    return bytes(out), complete


@dataclass
class RawChunk:
    t_ms: np.ndarray        # int64, temps absolu (ms depuis 1970, UTC)
    xyz_mg: np.ndarray      # float32 (n, 3)
    name: str
    complete: bool


@dataclass
class DayData:
    date: str
    raw: list[RawChunk] = field(default_factory=list)
    sessions: list[dict] = field(default_factory=list)
    epochs_phone: pd.DataFrame | None = None
    hw_steps: pd.DataFrame | None = None


@dataclass
class ExportData:
    meta: dict
    days: dict[str, DayData]
    sources: list[str]
    messages: list[str] = field(default_factory=list)
    calibration: dict[str, DayData] = field(default_factory=dict)   # jours lus pour l'étalonnage seulement

    @property
    def participant(self) -> str:
        return str(self.meta.get("participant") or "inconnu")

    @property
    def source(self) -> str:
        """Origine du signal : « telephone » (appli) ou « axivity » (capteur de recherche)."""
        return source_of(self.meta)


def source_of(meta: dict) -> str:
    return "axivity" if meta.get("source") == "axivity" else "telephone"


# --------------------------------------------------------------------------- parsing
def _parse_raw(data: bytes, name: str) -> RawChunk | None:
    m = RAW_RE.match(PurePosixPath(name).name)
    t0 = int(m.group(1)) if m else None
    if name.endswith(".gz"):
        data, complete = _gunzip_tolerant(data)
    else:
        complete = True
    text = data.decode("utf-8", errors="replace")
    # t0 peut aussi être donné dans la ligne de commentaire
    first = text[:200]
    m2 = re.search(r"t0_ms=(\d+)", first)
    if m2:
        t0 = int(m2.group(1))
    if t0 is None:
        raise ValueError(f"{name} : t0 introuvable (nom de fichier ou en-tête)")
    unit_match = re.search(r"unites=([\w/]+)", first)
    unit = unit_match.group(1) if unit_match else "mg"
    # la dernière ligne peut être tronquée : on la retire si elle est incomplète
    if not text.endswith("\n"):
        text = text[: text.rfind("\n") + 1]
    if not text.strip():
        return None
    df = pd.read_csv(
        io.StringIO(text), comment="#", on_bad_lines="skip",
        dtype={"t_ms": "float64", "x": "float64", "y": "float64", "z": "float64"},
    )
    df = df.dropna()
    if df.empty:
        return None
    xyz = df[["x", "y", "z"]].to_numpy(dtype=np.float32)
    if unit in ("m/s2", "ms2"):
        xyz = xyz / 9.80665 * 1000.0
    elif unit == "g":
        xyz = xyz * 1000.0
    t = df["t_ms"].to_numpy(dtype=np.float64).astype(np.int64) + t0
    return RawChunk(t_ms=t, xyz_mg=xyz.astype(np.float32), name=name, complete=complete)


def _axivity_tz(cfg: dict | None) -> str:
    return ((cfg or {}).get("axivity") or {}).get("fuseau") or "Europe/Paris"


def is_cwa(path: str | Path) -> bool:
    p = Path(path)
    return p.is_file() and p.suffix.lower() == ".cwa"


def read_export(path: str | Path, cfg: dict | None = None) -> list[ExportData]:
    """Lit un export (zip ou dossier) ou un fichier Axivity .cwa.

    Un zip peut contenir plusieurs participants.
    """
    if is_cwa(path):
        from .axivity import read_cwa
        return [read_cwa(path, _axivity_tz(cfg))]
    src = _Source(Path(path))
    try:
        metas = [n for n in src.names() if PurePosixPath(n).name == "meta.json"]
        if not metas:
            return []
        exports = []
        for meta_name in metas:
            root = PurePosixPath(meta_name).parent
            meta = json.loads(src.read(meta_name).decode("utf-8"))
            days: dict[str, DayData] = {}
            for name in src.names():
                p = PurePosixPath(name)
                try:
                    rel = p.relative_to(root)
                except ValueError:
                    continue
                if len(rel.parts) != 2 or not DATE_RE.match(rel.parts[0]):
                    continue
                date, fname = rel.parts
                day = days.setdefault(date, DayData(date=date))
                if RAW_RE.match(fname):
                    chunk = _parse_raw(src.read(name), name)
                    if chunk is not None:
                        day.raw.append(chunk)
                elif fname.startswith("session_") and fname.endswith(".json"):
                    try:
                        day.sessions.append(json.loads(src.read(name).decode("utf-8")))
                    except json.JSONDecodeError:
                        pass
                elif fname == "epochs_60s.csv":
                    day.epochs_phone = pd.read_csv(io.BytesIO(src.read(name)),
                                                   on_bad_lines="skip")
                elif fname == "pas_compteur.csv":
                    day.hw_steps = pd.read_csv(io.BytesIO(src.read(name)),
                                               on_bad_lines="skip")
            exports.append(ExportData(meta=meta, days=days, sources=[str(path)]))
        return exports
    finally:
        src.close()


def peek_export(path: str | Path, cfg: dict | None = None) -> list[tuple[str, str, list[str]]]:
    """Lecture rapide d'un export (sans le signal) : [(participant, source, [dates])]."""
    if is_cwa(path):
        from .axivity import peek_cwa
        pid, dates = peek_cwa(path, _axivity_tz(cfg))
        return [(pid, "axivity", dates)]
    src = _Source(Path(path))
    try:
        out = []
        for meta_name in [n for n in src.names() if PurePosixPath(n).name == "meta.json"]:
            root = PurePosixPath(meta_name).parent
            try:
                meta = json.loads(src.read(meta_name).decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            dates = set()
            for name in src.names():
                try:
                    rel = PurePosixPath(name).relative_to(root)
                except ValueError:
                    continue
                if len(rel.parts) == 2 and DATE_RE.match(rel.parts[0]):
                    dates.add(rel.parts[0])
            out.append((str(meta.get("participant") or "inconnu"), source_of(meta), sorted(dates)))
        return out
    finally:
        src.close()


def find_exports(folder: str | Path, capteurs: bool = True) -> list[Path]:
    """Repère les exports dans un dossier : fichiers .zip, dossiers contenant meta.json et, si
    `capteurs`, fichiers Axivity .cwa. L'étude (base.py) ne lit que les téléphones : les capteurs
    y sont ajoutés un par un (capteurs.py)."""
    folder = Path(folder)
    if folder.is_file():
        return [folder] if capteurs or folder.suffix.lower() != ".cwa" else []
    found: list[Path] = sorted(folder.rglob("*.zip"))
    if capteurs:
        found += sorted(p for p in folder.rglob("*") if p.is_file() and p.suffix.lower() == ".cwa")
    for meta in sorted(folder.rglob("meta.json")):
        # ignorer les dossiers situés à l'intérieur d'un autre export déjà trouvé
        found.append(meta.parent)
    return found


def _device(meta: dict) -> str:
    return f"{meta.get('fabricant', '')} {meta.get('modele', '')}".strip()


def merge_exports(exports: list[ExportData]) -> dict[tuple[str, str], ExportData]:
    """Regroupe les exports par (participant, source).

    Un participant peut avoir un téléphone ET un capteur Axivity portant le même code : ce
    sont deux mesures distinctes, jamais fusionnées. Les exports successifs d'un même
    appareil sont réunis. Si deux appareils différents ont mesuré le même jour sous le même
    code (deux téléphones, deux capteurs), seul le premier est gardé pour ce jour et un
    message le signale : mélanger deux signaux donnerait un résultat faux.
    """
    merged: dict[tuple[str, str], ExportData] = {}
    owner: dict[tuple[str, str, str], str] = {}
    for exp in exports:
        key = (exp.participant, exp.source)
        if key not in merged:
            merged[key] = ExportData(meta=dict(exp.meta), days={}, sources=[])
        tgt = merged[key]
        tgt.sources.extend(exp.sources)
        dev = _device(exp.meta)
        for date, day in exp.days.items():
            first = owner.setdefault((*key, date), dev)
            if first != dev:
                tgt.messages.append(f"{date} : deux appareils différents sous le même code ({first} et {dev}) ; "
                                    f"seules les données de {first} sont utilisées")
                continue
            d = tgt.days.setdefault(date, DayData(date=date))
            d.raw.extend(day.raw)
            d.sessions.extend(day.sessions)
            for attr in ("epochs_phone", "hw_steps"):
                new = getattr(day, attr)
                if new is None:
                    continue
                old = getattr(d, attr)
                setattr(d, attr, new if old is None else
                        pd.concat([old, new]).drop_duplicates().reset_index(drop=True))
    return merged


def concat_raw(day: DayData) -> tuple[np.ndarray, np.ndarray]:
    """Concatène, trie et dédoublonne les échantillons bruts d'une journée."""
    if not day.raw:
        return np.zeros(0, np.int64), np.zeros((0, 3), np.float32)
    parts = [c.load() if hasattr(c, "load") else (c.t_ms, c.xyz_mg) for c in day.raw]
    t = np.concatenate([p[0] for p in parts])
    xyz = np.concatenate([p[1] for p in parts])
    del parts
    order = np.argsort(t, kind="stable")
    t, xyz = t[order], xyz[order]
    keep = np.ones(len(t), bool)
    keep[1:] = np.diff(t) > 0
    return t[keep], xyz[keep]
