"""Code QR de réglage des téléphones.

L'appli lit ce code pendant l'accueil guidé : il contient le code du participant, le lien de
dépôt et les réglages de l'étude. Rien n'est à saisir sur le téléphone.

Format : « ACCELEROAP1: » suivi d'un JSON compact encodé en base64 (alphabet URL, sans « = »).
Clés : c code du participant, u lien de dépôt, p mot de passe du lien, e 1 = résultats masqués
(mode étude), h durée maximale (h), w 1 = Wi-Fi seulement, o objectif de pas, r heure du rappel
(HH:MM), j 1 = rappel du lundi au vendredi, l emplacement du téléphone, k code de l'espace
investigateur (4 à 8 chiffres). Le lien ne permet que le dépôt de fichiers, mais la feuille
imprimée reste à protéger : elle contient son mot de passe.

Même format dans l'appli : android/.../StudyCode.kt (tests croisés des deux côtés).
"""
from __future__ import annotations

import base64
import json
import re

PREFIX = "ACCELEROAP1:"
PLACEMENTS = ("poche_avant", "poche_arriere", "ceinture", "veste", "sac", "main")
SHARE_RE = re.compile(r"^https://[^\s?#]+?/s/[A-Za-z0-9]+/?$")
CODE_RE = re.compile(r"^[A-Z]{3}[0-9]{3}$")


def check(cfg: dict) -> list[str]:
    """Erreurs qui rendraient le code inutilisable sur le téléphone."""
    errs = []
    if cfg.get("c") and not CODE_RE.match(cfg["c"]):
        errs.append(f"Code du participant : 3 lettres puis 3 chiffres ({cfg['c']}).")
    if cfg.get("u") and not SHARE_RE.match(cfg["u"]):
        errs.append("Lien de dépôt : il doit commencer par https:// et contenir /s/ suivi du code du partage.")
    if cfg.get("h") is not None and not 1 <= int(cfg["h"]) <= 24:
        errs.append("Durée maximale : entre 1 et 24 heures.")
    if cfg.get("r") and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", cfg["r"]):
        errs.append("Heure du rappel : format HH:MM.")
    if cfg.get("l") and cfg["l"] not in PLACEMENTS:
        errs.append("Emplacement du téléphone inconnu.")
    if cfg.get("k") and not re.fullmatch(r"\d{4,8}", cfg["k"]):
        errs.append("Code de l'espace investigateur : 4 à 8 chiffres.")
    return errs


def encode(cfg: dict) -> str:
    clean = {k: v for k, v in cfg.items() if v not in (None, "")}
    raw = json.dumps(clean, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return PREFIX + base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode(text: str) -> dict:
    if not text.startswith(PREFIX):
        raise ValueError("ce n'est pas un code AccéléroAP")
    b = text[len(PREFIX):]
    return json.loads(base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode("utf-8"))


def svg(text: str) -> str:
    import io

    import segno
    out = io.BytesIO()
    segno.make(text, error="m", micro=False).save(out, kind="svg", border=2, xmldecl=False, svgns=True, omitsize=True,
                                                  dark="#0f2329", light="#ffffff")
    return out.getvalue().decode("utf-8")
