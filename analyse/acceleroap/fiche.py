"""Fiche des participants : code d'anonymat, groupe, sexe, date de naissance, âge, taille,
poids, IMC, remarques (+ colonnes libres).

Le fichier est un CSV (séparateur ;, UTF-8 avec BOM : il s'ouvre tel quel dans Excel),
rangé par défaut à côté de la base de l'étude sous le nom participants.csv. L'âge et l'IMC
sont recalculés à chaque enregistrement. L'explorateur des données le lit : groupe, sexe et
colonnes libres deviennent des critères de filtre et de comparaison ; âge, taille, poids et
IMC des variables décrivant l'échantillon.

Ce fichier contient des données personnelles (date de naissance) : conservez-le avec la
base, dans un dossier auquel vous seul avez accès.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

import pandas as pd

CODE_RE = re.compile(r"^[A-Z]{3}[0-9]{3}$")

# clé (en-tête du fichier), libellé affiché, type
COLUMNS: list[tuple[str, str, str]] = [
    ("participant", "Code", "code"),
    ("groupe", "Groupe", "text"),
    ("sexe", "Sexe", "sexe"),
    ("date_naissance", "Date de naissance", "date"),
    ("date_inclusion", "Date d'inclusion", "date"),
    ("age_ans", "Âge (ans)", "calc"),
    ("taille_cm", "Taille (cm)", "number"),
    ("poids_kg", "Poids (kg)", "number"),
    ("imc", "IMC (kg/m²)", "calc"),
    ("remarques", "Remarques", "text"),
]
KEYS = [k for k, *_ in COLUMNS]
LABEL = {k: lab for k, lab, _ in COLUMNS}
KIND = {k: kind for k, _, kind in COLUMNS}
SEXES = ["F", "H", "Autre"]
LIMITS = {"taille_cm": (50.0, 250.0), "poids_kg": (20.0, 300.0)}


def normalize_code(code: str) -> str:
    return re.sub(r"\s+", "", str(code or "")).upper()


def parse_date(s) -> dt.date | None:
    """JJ/MM/AAAA, JJ-MM-AAAA, JJ.MM.AAAA ou AAAA-MM-JJ ; None si vide ou illisible."""
    s = str(s or "").strip()
    if not s or s.lower() == "nan":
        return None
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    return None


def format_date(d: dt.date | None) -> str:
    return d.strftime("%d/%m/%Y") if d else ""


def parse_number(s) -> float | None:
    s = str(s or "").strip().replace(",", ".").replace(" ", "")
    if not s or s.lower() == "nan":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def age_years(dob: dt.date | None, ref: dt.date | None = None) -> int | None:
    if dob is None:
        return None
    ref = ref or dt.date.today()
    a = ref.year - dob.year - ((ref.month, ref.day) < (dob.month, dob.day))
    return a if a >= 0 else None


def bmi(height_cm: float | None, weight_kg: float | None) -> float | None:
    if not height_cm or not weight_kg:
        return None
    return round(weight_kg / (height_cm / 100) ** 2, 1)


def complete_row(row: dict) -> dict:
    """Normalise une ligne et calcule âge et IMC."""
    r = {k: ("" if v is None else str(v)).strip() for k, v in row.items()}
    r["participant"] = normalize_code(r.get("participant", ""))
    s = r.get("sexe", "").strip().upper()
    r["sexe"] = {"F": "F", "FEMME": "F", "H": "H", "HOMME": "H", "M": "H"}.get(s, r.get("sexe", "").strip())
    dob, inc = parse_date(r.get("date_naissance")), parse_date(r.get("date_inclusion"))
    r["date_naissance"] = format_date(dob) or r.get("date_naissance", "")
    r["date_inclusion"] = format_date(inc) or r.get("date_inclusion", "")
    a = age_years(dob, inc)
    r["age_ans"] = "" if a is None else str(a)
    h, w = parse_number(r.get("taille_cm")), parse_number(r.get("poids_kg"))
    for k, v in (("taille_cm", h), ("poids_kg", w)):
        if v is not None:
            r[k] = (f"{v:.1f}".rstrip("0").rstrip(".")).replace(".", ",")
    b = bmi(h, w)
    r["imc"] = "" if b is None else f"{b:.1f}".replace(".", ",")
    return r


def code_format_ok(code: str) -> bool:
    return bool(CODE_RE.match(normalize_code(code)))


def validate_row(row: dict, other_codes: set[str] = frozenset(), strict_code: bool = True) -> list[str]:
    """Erreurs bloquantes. strict_code=False : un code d'un autre format est accepté (données
    recueillies avant la fiche) ; la fenêtre demande alors confirmation."""
    errs = []
    code = normalize_code(row.get("participant", ""))
    if not code:
        errs.append("Code : obligatoire.")
    elif strict_code and not CODE_RE.match(code):
        errs.append("Code : 3 lettres puis 3 chiffres (ex. ABC123).")
    elif code in other_codes:
        errs.append(f"Code : {code} existe déjà.")
    for k in ("date_naissance", "date_inclusion"):
        v = str(row.get(k, "") or "").strip()
        if v and parse_date(v) is None:
            errs.append(f"{LABEL[k]} : format JJ/MM/AAAA.")
    dob, inc = parse_date(row.get("date_naissance")), parse_date(row.get("date_inclusion"))
    if dob and dob > (inc or dt.date.today()):
        errs.append("Date de naissance postérieure à la date d'inclusion (ou à aujourd'hui).")
    for k, (lo, hi) in LIMITS.items():
        v = str(row.get(k, "") or "").strip()
        if v:
            x = parse_number(v)
            if x is None:
                errs.append(f"{LABEL[k]} : nombre attendu.")
            elif not lo <= x <= hi:
                errs.append(f"{LABEL[k]} : valeur entre {lo:g} et {hi:g} attendue.")
    return errs


def load_register(path: str | Path) -> pd.DataFrame:
    """Lit la fiche (CSV ; ou , ou Excel). Colonnes standard d'abord, colonnes libres ensuite."""
    p = Path(path)
    if not p.exists():
        return pd.DataFrame(columns=KEYS)
    if p.suffix.lower() in (".xlsx", ".xls"):
        df = pd.read_excel(p, dtype=str)
    else:
        raw = p.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("latin-1")
        from io import StringIO
        df = pd.read_csv(StringIO(text), sep=None, engine="python", dtype=str) if text.strip() \
            else pd.DataFrame(columns=KEYS)
    df = df.fillna("")
    df.columns = [str(c).strip() for c in df.columns]
    if len(df.columns) and "participant" not in df.columns:
        df = df.rename(columns={df.columns[0]: "participant"})
    # libellés français éventuels → clés
    back = {lab.lower(): k for k, lab, _ in COLUMNS}
    df = df.rename(columns={c: back[c.lower()] for c in df.columns if c.lower() in back})
    for k in KEYS:
        if k not in df.columns:
            df[k] = ""
    extra = [c for c in df.columns if c not in KEYS]
    rows = [complete_row(r) for r in df[KEYS + extra].to_dict(orient="records")]
    return pd.DataFrame(rows, columns=KEYS + extra)


def save_register(df: pd.DataFrame, path: str | Path) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    extra = [c for c in df.columns if c not in KEYS]
    rows = [complete_row(r) for r in df.to_dict(orient="records")]
    out = pd.DataFrame(rows, columns=KEYS + extra).sort_values("participant", kind="stable")
    out.to_csv(p, sep=";", index=False, encoding="utf-8-sig")
    return p


def codes_in_results(folder: str | Path, window=None) -> set[str]:
    """Codes présents dans les données analysées (base SQLite ou synthese_jours.csv), ou seulement
    ceux que l'étude retient (`window`, recueil.py)."""
    folder = Path(folder)
    codes: set[str] = set()
    try:
        import sqlite3
        for db in folder.glob("*.sqlite"):
            con = sqlite3.connect(db)
            try:
                codes |= {str(p) for p, d in con.execute("SELECT DISTINCT participant, date FROM jours") if window is None or window.day(d)}
            except sqlite3.Error:
                pass
            finally:
                con.close()
        f = folder / "synthese_jours.csv"
        if f.exists():
            codes |= set(pd.read_csv(f, usecols=["participant"], dtype=str)["participant"])
    except Exception:  # noqa: BLE001
        pass
    return codes
