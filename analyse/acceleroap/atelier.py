"""Atelier de recherche Windows. Entrées ouvertes en lecture seule."""
from __future__ import annotations

import sqlite3
import datetime as dt
from contextlib import closing
from pathlib import Path
import pandas as pd

from .modeles import METRICS, KEY, samples, classify, mixed, csv
from .bilans import reports, figure


def read_table(job, minutes=False):
    if job.get("db"):
        uri = Path(job["db"]).resolve().as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True)) as con:
            d = pd.read_sql("SELECT * FROM minutes" if minutes else "SELECT * FROM jours", con)
        d["participant"] = d.participant.astype(str)
        return d
    root = Path(job["dossier"])
    days = pd.read_csv(root/"synthese_jours.csv", dtype={"participant":str})
    if not minutes:
        return days
    from .analyse import _safe
    parts = []
    for pid,date in days[["participant","date"]].itertuples(index=False,name=None):
        path = root/"participants"/_safe(str(pid))/f"minutes_{date}.csv"
        frame = pd.read_csv(path)
        frame["participant"] = str(pid)
        parts.append(frame)
    return pd.concat(parts,ignore_index=True)


def automatic(job, log):
    try:
        folder = Path(job["dossier"])/"bilans_apa"
        reports(read_table(job),folder,job.get("demo",False))
        job["bilans"] = folder/"index.html"
        log(f"Bilans APA-S disponibles dans {folder}")
    except Exception as exc:
        log(f"Bilans APA-S non produits : {exc}")


def demonstration(output):
    """Petit essai reproductible, distinct des archives et de la base réelle."""
    import numpy as np
    from .modeles import FEATURES
    rng = np.random.default_rng(42)
    info, days, minutes = [], [], []
    for i in range(16):
        pid = f"SIM{i:03d}"
        arm = i % 2
        info.append([pid, "APA" if arm else "Témoin", "2026-01-05"])
        offset = rng.normal(0, 5)
        for week in range(4):
            for day in range(3):
                date = (dt.date(2026,1,5)+dt.timedelta(days=week*7+day)).isoformat()
                pct = round(65 + offset - arm*week*2 + rng.normal(0,4),2)
                wear = int(rng.integers(355,510))
                days.append([pid,date,True,wear,pct,pct*wear/100,int(rng.integers(2600,6100)),int(rng.integers(12,65))])
        for j in range(45):
            label,values = [("assis",[14,10,1,68]),("debout",[18,13,2,24]),
                            ("marche",[96,75,93,22])][j//15]
            minute = f"2026-01-05 10:{j:02d}"
            x = np.maximum(0,rng.normal(values,[8,7,9,20]))
            minutes.append([pid,minute,True,*x,label])
    d = pd.DataFrame(days, columns=["participant","date","jour_valide","duree_port_min",
        "pct_sedentaire","temps_sedentaire_min","pas_total","temps_mvpa_min"])
    f = pd.DataFrame(info,columns=["participant","groupe","date_inclusion"])
    m = pd.DataFrame(minutes,columns=KEY+["has_data"]+FEATURES+["observation"])
    output.mkdir(exist_ok=True,parents=True)
    csv(f,output/"fiche_simulee.csv")
    csv(m[KEY+["observation"]],output/"annotations_simulees.csv")
    csv(d,output/"jours_simules.csv")
    reports(d,output/"bilans",True)
    result = classify(m,m[KEY+["observation"]],output)
    msg,w,_ = mixed(d,f,"pct_sedentaire","Témoin",1,4,2,output)
    for name,frame,groups in [("trajectoires",w,True),("distribution",d,False)]:
        path = output/name
        path.mkdir(exist_ok=True)
        figure(frame,"pct_sedentaire",path,groups)
    (output/"LIRE.txt").write_text("DONNÉES SIMULÉES · démonstration pédagogique. Les minutes annotées et les journées sont deux simulations indépendantes. Ne pas utiliser ces résultats comme preuve.\n"+result+"\n"+msg,encoding="utf-8")
    return output,"Exemples simulés uniquement · 16 participants, 4 semaines, 720 minutes annotées. Ouvrir LIRE.txt puis les dossiers bilans, trajectoires et distribution."


def run(job, action, metric, ref, start, end, minimum, path=None):
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    output = Path(job["dossier"])/"atelier"/(stamp+"-"+action)
    output.mkdir(parents=True)
    if action=="simulation":
        return demonstration(output)
    if action=="annotations":
        m = samples(read_table(job,True))
        template = m[KEY].copy()
        template["observation"] = ""
        csv(template,output/"annotations.csv")
        return output,"Compléter observation avec la référence terrain, en laissant les minutes incertaines vides. Conserver les codes et dates à l’identique."
    if action=="classifier":
        data = pd.read_csv(path,sep=None,engine="python",dtype=str,keep_default_na=False,encoding="utf-8-sig")
        if not set(KEY+["observation"]) <= set(data):
            raise ValueError("Colonnes attendues : participant, minute, observation.")
        return output,classify(read_table(job,True),data,output)
    d = read_table(job)
    if action=="figure":
        figure(d,metric,output)
        return output,"Graphique individuel et données sources disponibles."
    if action!="mixte":
        raise ValueError("Analyse inconnue.")
    from .explorateur import read_participants
    info = read_participants(path)
    msg,w,_ = mixed(d,info,metric,ref.strip(),int(start),int(end),int(minimum),output)
    figure(w,metric,output,grouped=True)
    return output,msg


def window(root,job,open_path):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox
    from concurrent.futures import ThreadPoolExecutor
    dialog = tk.Toplevel(root)
    dialog.title("ActiPoche Lab · Atelier de recherche")
    dialog.transient(root)
    dialog.grab_set()
    dialog.configure(background="#F4F5FB")
    top = tk.Frame(dialog,bg="#161B42",padx=18,pady=12)
    top.pack(fill="x")
    tk.Label(top,text="ActiPoche",bg="#161B42",fg="white",font=("Segoe UI",15,"bold")).pack(side="left")
    tk.Label(top,text=" LAB     /     Atelier APA-S",bg="#161B42",fg="#31F2C2",font=("Segoe UI",11,"bold")).pack(side="left")
    body = ttk.Frame(dialog,padding=14)
    body.pack(fill="both",expand=True)
    def title(s):
        ttk.Label(body,text=s,foreground="#005D54",font=("Segoe UI",11,"bold")).pack(anchor="w",pady=(10,3))
    def note(s):
        ttk.Label(body,text=s,wraplength=570,foreground="#36546a").pack(anchor="w")
    def button(label,command):
        b=ttk.Button(body,text=label,command=command,style="Lab.TButton" if not buttons else "TButton")
        b.pack(fill="x",pady=3)
        buttons.append(b)
        return b
    buttons=[]
    button("Essayer tous les outils sur 16 participants simulés",lambda:launch("simulation"))
    title("01    Bilans individuels APA-S")
    note("Données simulées" if job.get("demo") else str(job["dossier"]))
    if job.get("bilans"):
        button("Ouvrir les bilans imprimables",lambda:open_path(job["bilans"]))
    title("02    Apprentissage supervisé")
    note("Une ligne par minute complète. Exemples de classes observées : assis, debout, marche, téléphone posé. Aucune classe n’est déduite des seuils pour l’entraînement.")
    button("1. Créer la grille d’annotation",lambda:launch("annotations"))
    button("2. Charger la grille annotée et entraîner",lambda:launch("classifier"))
    title("03    Figures et analyse longitudinale")
    metric=ttk.Combobox(body,values=list(METRICS.values()),state="readonly",width=50)
    metric.current(0)
    metric.pack(anchor="w",pady=4)
    button("Exporter la figure individuelle · PDF, SVG, PNG 600 dpi",lambda:launch("figure"))
    note("Modèle à deux groupes. Sélectionner la fiche contenant les codes, groupe et date_inclusion. S1 commence à l’inclusion. Seules les journées valides sont retenues.")
    fields=ttk.Frame(body)
    fields.pack(anchor="w",pady=6)
    entries=[]
    for i,(label,value) in enumerate([("Groupe de référence","Témoin"),("Début","1"),("Fin","4"),("Jours min./sem.","1")]):
        ttk.Label(fields,text=label).grid(row=0,column=i,sticky="w")
        e=ttk.Entry(fields,width=21 if not i else 13)
        e.insert(0,value)
        e.grid(row=1,column=i,padx=(0,8))
        entries.append(e)
    button("Choisir la fiche et calculer le modèle mixte + figure",lambda:launch("mixte"))
    status=tk.StringVar(value="Les résultats sont placés dans un nouveau sous-dossier atelier.")
    ttk.Label(body,textvariable=status,wraplength=570).pack(anchor="w",pady=6)
    pool=ThreadPoolExecutor(max_workers=1)
    def close():
        pool.shutdown(wait=False)
        dialog.destroy()
    dialog.protocol("WM_DELETE_WINDOW",close)
    def launch(action):
        path=None
        if action in ("classifier","mixte"):
            path=filedialog.askopenfilename(parent=dialog,initialdir=job["dossier"],
                filetypes=[("Annotations CSV","*.csv")] if action=="classifier" else [("Fiche","*.csv *.xlsx")])
            if not path:
                return
        for b in buttons:
            b.configure(state="disabled")
        dialog.protocol("WM_DELETE_WINDOW",lambda:None)
        status.set("Calcul en cours…")
        task=pool.submit(run,job,action,list(METRICS)[metric.current()],*[e.get() for e in entries],path)
        def finish():
            if not task.done():
                dialog.after(150,finish)
                return
            dialog.protocol("WM_DELETE_WINDOW",close)
            for b in buttons:
                b.configure(state="normal")
            try:
                folder,msg=task.result()
                status.set("Résultats dans "+str(folder))
                messagebox.showinfo("ActiPoche Lab",msg,parent=dialog)
                open_path(folder)
            except Exception as exc:
                status.set("Calcul interrompu. Vérifier les fichiers et les critères.")
                messagebox.showerror("ActiPoche Lab",str(exc),parent=dialog)
        finish()
