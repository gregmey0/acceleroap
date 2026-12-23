"""Ce qu'une étude retient du dépôt : une période, et au besoin les seuls participants de sa fiche.

Section [recueil] des paramètres :
    debut            date, ou date et heure : tout ce qui a été mesuré avant est ignoré. C'est aussi ce
                     que fait « Remettre à zéro » : les archives restent sur le dépôt, sans être comptées.
    fin              dernière date retenue
    codes            participants retenus ; absent : tous (« seulement ceux de la fiche » le remplit)

Rien n'est effacé : reculer le début, ou ajouter un code à la fiche, fait revenir les journées à la
mise à jour suivante.
"""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass

import pandas as pd

_DATE = re.compile(r"(?<!\d)(\d{4}-\d{2}-\d{2})(?!\d)")
_CODE = re.compile(r"^AcceleroAP_([A-Z]{3}[0-9]{3})_")


def parse_moment(text: str) -> dt.datetime:
    """Date ou date et heure ISO ; sans décalage horaire, c'est l'heure de cet ordinateur."""
    d = dt.datetime.fromisoformat(str(text).strip().replace("Z", "+00:00"))
    return d if d.tzinfo else d.astimezone()


@dataclass(frozen=True)
class Window:
    start_ms: int | None = None
    start: str = ""                       # date du début
    end: str = ""
    codes: frozenset | None = None

    @property
    def open(self) -> bool:
        return not self.start and not self.end and self.codes is None

    def day(self, date: str) -> bool:
        return (not self.start or date >= self.start) and (not self.end or date <= self.end)

    def person(self, pid: str) -> bool:
        return self.codes is None or pid in self.codes

    def archive(self, name: str) -> bool:
        """Faux si le nom de l'archive suffit à savoir qu'elle est hors de l'étude."""
        dates = _DATE.findall(name)
        if dates and ((self.start and max(dates) < self.start) or (self.end and min(dates) > self.end)):
            return False
        m = _CODE.match(name)
        return not m or self.person(m[1])

    def rows(self, df: pd.DataFrame) -> pd.DataFrame:
        """Lignes d'un tableau (participant, et date s'il y en a une) qui font partie de l'étude."""
        if df.empty or self.open:
            return df
        keep = pd.Series(True, index=df.index)
        if self.codes is not None:
            keep &= df["participant"].isin(self.codes)
        if "date" in df:
            if self.start:
                keep &= df["date"] >= self.start
            if self.end:
                keep &= df["date"] <= self.end
        return df[keep].reset_index(drop=True)


def window(cfg: dict | None) -> Window:
    r = (cfg or {}).get("recueil") or {}
    codes = frozenset(r["codes"]) if r.get("codes") is not None else None
    if not r.get("debut"):
        return Window(None, "", r.get("fin") or "", codes)
    d = parse_moment(r["debut"])
    return Window(int(d.timestamp() * 1000), d.date().isoformat(), r.get("fin") or "", codes)


def trim(exp, w: Window) -> None:
    """Retire d'un export ce qui a été mesuré avant le début, y compris le matin du premier jour."""
    if w.start_ms is None:
        return
    for date in sorted(exp.days):
        if date < w.start:
            del exp.days[date]
        elif date == w.start:
            day, t0 = exp.days[date], w.start_ms
            for c in day.raw:
                keep = c.t_ms >= t0
                c.t_ms, c.xyz_mg = c.t_ms[keep], c.xyz_mg[keep]
            day.raw = [c for c in day.raw if len(c.t_ms)]
            if not day.raw:
                del exp.days[date]
                continue
            for attr, col in (("epochs_phone", "debut_ms"), ("hw_steps", "t_ms")):
                df = getattr(day, attr)
                if df is not None and col in df:
                    setattr(day, attr, df[pd.to_numeric(df[col], errors="coerce") >= t0].reset_index(drop=True))
            day.sessions = [{**s, "debut_ms": max(int(s["debut_ms"]), t0)} if s.get("debut_ms") else s
                            for s in day.sessions if not s.get("fin_ms") or s["fin_ms"] > t0]
