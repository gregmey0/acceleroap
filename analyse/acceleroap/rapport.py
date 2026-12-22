"""Bilans individuels : une page par participant, à lire à l'écran ou à imprimer.

Chaque fichier `rapports/bilan_<code>.html` ne contient que les données de ce participant : il
peut lui être remis sans dévoiler celles des autres. La mise en page est celle de l'onglet
« Bilan individuel » du logiciel.
"""
from __future__ import annotations

import html
from pathlib import Path

from .explorateur import write_page


def _safe(name: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_" else "_" for ch in name) or "participant"


def report_name(participant: str) -> str:
    return f"bilan_{_safe(participant)}.html"


def participant_payload(payload: dict, pid: str) -> dict:
    """Sous-ensemble des données : ce participant, et lui seul."""
    def mine(rows):
        return [r for r in rows if str(r.get("participant")) == pid]
    return {**payload,
            "jours": mine(payload["jours"]), "horaire": mine(payload["horaire"]), "participants": mine(payload["participants"]),
            "qualite": mine(payload["qualite"]), "validation": {**payload["validation"], "jours": [], "capteurs": [], "retraits": []}, "fiche": [], "archives": {}, "groupements": [],
            "minutes": {k: v for k, v in payload["minutes"].items() if k.split("|", 1)[0] == pid}}


def write_reports(payload: dict, rdir: Path) -> int:
    """Écrit les bilans et leur page d'accueil ; renvoie leur nombre."""
    rdir = Path(rdir)
    rdir.mkdir(parents=True, exist_ok=True)
    parts = sorted({str(d["participant"]) for d in payload["jours"]})
    keep = {report_name(p) for p in parts} | {"index.html"}
    for old in list(rdir.glob("rapport_*.html")) + list(rdir.glob("bilan_*.html")):
        if old.name not in keep:          # anciens rapports ou participants retirés
            old.unlink(missing_ok=True)
    rows = []
    for pid in parts:
        sub = participant_payload(payload, pid)
        write_page(sub, rdir / report_name(pid), vue="bilan")
        n = len({d["date"] for d in sub["jours"]})
        rows.append(f"<li><a href='{html.escape(report_name(pid))}'>{html.escape(pid)}</a> <span>{n} jour{'s' if n > 1 else ''}</span></li>")
    (rdir / "index.html").write_text(
        "<!DOCTYPE html><html lang='fr'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width'>"
        "<title>Bilans individuels</title><style>body{font:16px/1.5 system-ui,sans-serif;max-width:640px;margin:48px auto;padding:0 20px;"
        "color:#12262c}h1{font-size:26px}ul{list-style:none;padding:0}li{display:flex;justify-content:space-between;"
        "border-bottom:1px solid #dbe3e6;padding:10px 0}a{color:#0b6470;font-weight:600}span{color:#566a72}</style></head>"
        f"<body><h1>Bilans individuels</h1><p>{html.escape(payload.get('titre') or 'AccéléroAP')}</p><ul>{''.join(rows)}</ul></body></html>",
        encoding="utf-8")
    return len(parts)
