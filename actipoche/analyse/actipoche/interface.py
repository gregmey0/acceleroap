"""Fenêtre pour lancer l'analyse sans ligne de commande (Windows, Mac, Linux).

    python -m actipoche interface

Version Windows autonome : ActiPoche-Lab.exe (construite par GitHub Actions avec
PyInstaller à partir de AcceleroAP_Analyse.py).

Les traitements eux-mêmes sont ceux de la ligne de commande : `update_database`
(base d'étude), `run_analysis` (analyse ponctuelle) et `sync_folder` (Nextcloud).
Le mot de passe Nextcloud est demandé à chaque lancement et n'est jamais enregistré.
"""
from __future__ import annotations

import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import traceback
from pathlib import Path

from . import __version__

TITRE = f"ActiPoche Lab 1.2 – Analyse (moteur AccéléroAP {__version__})"


# --------------------------------------------------------------------------
# Réglages mémorisés (jamais de mot de passe)
# --------------------------------------------------------------------------

def _settings_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / "ActiPocheLab" / "interface.json"


def _documents() -> Path:
    d = Path.home() / "Documents"
    return (d if d.exists() else Path.home()) / "ActiPocheLab"


def default_settings() -> dict:
    doc = _documents()
    return {
        "source": "dossier",
        "dossier": "",
        "webdav": "",
        "utilisateur": "",
        "sortie": "base",
        "base": str(doc / "etude" / "actipoche_lab.sqlite"),
        "resultats": str(doc / "resultats"),
        "config": "",
        "participants": "",
    }


def load_settings() -> dict:
    s = default_settings()
    try:
        s.update(json.loads(_settings_path().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        pass
    return s


def study_key(s):
    return s.get('base' if s.get('sortie')=='base' else 'resultats','')


def recent_studies():
    try:
        data=json.loads(_settings_path().with_name('etudes.json').read_text(encoding='utf8'))
        return [v for v in data if isinstance(v,dict) and study_key(v)] if isinstance(data,list) else []
    except (OSError,ValueError):
        return []


def save_settings(s: dict) -> None:
    keep = {k: s.get(k, "") for k in default_settings()}
    try:
        p = _settings_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(keep, indent=1, ensure_ascii=False), encoding="utf-8")
        if study_key(keep):
            recent=[keep]+[v for v in recent_studies() if study_key(v)!=study_key(keep)]
            p.with_name('etudes.json').write_text(json.dumps(recent[:20],ensure_ascii=False),encoding='utf8')
    except OSError:
        pass


def open_path(p: str | Path) -> None:
    """Ouvre un fichier ou un dossier avec le logiciel par défaut du système."""
    p = str(p)
    if sys.platform.startswith("win"):
        os.startfile(p)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", p])
    else:
        subprocess.Popen(["xdg-open", p])


# --------------------------------------------------------------------------
# Traitements (sans interface graphique : testables et utilisés par la fenêtre)
# --------------------------------------------------------------------------

def cloud_diff(files, folder):
    from .nextcloud import STATE
    marker=folder/STATE
    state=json.loads(marker.read_text(encoding='utf8')) if marker.is_file() else {}
    rows=[]
    for item in files:
        name=item['nom']
        if Path(name).name!=name:
            raise ValueError("Nom d’archive invalide")
        path=folder/name
        status='Nouveau'
        if path.is_file():
            status='À jour' if (state.get(name)==item['etag'] and path.stat().st_size==item['taille']) else 'À actualiser'
        rows.append(dict(item,etat=status))
    names={f['nom'] for f in files}
    if folder.is_dir():
        for path in folder.iterdir():
            if path.is_file() and path.suffix.lower()=='.zip' and path.name not in names:
                rows.append(dict(nom=path.name,taille=path.stat().st_size,etat='Local seul'))
    return sorted(rows,key=lambda x:(x['etat']=='À jour',x['nom'].casefold()))


def preview_cloud(s: dict, password: str, log=print) -> dict:
    from .nextcloud import list_zips
    log("Lecture de la liste des archives Nextcloud…")
    files = list_zips(s["webdav"].strip(), s["utilisateur"].strip(), password)
    if not study_key(s):
        raise ValueError("Choisissez la destination de l’analyse.")
    folder=Path(s['base']).parent if s['sortie']=='base' else Path(s['resultats'])
    return {"preview":cloud_diff(files,folder/'archives_recues')}


def run_job(s: dict, password: str | None = None, full: bool = False, log=print) -> dict:
    """Exécute l'analyse décrite par les réglages `s`. Renvoie les chemins produits."""
    from .config import load_config

    cfg = load_config(s.get("config") or None)
    if s.get("participants"):
        cfg["sorties"]["fichier_participants"] = s["participants"]
    if s["sortie"] == "base":
        if not s.get("base"):
            raise ValueError("Choisissez le fichier de la base de l'étude.")
        db = Path(s["base"])
        if db.suffix.lower() != ".sqlite":
            db = db.with_suffix(".sqlite")
        out_dir = db.parent
    else:
        if not s.get("resultats"):
            raise ValueError("Choisissez le dossier des résultats.")
        db = None
        out_dir = Path(s["resultats"])
    out_dir.mkdir(parents=True, exist_ok=True)

    if s["source"] == "nextcloud":
        from .nextcloud import sync_folder
        if not s.get("webdav") or not s.get("utilisateur"):
            raise ValueError("Indiquez l'adresse WebDAV du dossier de dépôt et votre identifiant Nextcloud.")
        depot = out_dir / "archives_recues"
        log("Récupération des archives sur Nextcloud…")
        sync_folder(s["webdav"], s["utilisateur"], password or "", depot, log=log)
    else:
        if not s.get("dossier"):
            raise ValueError("Choisissez le dossier qui contient les ZIP ou fichiers .cwa.")
        depot = Path(s["dossier"])
        if not depot.exists():
            raise ValueError(f"Dossier introuvable : {depot}")

    if db is not None:
        from .base import update_database
        update_database(depot, db, cfg, full=full, log=log)
        excel = db.with_suffix(".xlsx")
    else:
        from .analyse import run_analysis
        run_analysis(depot, out_dir, cfg, log=log)
        excel = out_dir / "synthese.xlsx"
    job = {"db": db, "explorateur": out_dir / "explorateur.html", "rapports": out_dir / "rapports" / "index.html",
            "excel": excel, "dossier": out_dir, "demo": s.get("demo", False)}
    from .atelier import automatic
    automatic(job, log)
    return job


def run_demo(log=print) -> dict:
    """Données simulées (2 participants × 3 jours) analysées dans le dossier temporaire."""
    from .simulation import simulate

    root = Path(tempfile.gettempdir()) / "ActiPocheLab_essai"
    shutil.rmtree(root, ignore_errors=True)
    log("Création de données simulées (2 participants, 3 jours)…")
    simulate(root / "donnees", 2, 3, 1, par_jour=True)
    s = default_settings()
    s.update(source="dossier", dossier=str(root / "donnees"), sortie="base",
             base=str(root / "etude" / "essai.sqlite"), config="")
    s["demo"] = True
    return run_job(s, log=log)


# --------------------------------------------------------------------------
# Fenêtre
# --------------------------------------------------------------------------

class _QueueWriter:
    """Remplace sys.stdout/sys.stderr (absents dans un .exe sans console)."""

    def __init__(self, q: queue.Queue):
        self.q = q

    def write(self, text):
        if text and text.strip():
            self.q.put(text.rstrip())
        return len(text or "")

    def flush(self):
        pass


class App:
    def __init__(self, root):
        import tkinter as tk
        from tkinter import ttk

        self.tk, self.ttk = tk, ttk
        self.root = root
        self.q: queue.Queue = queue.Queue()
        self.outputs: dict = {}
        self.busy = False
        s = load_settings()

        root.title(TITRE)
        root.minsize(835, 585)
        root.geometry("920x"+str(min(750,max(585,root.winfo_screenheight()-96))))
        ink, paper, teal = "#161B42", "#F4F5FB", "#00695F"
        root.configure(background=paper)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background=paper, foreground=ink, font=("Segoe UI",10),
                        selectbackground=teal, selectforeground="white", bordercolor="#D9DDEB")
        style.configure("TButton", background="#E6EAF6", foreground=ink, padding=(12,7),
                        borderwidth=0, focuscolor="#7799BA", font=("Segoe UI",10,"bold"))
        style.map("TButton", background=[("disabled","#E9ECF3"),("pressed","#C0D6E4"),("active","#D5DFF0")],
                  foreground=[("disabled","#747C91")])
        for name,base,hover in [("Action",teal,"#00564D"),("Lab",ink,"#313C7C")]:
            style.configure(name+".TButton", background=base, foreground="white", padding=(16,9))
            style.map(name+".TButton",background=[("disabled","#DBDFEC"),("active",hover)],
                      foreground=[("disabled","#697289"),("!disabled","white")])
        style.configure("TEntry",fieldbackground="white",padding=5)
        style.map("TEntry",fieldbackground=[("disabled","#E9ECF5")])
        style.configure("TNotebook",tabmargins=0,borderwidth=0)
        style.configure("TNotebook.Tab",background="#E6EAF6",padding=(17,9),font=("Segoe UI",10,"bold"))
        style.map("TNotebook.Tab",background=[("selected",ink),("active","#D6F8F1")],
                  foreground=[("selected","white")])
        style.configure("TProgressbar",background=teal,troughcolor="#DBDFEC")
        for kind in ("TRadiobutton","TCheckbutton"):
            style.map(kind,background=[("active","#E2F8F1")],indicatorbackground=[("selected",teal)])
        mast = tk.Frame(root,bg=ink,padx=16,pady=8)
        mast.pack(fill="x")
        self.b_manage = ttk.Button(mast, text="Gérer l’étude", command=self._manage)
        self.b_manage.pack(side="right", padx=8)
        logo = Path(__file__).with_name("static")/"lab48.png"
        if logo.is_file():
            self.logo = tk.PhotoImage(file=str(logo))
            root.iconphoto(True,self.logo)
            tk.Label(mast,image=self.logo,bg=ink).pack(side="left")
        tk.Label(mast,text="ActiPoche",font=("Segoe UI",16,"bold"),fg="white",bg=ink).pack(side="left")
        tk.Label(mast,text="LAB",font=("Segoe UI",11,"bold"),fg="#31F2C2",bg=ink,padx=5).pack(side="left")
        self.status = tk.StringVar(value="Prêt")
        tk.Label(mast,textvariable=self.status,font=("Segoe UI",10,"bold"),fg="#31F2C2",bg=ink).pack(side="right")
        tk.Label(mast,text="●",font=("Segoe UI",12),fg="#FF830F",bg=ink,padx=8).pack(side="right")

        self.v = {k: tk.StringVar(value=str(s.get(k, ""))) for k in default_settings()}
        self.v_tout = tk.BooleanVar(value=False)
        pad = {"padx": 8, "pady": 3}

        main = ttk.Frame(root, padding=(18,14))
        main.pack(fill="both", expand=True)
        main.columnconfigure(0, weight=1)

        # 1. Données
        book = ttk.Notebook(main)
        book.grid(row=0,column=0,sticky="ew",pady=(0,12))
        f1, f2, f3 = [ttk.Frame(book,padding=(12,10)) for _ in range(3)]
        for panel,label in [(f1,"01    Données"),(f2,"02    Résultats et participants"),(f3,"03    Paramètres")]:
            book.add(panel,text=label)
        ttk.Label(f3,text="Configuration de l’analyse",font=("Segoe UI",13,"bold")).grid(
            row=1,column=0,columnspan=3,sticky="w",pady=(14,4))
        ttk.Label(f3,text="Laissez le champ vide pour appliquer les paramètres par défaut.\n"
                  "Pour reprendre un protocole, sélectionnez son fichier TOML.").grid(
            row=2,column=0,columnspan=3,sticky="w")
        f1.columnconfigure(1, weight=1)
        ttk.Radiobutton(f1, text="Dossier local · ZIP téléphone et/ou ceintures CWA, GT3X",
                        variable=self.v["source"], value="dossier",
                        command=self._refresh).grid(row=0, column=0, columnspan=3, sticky="w")
        self.e_dossier = ttk.Entry(f1, textvariable=self.v["dossier"])
        self.e_dossier.grid(row=1, column=0, columnspan=2, sticky="ew", **pad)
        self.b_dossier = ttk.Button(f1, text="Parcourir…", command=self._pick_folder)
        self.b_dossier.grid(row=1, column=2, **pad)
        ttk.Radiobutton(f1, text="Dépôt Nextcloud de l’université",
                        variable=self.v["source"], value="nextcloud",
                        command=self._refresh).grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Label(f1, text="Adresse WebDAV :").grid(row=3, column=0, sticky="w", padx=(24, 4))
        self.e_webdav = ttk.Entry(f1, textvariable=self.v["webdav"])
        self.e_webdav.grid(row=3, column=1, columnspan=2, sticky="ew", **pad)
        ttk.Label(f1, text="Identifiant :").grid(row=4, column=0, sticky="w", padx=(24, 4))
        self.e_user = ttk.Entry(f1, textvariable=self.v["utilisateur"], width=30)
        self.e_user.grid(row=4, column=1, sticky="w", **pad)
        ttk.Label(f1, foreground="#555", wraplength=640,
                  text="Adresse WebDAV : dans Nextcloud, Fichiers > Paramètres des fichiers > WebDAV, "
                       "suivie de /AcceleroAP_depot. Le mot de passe d'application est demandé à "
                       "chaque lancement et n'est jamais enregistré.").grid(
            row=5, column=0, columnspan=3, sticky="w", padx=(24, 4))

        self.b_cloud = ttk.Button(f1, text="Comparer les ZIP", command=self._preview)
        self.b_cloud.grid(row=4, column=2, **pad)

        # 2. Résultats
        f2.columnconfigure(0, weight=1)
        ttk.Radiobutton(f2, text="Mettre à jour la base de l’étude avec les nouvelles journées",
                        variable=self.v["sortie"], value="base",
                        command=self._refresh).grid(row=0, column=0, columnspan=2, sticky="w")
        self.e_base = ttk.Entry(f2, textvariable=self.v["base"])
        self.e_base.grid(row=1, column=0, sticky="ew", **pad)
        self.b_base = ttk.Button(f2, text="Choisir…", command=self._pick_base)
        self.b_base.grid(row=1, column=1, **pad)
        self.c_tout = ttk.Checkbutton(f2, text="Tout recalculer", variable=self.v_tout)
        self.c_tout.grid(row=2, column=0, sticky="w", padx=(24, 4))
        ttk.Radiobutton(f2, text="Analyse ponctuelle dans un dossier de résultats",
                        variable=self.v["sortie"], value="ponctuel",
                        command=self._refresh).grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))
        self.e_res = ttk.Entry(f2, textvariable=self.v["resultats"])
        self.e_res.grid(row=4, column=0, sticky="ew", **pad)
        self.b_res = ttk.Button(f2, text="Parcourir…", command=self._pick_results)
        self.b_res.grid(row=4, column=1, **pad)
        ttk.Label(f2, text="Fiche des participants (code, groupe, sexe, âge, IMC… pour filtrer et comparer "
                           "dans l'explorateur) — vide : participants.csv à côté des résultats").grid(
            row=5, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Entry(f2, textvariable=self.v["participants"]).grid(row=6, column=0, sticky="ew", **pad)
        ttk.Button(f2, text="Choisir…", command=self._pick_participants).grid(row=6, column=1, **pad)
        ttk.Button(f2, text="Ouvrir la fiche…", command=self._open_register).grid(row=6, column=2, **pad)

        # 3. Paramètres
        f3.columnconfigure(0, weight=1)
        ttk.Entry(f3, textvariable=self.v["config"]).grid(row=0, column=0, sticky="ew", **pad)
        ttk.Button(f3, text="Choisir…", command=self._pick_config).grid(row=0, column=1, **pad)
        ttk.Button(f3, text="Créer un fichier de paramètres…",
                   command=self._new_config).grid(row=0, column=2, **pad)

        ttk.Label(f3, text="Axivity CWA · Un fichier par participant, nommé avec son code. Horaires du capteur.\n"
                  "Par défaut, seuils hanche et nuits incluses. Utilisez un dossier séparé par protocole.\n"
                  "Le dépôt Nextcloud automatique reste limité aux ZIP.", wraplength=670).grid(
                       row=3, column=0, columnspan=3, sticky="w", pady=8)
        # Boutons
        fb = ttk.Frame(main)
        fb.grid(row=3, column=0, sticky="ew", pady=(2, 4))
        self.b_run = ttk.Button(fb, text="Lancer l’analyse", style="Action.TButton", command=self._run)
        self.b_run.pack(side="left")
        self.b_pairs = ttk.Button(fb, text="Comparer les capteurs", command=self._pairs)
        self.b_pairs.pack(side="left",padx=4)
        self.b_demo = ttk.Button(fb, text="Essai simulé", command=self._demo)
        self.b_demo.pack(side="left", padx=8)
        self.b_studio = ttk.Button(fb, text="Atelier APA-S", style="Lab.TButton", command=self._studio, state="disabled")
        self.b_studio.pack(side="left", padx=4)
        self.pb = ttk.Progressbar(fb, mode="indeterminate", length=90)
        self.pb.pack(side="right")

        # Journal
        fl = ttk.Frame(main)
        fl.grid(row=4, column=0, sticky="nsew")
        main.rowconfigure(4, weight=1)
        self.log_txt = tk.Text(fl, height=4, bg="white",fg=ink,relief="flat",padx=14,pady=10, wrap="word", state="disabled",
                               font=("Consolas" if sys.platform.startswith("win") else "TkFixedFont", 9))
        sb = ttk.Scrollbar(fl, command=self.log_txt.yview)
        self.log_txt.configure(yscrollcommand=sb.set)
        self.log_txt.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        # Résultats
        fr = ttk.Frame(main)
        fr.grid(row=5, column=0, sticky="ew", pady=(6, 0))
        self.b_exp = ttk.Button(fr, text="Explorer les données",
                                command=lambda: self._open("explorateur"), state="disabled")
        self.b_exp.pack(side="left")
        self.b_rap = ttk.Button(fr, text="Rapports",
                                command=lambda: self._open("rapports"), state="disabled")
        self.b_rap.pack(side="left", padx=8)
        self.b_xls = ttk.Button(fr, text="Tableau Excel",
                                command=lambda: self._open("excel"), state="disabled")
        self.b_xls.pack(side="left")
        self.b_dir = ttk.Button(fr, text="Dossier de résultats",
                                command=lambda: self._open("dossier"), state="disabled")
        self.b_dir.pack(side="left", padx=8)

        self._refresh()
        self._log("Choisissez les données et l'emplacement des résultats, puis « Lancer l'analyse ». "
                  "« Essai simulé » montre le résultat sans données réelles.")
        root.after(100, self._poll)

    # -- utilitaires -------------------------------------------------------
    def _settings(self) -> dict:
        return {k: var.get().strip() for k, var in self.v.items()}

    def _refresh(self):
        nc = self.v["source"].get() == "nextcloud"
        base = self.v["sortie"].get() == "base"
        for w in (self.e_dossier, self.b_dossier):
            w.configure(state="disabled" if nc else "normal")
        self.b_cloud.configure(state="normal" if nc and not self.busy else "disabled")
        for w in (self.e_webdav, self.e_user):
            w.configure(state="normal" if nc else "disabled")
        for w in (self.e_base, self.b_base, self.c_tout):
            w.configure(state="normal" if base else "disabled")
        for w in (self.e_res, self.b_res):
            w.configure(state="disabled" if base else "normal")

    def _log(self, msg: str):
        self.log_txt.configure(state="normal")
        self.log_txt.insert("end", msg + "\n")
        self.log_txt.see("end")
        self.log_txt.configure(state="disabled")

    def _poll(self):
        try:
            while True:
                item = self.q.get_nowait()
                if isinstance(item, tuple) and item and item[0] == "__fin__":
                    self._finished(item[1], item[2])
                else:
                    self._log(str(item))
        except queue.Empty:
            pass
        self.root.after(100, self._poll)

    def _pick_folder(self):
        from tkinter import filedialog
        d = filedialog.askdirectory(title="Dossier contenant les ZIP ou fichiers .cwa",
                                    initialdir=self.v["dossier"].get() or str(Path.home()))
        if d:
            self.v["dossier"].set(d)

    def _pick_base(self):
        from tkinter import filedialog
        cur = Path(self.v["base"].get() or default_settings()["base"])
        f = filedialog.asksaveasfilename(
            title="Fichier de la base de l'étude (créé s'il n'existe pas)",
            initialdir=str(cur.parent if cur.parent.exists() else Path.home()),
            initialfile=cur.name, defaultextension=".sqlite", confirmoverwrite=False,
            filetypes=[("Base AccéléroAP", "*.sqlite")])
        if f:
            self.v["base"].set(f)

    def _pick_results(self):
        from tkinter import filedialog
        d = filedialog.askdirectory(title="Dossier des résultats",
                                    initialdir=self.v["resultats"].get() or str(Path.home()))
        if d:
            self.v["resultats"].set(d)

    def _pick_participants(self):
        from tkinter import filedialog
        f = filedialog.askopenfilename(
            title="Fichier des participants (1re colonne : identifiant ; puis groupe, sexe…)",
            filetypes=[("Tableau", "*.csv *.xlsx *.xls"), ("Tous les fichiers", "*.*")])
        if f:
            self.v["participants"].set(f)

    def _register_paths(self) -> tuple[Path, Path]:
        s = self._settings()
        folder = Path(s["base"]).parent if s["sortie"] == "base" else Path(s["resultats"] or ".")
        path = Path(s["participants"]) if s["participants"] else folder / "participants.csv"
        return path, folder

    def _open_register(self):
        from .fiche import open_register_window
        path, folder = self._register_paths()
        save_settings(self._settings())
        try:
            open_register_window(self.root, path, folder)
        except Exception as e:  # noqa: BLE001
            from tkinter import messagebox
            messagebox.showerror(TITRE, f"Impossible d'ouvrir la fiche : {e}")

    def _pick_config(self):
        from tkinter import filedialog
        f = filedialog.askopenfilename(title="Fichier de paramètres",
                                       filetypes=[("Paramètres AccéléroAP", "*.toml")])
        if f:
            self.v["config"].set(f)

    def _new_config(self):
        from tkinter import filedialog, messagebox
        from .config import write_default
        f = filedialog.asksaveasfilename(title="Créer un fichier de paramètres",
                                         initialfile="parametres_etude.toml", defaultextension=".toml",
                                         filetypes=[("Paramètres AccéléroAP", "*.toml")])
        if not f:
            return
        write_default(f)
        self.v["config"].set(f)
        messagebox.showinfo(TITRE, "Fichier créé. Il va s'ouvrir : chaque réglage y est commenté en "
                                   "français. Enregistrez-le après modification, puis relancez l'analyse.")
        try:
            if sys.platform.startswith("win"):
                subprocess.Popen(["notepad.exe", f])
            else:
                open_path(f)
        except OSError:
            pass

    def _manage(self):
        if not self.busy:
            from .gestion import window
            window(self)

    def _pairs(self):
        from .duo_ui import mixed_folder, pairing
        pairing(self, detect=self.v["source"].get()=="dossier" and mixed_folder(self.v["dossier"].get()))

    def _studio(self):
        from .atelier import window
        window(self.root, self.outputs.copy(), open_path)

    def _open(self, key: str):
        p = self.outputs.get(key)
        if p and Path(p).exists():
            open_path(p)

    # -- lancement ---------------------------------------------------------
    def _set_busy(self, busy: bool):
        self.busy = busy
        self.status.set("Traitement en cours…" if busy else "Prêt")
        self.b_studio.configure(state="disabled" if busy or not self.outputs or self.outputs.get("paired") else "normal")
        self._refresh()
        st = "disabled" if busy else "normal"
        self.b_run.configure(state=st)
        self.b_pairs.configure(state=st)
        self.b_demo.configure(state=st)
        self.b_manage.configure(state=st)
        if busy:
            for b in (self.b_exp, self.b_rap, self.b_xls, self.b_dir):
                b.configure(state="disabled")
            self.pb.start(12)
        else:
            self.pb.stop()

    def _start(self, target, *args):
        self._set_busy(True)

        def work():
            try:
                out = target(*args, log=self.q.put)
                self.q.put(("__fin__", out, None))
            except BaseException as e:  # noqa: BLE001 (SystemExit compris)
                msg = str(e) if isinstance(e, (ValueError, SystemExit)) else \
                    f"{type(e).__name__} : {e}\n{traceback.format_exc()}"
                self.q.put(("__fin__", None, msg))

        threading.Thread(target=work, daemon=True).start()

    def _preview(self):
        from tkinter import messagebox, simpledialog
        s = self._settings()
        if not s["webdav"].strip() or not s["utilisateur"].strip():
            messagebox.showinfo(TITRE, "Renseignez l’adresse WebDAV du dossier et votre identifiant.")
            return
        pw = simpledialog.askstring(TITRE, "Mot de passe d’application Nextcloud",
                                    show="•", parent=self.root)
        if pw:
            self._start(preview_cloud, s, pw)

    def _run(self):
        from tkinter import messagebox, simpledialog
        s = self._settings()
        save_settings(s)
        if s["source"] == "dossier" and s["dossier"]:
            from .duo_ui import mixed_folder, pairing
            if mixed_folder(s["dossier"]):
                compare = messagebox.askyesnocancel(
                    TITRE, "Ce dossier contient des exports téléphone et des ceintures.\n\n"
                    "Comparer les deux appareils pour les mêmes sujets ?\n\n"
                    "Oui — choisir les sujets à comparer.\n"
                    "Non — continuer l’analyse habituelle.\n"
                    "Annuler — revenir aux réglages.", parent=self.root)
                if compare is None:
                    return
                if compare:
                    pairing(self, detect=True)
                    return
        pw = None
        if s["source"] == "nextcloud":
            pw = simpledialog.askstring(
                TITRE, f"Mot de passe d'application Nextcloud pour {s['utilisateur'] or '?'} :",
                show="•", parent=self.root)
            if not pw:
                return
        if s["sortie"] == "base" and s["source"] == "dossier" and s["dossier"] and s["base"]:
            try:
                if Path(s["base"]).resolve().is_relative_to(Path(s["dossier"]).resolve()):
                    if not messagebox.askyesno(TITRE, "La base sera rangée dans le dossier des archives. "
                                                      "Si ce dossier est partagé (dépôt Nextcloud), "
                                                      "d'autres personnes pourraient la voir. Continuer ?"):
                        return
            except (OSError, ValueError):
                pass
        self._log("\n— Analyse lancée —")
        self._start(run_job, s, pw, self.v_tout.get())

    def _demo(self):
        self._log("\n— Essai simulé —")
        self._start(run_demo)

    def _finished(self, out, err):
        from tkinter import messagebox
        self._set_busy(False)
        if err:
            self.status.set("À vérifier")
            self._log("Problème : " + err)
            messagebox.showerror(TITRE, err.splitlines()[0] if err else "Erreur")
            return
        preview = bool(out and "preview" in out)
        if preview:
            import tkinter as tk
            from tkinter import ttk
            window = tk.Toplevel(self.root)
            window.title("ActiPoche Lab · Archives Nextcloud")
            window.geometry("760x420")
            files = out["preview"]
            from collections import Counter
            counts=Counter(x['etat'] for x in files)
            ttk.Label(window,text="    ·    ".join(f"{k} ({counts[k]})" for k in
                ('Nouveau','À actualiser','À jour','Local seul'))).pack(pady=8)
            ttk.Label(window,text="Aperçu sans modification. L’analyse téléchargera les ZIP nouveaux ou modifiés. "
                "Les ZIP locaux absents du cloud resteront inclus. Vérifiez le dossier si vous avez changé d’étude.",
                wraplength=680).pack()
            box = tk.Text(window, wrap="none", height=12)
            bar = ttk.Scrollbar(window, command=box.yview)
            box.configure(yscrollcommand=bar.set)
            bar.pack(side="right", fill="y")
            box.pack(fill="both", expand=True, padx=8, pady=8)
            for item in files:
                box.insert("end", f"{item['etat']:<14} {item['taille']/1048576:8.2f} Mo   {item['nom']}\n")
            box.configure(state="disabled")
            out = self.outputs
        self.outputs = out or {}
        self.b_studio.configure(state="normal" if self.outputs and not self.outputs.get("paired") else "disabled")
        for key, b in (("explorateur", self.b_exp), ("rapports", self.b_rap), ("excel", self.b_xls),
                       ("dossier", self.b_dir)):
            b.configure(state="normal" if self.outputs.get(key) and Path(self.outputs[key]).exists() else "disabled")
        if preview:
            return
        self._log("Terminé. Résultats dans : " + str(self.outputs.get("dossier", "")))
        self.status.set("Démonstration" if self.outputs.get("demo") else "Analyse terminée")
        if self.outputs.get("paired"):
            self._log("Comparaison terminée. Les rapports des deux appareils sont accessibles depuis le tableau de bord.")
            self._open("explorateur")
            return
        first = next((k for k in ("explorateur", "rapports") if Path(self.outputs.get(k, "")).exists()), None)
        if first:
            self._log("L'explorateur des données s'ouvre dans votre navigateur (graphiques, moyennes, "
                      "statistiques) ; les rapports par participant sont accessibles depuis sa page."
                      if first == "explorateur" else "Les rapports s'ouvrent dans votre navigateur.")
            try:
                open_path(self.outputs[first])
            except OSError:
                pass


def _start_window(close_after_ms: int | None = None) -> int:
    import tkinter as tk
    root = tk.Tk()
    app = App(root)
    if close_after_ms:
        root.after(close_after_ms, root.destroy)
    w = _QueueWriter(app.q)
    if sys.stdout is None or getattr(sys, "frozen", False):
        sys.stdout = w  # type: ignore[assignment]
    if sys.stderr is None or getattr(sys, "frozen", False):
        sys.stderr = w  # type: ignore[assignment]
    root.mainloop()
    return 0


def main(argv=None) -> int:
    """Point d'entrée de la fenêtre et des contrôles automatiques de l'exécutable :
    --test-auto JOURNAL : analyse des données simulées sans fenêtre (code 0 si réussi)
    --test-gui JOURNAL  : ouvre la fenêtre puis la ferme au bout de 3 s
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in ("--test-auto", "--test-gui"):
        log_path = Path(argv[1]) if len(argv) > 1 else Path(tempfile.gettempdir()) / "actipoche_test.log"
        lines: list[str] = []

        def log(m):
            lines.append(str(m))
            log_path.write_text("\n".join(lines), encoding="utf-8")

        sys.stdout = sys.stderr = _QueueWriter(queue.Queue())  # type: ignore[assignment]
        try:
            if argv[0] == "--test-auto":
                from .atelier import demonstration
                demonstration(log_path.parent / "ActiPoche-Exemples")
                log("ATELIER OK")
                out = run_demo(log=log)
                ok = all(Path(out[k]).exists() for k in ("explorateur", "rapports", "excel", "bilans"))
                log("TEST RÉUSSI" if ok else f"TEST ÉCHOUÉ : fichiers manquants {out}")
                return 0 if ok else 1
            _start_window(close_after_ms=3000)
            log("FENÊTRE OK")
            return 0
        except BaseException:  # noqa: BLE001
            log("TEST ÉCHOUÉ\n" + traceback.format_exc())
            return 1
    return _start_window()


