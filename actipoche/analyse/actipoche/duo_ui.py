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


def mixed_folder(folder):
    """Repérer les deux types de fichiers sans charger les signaux."""
    if not folder or not Path(folder).is_dir():
        return False
    phone = belt = False
    for f in Path(folder).rglob('*'):
        if not f.is_file():
            continue
        phone |= f.suffix.lower() == '.zip' or f.name == 'meta.json'
        belt |= f.suffix.lower() in ('.cwa', '.gt3x')
        if phone and belt:
            return True
    return False


def suggestions(phones, files, temporary):
    """Seul un code exact et unique autorise une présélection."""
    by_code = {}
    for key, path in files.items():
        name = Path(key.split(' · ', 1)[-1]) if Path(temporary) in path.parents else path
        by_code.setdefault(name.stem.casefold(), []).append(key)
    return {code: by_code.get(code.casefold(), []) for code in phones}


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
    if not belt and Path(phone).is_dir():
        belt = phone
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
        return result


def pairing(app, detect=False):
    s=app._settings()
    win=tk.Toplevel(app.root)
    win.title("ActiPoche Lab · Téléphone et ceinture")
    win.geometry("960x650")
    win.minsize(780,530)
    win.transient(app.root)
    win.grab_set()
    win.columnconfigure(1,weight=1)
    win.rowconfigure(6,weight=1)
    head=tk.Label(win,text="1   Dossier commun ou fichiers séparés",anchor='w',bg='#161B42',fg='#58F3CE',
                  font=('Segoe UI',15,'bold'),padx=18,pady=10)
    head.grid(row=0,column=0,columnspan=3,sticky='ew')
    values=[tk.StringVar(value=v) for v in (s.get('dossier','') if s.get('source','dossier')=='dossier' else '','',s.get('resultats',''))]
    phones={}
    choices={}
    enabled={}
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
        label.set('Dossier commun : laissez la deuxième ligne vide. Le code du ZIP P01 correspond à P01.cwa ou P01.gt3x.')
    def choose(i):
        kinds = [('Archive téléphone ou essai', '*.zip')] if i==0 else [('Ceinture', '*.cwa *.gt3x')]
        name=filedialog.askopenfilename(parent=win,title='Sélectionner un fichier',filetypes=kinds+[('Tous','*')])
        if name:
            values[i].set(name)
    def select(i):
        d=filedialog.askdirectory(parent=win,title='Choisir le dossier',mustexist=True)
        if d:
            values[i].set(d)
    for i,label in enumerate(['Dossier commun ou ZIP','Ceinture séparée (facultatif)','Enregistrer les résultats']):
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
            enabled.clear()
            choices.clear()
            offsets.clear()
            for widget in rows.winfo_children():
                widget.destroy()
            options=suggestions(phones,files,tmp.name)
            def refresh(*_):
                n=sum(flag.get() for flag in enabled.values())
                label.set(f"{n} sujet(s) coché(s) sur {len(phones)} · {len(files)} ceinture(s) trouvée(s). "
                          "Choisissez manuellement les fichiers sans correspondance. Seuls les sujets cochés seront comparés.")
            def check_all(value):
                for code, flag in enabled.items():
                    flag.set(value and bool(choices[code].get()))
                refresh()
            actions=ttk.Frame(rows)
            actions.grid(row=0,column=0,columnspan=3,sticky='w')
            ttk.Button(actions,text="Cocher les paires",command=lambda:check_all(True)).pack(side="left")
            ttk.Button(actions,text="Tout décocher",command=lambda:check_all(False)).pack(side="left")
            for col,title in enumerate(['Comparer · code du ZIP','Fichier de ceinture','Décalage (s)']):
                ttk.Label(rows,text=title).grid(row=1,column=col,sticky='w',padx=8)
            for i,code in enumerate(sorted(phones,key=lambda c:(len(options[c])!=1,c)),2):
                matches=options[code]
                choices[code]=tk.StringVar(value=matches[0] if len(matches)==1 else '')
                enabled[code]=tk.BooleanVar(value=len(matches)==1)
                offsets[code]=tk.StringVar(value='0')
                ttk.Checkbutton(rows,text=f'{code} · {len(phones[code])} export(s)',variable=enabled[code],
                                command=refresh).grid(row=i,column=0,padx=8,sticky='w')
                combo=ttk.Combobox(rows,textvariable=choices[code],values=['',*matches,*[k for k in files if k not in matches]],state='readonly')
                combo.grid(row=i,column=1,padx=6,pady=3,sticky='ew')
                def changed(event,c=code):
                    enabled[c].set(bool(choices[c].get()))
                    refresh()
                combo.bind('<<ComboboxSelected>>',changed)
                ttk.Entry(rows,textvariable=offsets[code],width=9).grid(row=i,column=2,padx=8)
            refresh()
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
            missing=[c for c,flag in enabled.items() if flag.get() and not choices[c].get()]
            if missing:
                raise ValueError("Choisissez une ceinture ou décochez ces sujets : "+", ".join(missing))
            links={p:(files[v.get()],int(offsets[p].get())) for p,v in choices.items() if enabled[p].get()}
            if not links:
                raise ValueError("Cochez au moins un sujet et choisissez sa ceinture.")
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
    if detect:
        scan()


def cloud_phones(settings, password, cache):
    from .nextcloud import list_zips, sync_folder
    url, user = settings['webdav'].strip(), settings['utilisateur'].strip()
    files = list_zips(url, user, password)
    sync_folder(url, user, password, cache, log=lambda _: None, files=files)
    # Ne pas associer les ZIP d'une ancienne étude restés sur ce PC.
    return inventory(cache, files=[cache / f['nom'] for f in files])


def focus_window(app):
    import queue
    import threading
    from tkinter import simpledialog
    from .appariement import run_focus

    settings = app._settings()
    cloud = settings['source'] == 'nextcloud'
    base = settings.get('base') if settings['sortie'] == 'base' else None
    dest = Path(base).parent if base else Path(settings['resultats']) if settings.get('resultats') else None
    cache = dest / 'archives_recues' if dest else None
    win = tk.Toplevel(app.root)
    win.title("ActiPoche Lab · Comparer les capteurs")
    win.transient(app.root)
    win.grab_set()
    tk.Label(win, text="Téléphone  ×  Ceinture", anchor="w", bg="#161B42", fg="#58F3CE",
             font=("Segoe UI", 16, "bold"), padx=22, pady=14).pack(fill='x')
    body = ttk.Frame(win, padding=18)
    body.pack(fill='both', expand=True)
    body.columnconfigure(0, weight=1)
    phones = {}
    selected = tk.StringVar()
    belt = tk.StringVar()
    status = tk.StringVar(value="Choisis la source des archives ActiPoche.")
    busy = False

    def load(folder=None, remote=False):
        nonlocal busy
        if busy:
            return
        password = None
        if remote:
            if not cache or not settings.get('webdav') or not settings.get('utilisateur'):
                messagebox.showinfo("Nextcloud", "Renseigne le dépôt Nextcloud, le compte et la destination sur l’écran principal.", parent=win)
                return
            password = simpledialog.askstring("Nextcloud", "Mot de passe d’application · "+settings['utilisateur'], show="•", parent=win)
            if not password:
                return
        elif not folder:
            return
        busy = True
        selected.set('')
        codes.configure(values=())
        phones.clear()
        status.set("Synchronisation des ZIP Nextcloud…" if remote else "Lecture des identifiants…")
        result = queue.Queue()

        def scan():
            try:
                result.put(cloud_phones(settings, password, cache) if remote else inventory(folder))
            except Exception as exc:
                result.put(str(exc))

        def poll():
            nonlocal busy
            if result.empty():
                win.after(100, poll)
                return
            busy = False
            data = result.get()
            if isinstance(data, str):
                status.set(data)
                return
            phones.update(data)
            codes.configure(values=sorted(phones))
            if len(phones) == 1:
                selected.set(next(iter(phones)))
            status.set(f"{len(phones)} participant(s) · " + ("Nextcloud à jour" if remote else str(folder)))

        threading.Thread(target=scan, daemon=True).start()
        win.after(100, poll)

    def choose():
        path = filedialog.askopenfilename(parent=win, title="Enregistrement continu de la ceinture",
                                          filetypes=[("Axivity CWA", "*.cwa")])
        if path:
            belt.set(path)

    def start():
        pid = selected.get()
        if busy or pid not in phones or not Path(belt.get()).is_file():
            messagebox.showinfo("Comparaison", "Choisis un participant et son fichier CWA.", parent=win)
            return
        try:
            offset, threshold = int(seconds.get()), int(minimum.get())
            if not 1 <= threshold <= 1440 or abs(offset) > 86400:
                raise ValueError
        except ValueError:
            messagebox.showinfo("Réglages", "Correction entière de ± 86 400 s maximum et seuil de 1 à 1 440 min.", parent=win)
            return
        output = dest or filedialog.askdirectory(parent=win, title="Résultats")
        if output:
            path = Path(belt.get())
            win.destroy()
            app._start(run_focus, {pid: phones[pid]}, pid, path, offset, output, threshold, settings.get('config'))

    def advanced():
        if not busy:
            win.destroy()
            pairing(app, detect=not cloud and mixed_folder(settings.get('dossier')))

    def title(row, label):
        ttk.Label(body, text=label, font=('Segoe UI', 11, 'bold')).grid(row=row, columnspan=2, sticky='w', pady=(8,5))

    title(0, "1   Participant ActiPoche")
    buttons = ttk.Frame(body)
    buttons.grid(row=1, columnspan=2, sticky='w')
    for label, fn in [
        ("Actualiser depuis Nextcloud", lambda: load(remote=True)),
        ("Déjà synchronisés", lambda: load(cache)),
        ("Dossier local…", lambda: load(filedialog.askdirectory(parent=win)))
    ]:
        ttk.Button(buttons, text=label, command=fn).pack(side='left', padx=(0,5))
    ttk.Label(body, textvariable=status, wraplength=530).grid(row=2, columnspan=2, sticky='w', pady=6)
    codes = ttk.Combobox(body, textvariable=selected, state='readonly', height=14)
    codes.grid(row=3, columnspan=2, sticky='ew')
    title(4, "2   Ceinture du même participant")
    ttk.Entry(body, textvariable=belt, state='readonly', width=48).grid(row=5, sticky='ew')
    ttk.Button(body, text="Choisir le CWA…", command=choose).grid(row=5, column=1, padx=(8,0))
    title(6, "3   Plages communes")
    options = ttk.Frame(body)
    options.grid(row=7, columnspan=2, sticky='w')
    seconds, minimum = [ttk.Entry(options, width=8) for _ in range(2)]
    for label, entry, value in [("Correction CWA (s)", seconds, "0"), ("Minimum commun (min/j)", minimum, "240")]:
        ttk.Label(options, text=label).pack(side='left', padx=(0,6))
        entry.insert(0,value)
        entry.pack(side='left', padx=(0,14))
    ttk.Label(body, wraplength=530, text="Si la ceinture retarde de 2 min, saisis +120. Les journées courtes restent visibles. Tu pourras réintégrer les poses dans le graphique.").grid(row=8, columnspan=2, sticky='w', pady=9)
    ttk.Button(body, text="Ouvrir les journées", style="Action.TButton", command=start).grid(row=9, columnspan=2, sticky='ew')
    ttk.Button(body, text="Mode complet · plusieurs participants, GT3X et rapports", command=advanced).grid(row=10,columnspan=2, pady=(10,0))
    if cloud:
        status.set("Actualise Nextcloud ou utilise les ZIP déjà synchronisés sur ce PC.")
    elif settings.get('dossier'):
        load(settings['dossier'])
