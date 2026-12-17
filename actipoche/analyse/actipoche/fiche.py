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


def codes_in_results(folder: str | Path) -> set[str]:
    """Codes présents dans les données analysées (base SQLite ou synthese_jours.csv)."""
    folder = Path(folder)
    codes: set[str] = set()
    try:
        import sqlite3
        for db in folder.glob("*.sqlite"):
            con = sqlite3.connect(db)
            try:
                codes |= {str(r[0]) for r in con.execute("SELECT DISTINCT participant FROM jours")}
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


# --------------------------------------------------------------------------- fenêtre
def open_register_window(parent, path: str | Path, results_folder: str | Path | None = None):
    """Fenêtre d'édition de la fiche (tkinter)."""
    import tkinter as tk
    from tkinter import messagebox, simpledialog, ttk

    path = Path(path)
    df = load_register(path)
    win = tk.Toplevel(parent)
    win.title(f"Fiche des participants – {path.name}")
    win.minsize(980, 620)
    state = {"df": df, "sel": None, "dirty": False}

    top = ttk.Frame(win, padding=(10, 8))
    top.pack(fill="x")
    ttk.Label(top, text=f"Fichier : {path}", foreground="#555").pack(anchor="w")
    ttk.Label(top, foreground="#555", wraplength=940,
              text="Le code doit être celui saisi dans l'appli (3 lettres puis 3 chiffres). L'âge "
                   "(à la date d'inclusion, ou à aujourd'hui) et l'IMC sont calculés. Données "
                   "personnelles : gardez ce fichier avec la base, dans un dossier auquel vous seul "
                   "avez accès.").pack(anchor="w")

    mid = ttk.Frame(win, padding=(10, 0))
    mid.pack(fill="both", expand=True)

    def all_cols():
        return list(state["df"].columns)

    tree = ttk.Treeview(mid, show="headings", height=12, selectmode="browse")
    vsb = ttk.Scrollbar(mid, orient="vertical", command=tree.yview)
    hsb = ttk.Scrollbar(mid, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
    tree.grid(row=0, column=0, sticky="nsew")
    vsb.grid(row=0, column=1, sticky="ns")
    hsb.grid(row=1, column=0, sticky="ew")
    mid.rowconfigure(0, weight=1)
    mid.columnconfigure(0, weight=1)

    def refresh_tree():
        cols = all_cols()
        tree.configure(columns=cols)
        for c in cols:
            tree.heading(c, text=LABEL.get(c, c))
            tree.column(c, width={"remarques": 160, "date_naissance": 120, "date_inclusion": 115,
                                  "imc": 100}.get(c, 95), anchor="w", stretch=False)
        tree.delete(*tree.get_children())
        for i, r in state["df"].reset_index(drop=True).iterrows():
            tree.insert("", "end", iid=str(i), values=[r[c] for c in cols])
        update_missing()

    form = ttk.LabelFrame(win, text=" Ligne sélectionnée ", padding=8)
    form.pack(fill="x", padx=10, pady=8)
    fields: dict[str, tk.Variable] = {}
    widgets: dict[str, tk.Widget] = {}
    calc_labels: dict[str, ttk.Label] = {}

    def build_form():
        for w in form.winfo_children():
            w.destroy()
        fields.clear(); widgets.clear(); calc_labels.clear()
        cols = all_cols()
        for i, c in enumerate(cols):
            r, col = divmod(i, 4)
            ttk.Label(form, text=LABEL.get(c, c) + " :").grid(row=r, column=col * 2, sticky="e", padx=(8, 4), pady=3)
            kind = KIND.get(c, "text")
            if kind == "calc":
                lab = ttk.Label(form, text="", width=12, foreground="#2f6f4f")
                lab.grid(row=r, column=col * 2 + 1, sticky="w")
                calc_labels[c] = lab
                continue
            v = tk.StringVar()
            fields[c] = v
            if kind == "sexe":
                w = ttk.Combobox(form, textvariable=v, values=SEXES, width=10)
            elif c == "groupe":
                groups = sorted({g for g in state["df"]["groupe"] if g})
                w = ttk.Combobox(form, textvariable=v, values=groups, width=14)
            else:
                w = ttk.Entry(form, textvariable=v, width=28 if c == "remarques" else 14)
            w.grid(row=r, column=col * 2 + 1, sticky="w")
            widgets[c] = w
            v.trace_add("write", lambda *_: update_calc())
        nrows = (len(cols) + 3) // 4
        btns = ttk.Frame(form)
        btns.grid(row=nrows, column=0, columnspan=8, sticky="w", pady=(8, 0))
        ttk.Button(btns, text="Nouveau participant", command=new_row).pack(side="left")
        ttk.Button(btns, text="Enregistrer la ligne", command=save_row).pack(side="left", padx=6)
        ttk.Button(btns, text="Supprimer la ligne", command=delete_row).pack(side="left")
        ttk.Button(btns, text="Ajouter une colonne…", command=add_column).pack(side="left", padx=6)
        ttk.Button(btns, text="Exporter en Excel…", command=export_xlsx).pack(side="left")
        ui["msg"] = ttk.Label(form, text="", foreground="#a04000", wraplength=940)
        ui["msg"].grid(row=nrows + 1, column=0, columnspan=8, sticky="w", pady=(6, 0))

    ui: dict = {"msg": None}

    def say(text, ok=False):
        if ui["msg"] is not None:
            ui["msg"].configure(text=text, foreground="#2f6f4f" if ok else "#a04000")
    missing = ttk.Label(win, text="", foreground="#555", wraplength=960, padding=(10, 0, 10, 8))
    missing.pack(fill="x")

    def update_calc():
        row = {c: v.get() for c, v in fields.items()}
        comp = complete_row({**{k: "" for k in KEYS}, **row})
        for c, lab in calc_labels.items():
            lab.configure(text=comp.get(c, "") or "–")

    def current_row() -> dict:
        row = {c: "" for c in all_cols()}
        row.update({c: v.get() for c, v in fields.items()})
        return row

    def load_into_form(idx):
        state["sel"] = idx
        r = state["df"].reset_index(drop=True).iloc[idx] if idx is not None else None
        for c, v in fields.items():
            v.set("" if r is None else r[c])
        update_calc()
        say("")

    def on_select(_):
        s = tree.selection()
        if s:
            load_into_form(int(s[0]))

    tree.bind("<<TreeviewSelect>>", on_select)

    def write_file():
        try:
            save_register(state["df"], path)
            state["df"] = load_register(path)
            state["dirty"] = False
            return True
        except PermissionError:
            messagebox.showerror("Fiche des participants",
                                 f"{path.name} est ouvert dans un autre logiciel (Excel ?) : fermez-le puis "
                                 "recommencez.", parent=win)
            return False

    def new_row():
        tree.selection_remove(tree.selection())
        load_into_form(None)
        widgets.get("participant") and widgets["participant"].focus_set()

    def save_row():
        row = current_row()
        d = state["df"].reset_index(drop=True)
        others = {normalize_code(x) for i, x in enumerate(d["participant"]) if i != state["sel"]}
        errs = validate_row(row, others, strict_code=False)
        if errs:
            say(" ".join(errs))
            return
        if not code_format_ok(row.get("participant", "")) and not messagebox.askyesno(
                "Fiche des participants",
                f"« {normalize_code(row.get('participant', ''))} » ne suit pas le format 3 lettres + 3 chiffres. "
                "Le garder quand même (par exemple pour des données déjà recueillies avec ce code) ?", parent=win):
            return
        comp = complete_row(row)
        if state["sel"] is None:
            d = pd.concat([d, pd.DataFrame([comp])], ignore_index=True)
        else:
            for c in d.columns:
                d.at[state["sel"], c] = comp.get(c, "")
        state["df"] = d
        if write_file():
            refresh_tree()
            code = comp["participant"]
            for iid in tree.get_children():
                if tree.set(iid, "participant") == code:
                    tree.selection_set(iid); tree.see(iid)
            say(f"{code} enregistré dans {path.name}.", ok=True)

    def delete_row():
        if state["sel"] is None:
            return
        d = state["df"].reset_index(drop=True)
        code = d.at[state["sel"], "participant"]
        if not messagebox.askyesno("Fiche des participants", f"Supprimer {code} de la fiche ?", parent=win):
            return
        state["df"] = d.drop(index=state["sel"]).reset_index(drop=True)
        if write_file():
            refresh_tree(); load_into_form(None)

    def add_column():
        name = simpledialog.askstring("Ajouter une colonne",
                                      "Nom de la colonne (ex. tabac, activite_pro, niveau_AP) :", parent=win)
        if not name:
            return
        key = re.sub(r"[^0-9a-zA-Z_àâäéèêëîïôöùûüç]+", "_", name.strip()).strip("_").lower()
        if not key or key in state["df"].columns:
            return
        state["df"][key] = ""
        if write_file():
            refresh_tree(); build_form(); load_into_form(state["sel"])

    def export_xlsx():
        from tkinter import filedialog
        f = filedialog.asksaveasfilename(parent=win, defaultextension=".xlsx", initialfile="participants.xlsx",
                                         filetypes=[("Excel", "*.xlsx")])
        if f:
            out = state["df"].rename(columns={k: LABEL.get(k, k) for k in state["df"].columns})
            out.to_excel(f, index=False)

    def update_missing():
        if not results_folder:
            missing.configure(text="")
            return
        data_codes = codes_in_results(results_folder)
        fiche = set(state["df"]["participant"])
        a = sorted(data_codes - fiche)
        b = sorted(fiche - data_codes)
        parts = []
        if a:
            parts.append("Codes présents dans les données mais absents de la fiche : " + ", ".join(a))
        if b and data_codes:
            parts.append("Codes de la fiche sans données (pas encore mesurés, ou code saisi autrement dans "
                         "l'appli) : " + ", ".join(b))
        missing.configure(text=" · ".join(parts))

    build_form()
    refresh_tree()
    load_into_form(None)
    return win
