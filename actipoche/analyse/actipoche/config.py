"""Lecture de la configuration (fichier TOML) avec valeurs par défaut."""
from __future__ import annotations

import copy
import sys
from pathlib import Path

if sys.version_info >= (3, 11):
    import tomllib
else:  # pragma: no cover
    import tomli as tomllib  # type: ignore

DEFAULT_PATH = Path(__file__).with_name("config_defaut.toml")


def _merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = _merge(out[key], value)
        else:
            out[key] = value
    return out


def load_config(path: str | Path | None = None) -> dict:
    """Charge la configuration par défaut, puis la surcharge avec `path` si fourni."""
    with open(DEFAULT_PATH, "rb") as fh:
        cfg = tomllib.load(fh)
    if path:
        with open(path, "rb") as fh:
            cfg = _merge(cfg, tomllib.load(fh))
    validate(cfg)
    return cfg


def validate(cfg: dict) -> None:
    jeu = cfg["intensite"]["jeu_enmo"]
    if jeu not in cfg["seuils_enmo"]:
        raise ValueError(
            f"Jeu de seuils ENMO inconnu : {jeu!r}. "
            f"Disponibles : {', '.join(cfg['seuils_enmo'])}"
        )
    if cfg["epoques"]["classification_s"] not in (5, 60):
        raise ValueError("epoques.classification_s doit valoir 5 ou 60")
    if cfg["periode"]["mode"] not in ("enregistrement", "horaires"):
        raise ValueError("periode.mode doit valoir 'enregistrement' ou 'horaires'")
    fs = cfg["signal"]["frequence_hz"]
    if fs not in (30, 40, 50, 60, 100):
        raise ValueError("signal.frequence_hz : utilisez 30 (recommandé), 40, 50, 60 ou 100")
    for key in ("courte_s", "mad_s"):
        if 60 % cfg["epoques"][key]:
            raise ValueError(f"epoques.{key} doit diviser 60")


def write_default(dest: str | Path) -> Path:
    dest = Path(dest)
    dest.write_text(DEFAULT_PATH.read_text(encoding="utf-8"), encoding="utf-8")
    return dest
