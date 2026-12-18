"""Assistant d'appariement local, séparé du dépôt d'étude."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from .appariement import inventory, run_pairs


import re
import csv
import html
import shutil
import tempfile
import zipfile
from .lecture import peek_export


def sources(phone, belt, temp):
    """Accepte un export, un dossier ou le paquet d'essai Téléphones + Ceintures."""
    p = Path(phone)
    if not phone or not p.exists():
        raise ValueError("Choisissez le ZIP du téléphone ou son dossier.")
    if p.is_file():
        if p.suffix.lower() != '.zip' or not zipfile.is_zipfile(p):
            raise ValueError(f"{p.name} n’est pas un ZIP lisible. Vérifiez le téléchargement.")
        if not peek_export(p):
            with zipfile.ZipFile(p) as z:
                items = [i for i in z.infolist() if not i.is_dir()
                         and Path(i.filename).suffix.lower() in ('.zip', '.gt3x', '.cwa')
                         and '__MACOSX' not in i.filename.split('/')]
                if not any(i.filename.lower().endswith('.zip') for i in items):
                    raise ValueError("Ce ZIP ne contient aucun export téléphone. Choisissez le ZIP créé par ActiPoche dans Export.")
                if len(items)>500 or sum(i.file_size for i in items)>4*1024**3:
                    raise ValueError("Archive volumineuse. Décompressez-la et sélectionnez les dossiers.")
                work = Path(temp)
                belts = {}
                for i, member in enumerate(items):
                    # Aucun chemin fourni par l'archive n'est utilisé pour écrire sur disque.
                    suffix = Path(member.filename).suffix.lower()
                    target = work / (str(i) + suffix)
                    stem = Path(member.filename).stem
                    if suffix != '.zip' and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', stem) and not re.fullmatch(r'CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]',stem,re.I):
                        folder = work / str(i)
                        folder.mkdir()
                        target = folder / (stem + suffix)
                    with z.open(member) as src, target.open('xb') as dst:
                        shutil.copyfileobj(src, dst)
                    if suffix != '.zip':
                        belts[f"{i+1} · {Path(member.filename).name}"] = target
                phones = inventory(work)
                if belts:
                    return phones, belts
                p = work
    phones = inventory(p)
    b = Path(belt)
    if not belt or not b.exists():
        raise ValueError("Téléphone reconnu. Ajoutez le fichier de ceinture .cwa ou .gt3x, ou choisissez son dossier.")
    paths = [b] if b.is_file() else sorted(b.rglob('*'))
    belts = {(f.name if b.is_file() else str(f.relative_to(b))):f for f in paths
             if f.is_file() and f.suffix.lower() in ('.cwa','.gt3x')}
    if not belts:
        raise ValueError("Aucune ceinture. Choisissez directement un fichier .cwa ou .gt3x.")
    return phones, belts


def analyse_pairs(temp, phones, links, dest, n, config, participants, log=print):
    with temp:
        result = run_pairs(phones, links, dest, n, config, participants, log=log)
        root = result['dossier']
        with (root/'jours.csv').open(encoding='utf-8-sig') as f:
            days = list(csv.DictReader(f))
        kept = [d for d in days if d['retenu']=='True']
        longest = max((int(d['commun_min']) for d in days),default=0)
        msg = f"{len(kept)} journée(s) retenue(s) sur {len(days)} · minimum de {n} min par jour."
        if not kept:
            msg += (f" Le maximum observé est de {longest} min communes. Vérifiez le seuil et les critères de port." if longest
                    else " Aucune minute commune exploitable. Vérifiez la date, les horloges, la période et le port des deux capteurs.")
        log(msg)
        lines = []
        for d in days:
            cells = [d['participant'], d['date'], d['commun_min'], d['decision']]
            for metric in ('pas_total','temps_mvpa_min'):
                for side in ('telephone','ceinture','ecart'):
                    v = d.get(metric+'_'+side)
                    cells.append(f"{float(v):+.0f}" if v and side=='ecart' else f"{float(v):.0f}" if v else '—')
            lines.append('<tr>'+''.join('<td>'+html.escape(v)+'</td>' for v in cells)+'</tr>')
        summary = f"""<section><h2>Résultats sur les mêmes minutes</h2><p><strong>{msg}</strong></p>
        <p>Une minute compte si les deux appareils ont des mesures valides au même moment.
        Un écart de +10 pas signifie que le téléphone estime 10 pas de plus que la ceinture.
        Seules les journées retenues entrent dans les moyennes.</p>
        <div style="overflow:auto;max-height:340px"><table><thead><tr><th colspan="4">Durée et sélection</th>
        <th colspan="3">Pas estimés</th><th colspan="3">Activité modérée à élevée (min)</th></tr>
        <tr><th>Code</th><th>Date</th><th>Min communes</th><th>Décision</th>
        <th>Téléphone</th><th>Ceinture</th><th>Écart</th><th>Téléphone</th><th>Ceinture</th><th>Écart</th></tr></thead>
        <tbody>{''.join(lines)}</tbody></table></div></section>"""
        page = result['explorateur']
        page.write_text(page.read_text(encoding='utf8').replace('<main>', '<main>'+summary,1),encoding='utf8')
        return result


def pairing(app):
    s=app._settings()
    win=tk.Toplevel(app.root)
    win.title("ActiPoche Lab · Téléphone et ceinture")
    win.geometry("960x650")
    win.minsize(780,530)
    win.transient(app.root)
    win.grab_set()
    win.columnconfigure(1,weight=1)
    win.rowconfigure(6,weight=1)
    head=tk.Label(win,text="1   Choisissez les mesures du téléphone et de la ceinture",anchor='w',bg='#161B42',fg='#58F3CE',
                  font=('Segoe UI',15,'bold'),padx=18,pady=10)
    head.grid(row=0,column=0,columnspan=3,sticky='ew')
    values=[tk.StringVar(value=v) for v in (s.get('dossier',''),'',s.get('resultats',''))]
    phones={}
    choices={}
    offsets={}
    files={}
    current=[]
    scratch=[]
    def reset(*_):
        current.clear()
        for widget in rows.winfo_children():
            widget.destroy()
        for tmp in scratch:
            tmp.cleanup()
        scratch.clear()
        launch.configure(state='disabled')
        label.set('Cliquez sur Détecter pour vérifier les codes. Un ZIP d’essai complet suffit en première ligne.')
    def choose(i):
        kinds = [('Archive téléphone ou essai', '*.zip')] if i==0 else [('Ceinture', '*.cwa *.gt3x')]
        name=filedialog.askopenfilename(parent=win,title='Sélectionner un fichier',filetypes=kinds+[('Tous','*')])
        if name:
            values[i].set(name)
    def select(i):
        d=filedialog.askdirectory(parent=win,title='Choisir le dossier',mustexist=True)
        if d:
            values[i].set(d)
    for i,label in enumerate(['Téléphone ou essai','Ceinture (CWA / GT3X)','Enregistrer les résultats']):
        ttk.Label(win,text=label).grid(row=i+1,column=0,padx=10,sticky='w')
        ttk.Entry(win,textvariable=values[i]).grid(row=i+1,column=1,sticky='ew',pady=4)
        buttons=ttk.Frame(win)
        buttons.grid(row=i+1,column=2,padx=10,pady=2)
        if i<2:
            ttk.Button(buttons,text='ZIP…' if i==0 else 'Fichier…',command=lambda i=i:choose(i)).pack(side='left')
        ttk.Button(buttons,text='Dossier…',command=lambda i=i:select(i)).pack(side='left')
    bar=ttk.Frame(win)
    bar.grid(row=4,column=0,columnspan=3,sticky='ew',padx=10,pady=5)
    minimum=tk.StringVar(value='240')
    label=tk.StringVar(value='Un fichier ceinture par code. Le nom ABC123.cwa présélectionne ABC123.')
    ttk.Label(win,textvariable=label,wraplength=665).grid(row=5,column=0,columnspan=3,sticky='w',padx=12)
    box=ttk.Frame(win)
    box.grid(row=6,column=0,columnspan=3,sticky='nsew',padx=10)
    canvas=tk.Canvas(box,bg='white',highlightthickness=0)
    scroll=ttk.Scrollbar(box,orient='vertical',command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set)
    scroll.pack(side='right',fill='y')
    canvas.pack(side='left',fill='both',expand=True)
    rows=ttk.Frame(canvas)
    rows.columnconfigure(1,weight=1)
    handle=canvas.create_window(0,0,anchor='nw',window=rows)
    rows.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
    canvas.bind('<Configure>',lambda e:canvas.itemconfigure(handle,width=e.width))
    def folders():
        return [v.get().strip().strip('"') for v in values[:2]]
    def scan():
        reset()
        try:
            p,b=folders()
            tmp=tempfile.TemporaryDirectory(prefix='actipoche_')
            scratch.append(tmp)
            found,belts=sources(p,b,tmp.name)
            if any(Path(tmp.name) in f.parents for f in belts.values()) and b:
                raise ValueError("Ce ZIP contient déjà les ceintures. Effacez le chemin de la deuxième ligne pour utiliser celles du ZIP.")
            phones.clear()
            phones.update(found)
            files.clear()
            files.update(belts)
            choices.clear()
            offsets.clear()
            for widget in rows.winfo_children():
                widget.destroy()
            for col,title in enumerate(['Participant · exports','Ceinture à comparer','Décalage (s)']):
                ttk.Label(rows,text=title).grid(row=0,column=col,sticky='w',padx=8)
            for i,code in enumerate(sorted(phones),1):
                matches=[k for k,f in files.items() if (Path(k.split(' · ',1)[-1]).stem if Path(tmp.name) in f.parents else f.stem).casefold()==code.casefold()]
                choices[code]=tk.StringVar(value=matches[0] if len(matches)==1 else '')
                offsets[code]=tk.StringVar(value='0')
                ttk.Label(rows,text=f'{code}  ·  {len(phones[code])} export(s)').grid(row=i,column=0,padx=8,sticky='w')
                ttk.Combobox(rows,textvariable=choices[code],values=['',*files],state='readonly').grid(row=i,column=1,padx=6,pady=3,sticky='ew')
                ttk.Entry(rows,textvariable=offsets[code],width=9).grid(row=i,column=2,padx=8)
            label.set(f'{len(phones)} codes · {len(files)} ceintures. Vérifiez les correspondances. Une case vide exclut ce code.')
            if Path(p).name.casefold()=="essai-comparaison.zip" and set(phones)=={"AAA001","ABC123","BBB002","CCC003"} and minimum.get()=="240":
                if messagebox.askyesno("Essai simulé", "Cet essai comporte 4 minutes communes par personne. Avec 240 minutes, toutes les journées seront exclues. Utiliser 2 minutes pour cet essai ?",parent=win):
                    minimum.set("2")
            current.extend([p,b])
            launch.configure(state='normal')
        except Exception as e:
            messagebox.showerror('Lecture des dossiers',str(e),parent=win)
    ttk.Button(bar,text='2   Détecter',command=scan).pack(side='left')
    ttk.Label(bar,text='Minimum commun par jour (min)').pack(side='left',padx=10)
    ttk.Entry(bar,width=6,textvariable=minimum).pack(side='left')
    ttk.Button(bar,text="Essai · 2 min",command=lambda:minimum.set('2')).pack(side='left',padx=6)
    ttk.Button(bar,text="Étude · 240 min",command=lambda:minimum.set('240')).pack(side='left')
    ttk.Label(win,text="Pour Essai-Comparaison.zip, choisissez Essai (2 min). Chaque paire dispose de 4 min communes. "
              "Pour une étude, indiquez le minimum prévu au protocole. Laissez le décalage à 0 si les horloges concordent. "
              "Si la ceinture retarde de 7 secondes, saisissez 7.",wraplength=730).grid(row=7,column=0,columnspan=3,padx=12,pady=5,sticky='w')
    def start():
        try:
            if current!=folders():
                raise ValueError('Cliquez sur Détecter les fichiers.')
            if not values[2].get().strip():
                raise ValueError('Choisissez le dossier de destination.')
            links={p:(files[v.get()],int(offsets[p].get())) for p,v in choices.items() if v.get()}
            if not links:
                raise ValueError("Associez au moins une ceinture au code du téléphone dans la liste déroulante.")
            try:
                n=int(minimum.get())
            except ValueError:
                raise ValueError("Saisissez un nombre entier de minutes, de 1 à 1 440.")
            if not links or not 1<=n<=1440 or any(abs(v[1])>86400 for v in links.values()):
                raise ValueError('Sélectionnez les paires et vérifiez les durées et corrections en secondes.')
            used={v[0].resolve() for v in links.values()}
            if len(used)!=len(links):
                raise ValueError('Une ceinture a été affectée à plusieurs participants.')
            if not messagebox.askokcancel('Vérifier les paires',f'{len(links)} paire(s) · {len(phones)-len(links)} code(s) exclu(s) · {len(files)-len(used)} ceinture(s) inutilisée(s).\nSeuil de {n} minutes communes. Les horloges ont-elles été vérifiées ?',parent=win):
                return
            dest=values[2].get().strip()
            temp=scratch.pop()
            win.destroy()
            app._start(analyse_pairs,temp,phones,links,dest,n,s.get('config'),s.get('participants'))
        except Exception as e:
            messagebox.showerror('Appariement',str(e),parent=win)
    launch=ttk.Button(win,text='3   Lancer la comparaison',style='Action.TButton',command=start)
    launch.grid(row=8,column=0,columnspan=3,sticky='ew',padx=10,pady=8)
    for var in values[:2]:
        var.trace_add('write',reset)
    win.protocol('WM_DELETE_WINDOW',lambda:(reset(),win.destroy()))
    reset()
