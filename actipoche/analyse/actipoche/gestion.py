"""Gestion locale des études. Aucun appel réseau, aucune suppression de fichier."""
from contextlib import closing
from datetime import datetime
import json
from pathlib import Path
import re
import sqlite3

TABLES = ('jours', 'minutes', 'profil_horaire', 'qualite')


def new_study(folder):
    root = Path(folder).resolve()
    root.mkdir(exist_ok=True)
    if any(root.iterdir()):
        raise ValueError("Choisissez un dossier vide pour la nouvelle étude.")
    for name in ('imports','etude','resultats'):
        (root/name).mkdir()
    return dict(source='dossier', dossier=str(root/'imports'), sortie='base',
                base=str(root/'etude'/'actipoche_lab.sqlite'), resultats=str(root/'resultats'),
                participants='', config='', webdav='', utilisateur='')


def database(settings):
    if not settings.get('base'):
        raise ValueError("Choisissez une base d’étude.")
    db=Path(settings['base']).with_suffix('.sqlite')
    if db.is_symlink() or db.is_dir():
        raise ValueError("La base doit être un fichier SQLite local.")
    return db.resolve()


def _tables(con):
    names={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if not {'infos','fichiers'} <= names:
        raise ValueError("Base non reconnue. Choisissez une base ActiPoche Lab.")
    return names


def roster(db):
    if not db.exists():
        return [],[]
    with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as con:
        names=_tables(con)
        def codes(table):
            if table not in names:
                return []
            return [r[0] for r in con.execute(f'SELECT DISTINCT participant FROM "{table}" ORDER BY participant')]
        return codes('jours'),codes('exclusions')


def planned(s,action):
    """Limiter le déplacement aux fichiers générés, sans parcourir le dépôt source."""
    db=database(s) if action!='results' else None
    root=db.parent if db else None
    if action=='results':
        if not s.get('resultats'):
            raise ValueError("Choisissez le dossier des résultats.")
        root=Path(s['resultats']).resolve()
    if root.parent==root:
        raise ValueError("Sélectionnez un dossier dédié à l’étude.")
    paths=[]
    if action!='results' and any(x!=db for x in root.glob('*.sqlite')):
        raise ValueError("Plusieurs bases ou base différente dans ce dossier. Utilisez un dossier dédié.")
    if action=='results' and any(root.glob('*.sqlite')):
        raise ValueError("Résultats et base partagent un dossier. Séparez-les avant cette opération.")
    if action!='results' and not db.exists() and not (root/'archives_recues'/'.actipoche_etags.json').is_file():
        return root,[]
    if action!='results' and db.exists():
        roster(db)
        if any(Path(str(db)+x).exists() for x in ('-wal','-shm','-journal')):
            raise ValueError("Fermez les autres accès à la base et réessayez.")
        paths.append(db)
    def reports(folder):
        paths.extend([folder/'explorateur.html',folder/'rapports'/'index.html',folder/'bilans_apa'/'index.html'])
        paths.extend((folder/'rapports').glob('rapport_*.html'))
        paths.extend((folder/'bilans_apa').glob('bilan-*.html'))

    def standalone(folder):
        marker=folder/'parametres_utilises.json'
        if not marker.is_file() or 'version_outil' not in json.loads(marker.read_text(encoding='utf8')):
            return
        paths.extend(folder/name for name in ('synthese.xlsx','synthese_jours.csv',
            'synthese_participants.csv','profil_horaire.csv','parametres_utilises.json'))
        paths.extend((folder/'participants').glob('*/minutes_????-??-??.csv'))
        paths.extend((folder/'participants').glob('*/qualite.json'))
        reports(folder)

    if action=='results':
        standalone(root)
        for folder in root.glob('Comparaison_*'):
            if (re.fullmatch(r'Comparaison_\d{8}_\d{6}_\d{6}',folder.name)
                    and (folder/'appariement.csv').is_file() and (folder/'comparaison.html').is_file()):
                paths.extend(folder/name for name in ('comparaison.html','comparaison.xlsx','accord.csv',
                    'participants.csv','jours.csv','horaires.csv','confusion.csv','appariement.csv','minutes_communes.csv'))
                for side in ('telephone','ceinture'):
                    standalone(folder/side)
    elif db.exists():
        paths.append(db.with_suffix('.xlsx'))
        reports(root)
    if action in ('clear','results'):
        cache=root/'archives_recues'
        state=cache/'.actipoche_etags.json'
        if state.is_file():
            known=json.loads(state.read_text(encoding='utf8'))
            if not isinstance(known,dict):
                raise ValueError("Historique Nextcloud illisible.")
            paths.append(state)
            paths.extend(p for p in cache.iterdir() if p.name in known and p.suffix.lower()=='.zip')
    found=[]
    protected={Path(s[k]).resolve() for k in ('participants','config') if s.get(k)}
    for f in paths:
        if not f.is_file():
            continue
        if f.is_symlink() or f.resolve()!=f or f in protected:
            raise ValueError(f"Chemin protégé ou redirigé : {f}")
        found.append(f)
    return root,sorted(set(found))


def manage(s,action,destination,expected,code=None):
    if action not in ('remove','restore','clear','results'):
        raise ValueError("Action non reconnue.")
    root,files=planned(s,action)
    if files!=expected or not files:
        raise ValueError("La liste des fichiers a changé. Vérifiez à nouveau le contenu.")
    dest=Path(destination).resolve()
    if (s.get('base') and dest.is_relative_to(database(s).parent)) or dest.is_relative_to(root) or any(dest.is_relative_to(Path(s[k]).resolve())
            for k in ('dossier','resultats') if s.get(k)):
        raise ValueError("Choisissez une sauvegarde hors des dossiers d’import et de résultats.")
    if dest.stat().st_dev!=root.stat().st_dev:
        raise ValueError("Choisissez une sauvegarde sur le même disque pour un déplacement réversible.")
    db=database(s) if action!='results' else None
    single=action in ('remove','restore')
    if single:
        active,excluded=roster(db)
        if code not in (active if action=='remove' else excluded):
            raise ValueError("Sélectionnez un code dans la liste correspondante.")
    backup=dest/datetime.now().strftime('Sauvegarde_ActiPoche_%Y%m%d_%H%M%S_%f')
    backup.mkdir()
    moved=[]
    try:
        # Copie cohérente de la base avant toute modification individuelle.
        if single:
            with closing(sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)) as src, \
                 closing(sqlite3.connect(backup/db.name)) as dst:
                src.backup(dst)
        for f in files:
            if single and f==db:
                continue
            target=backup/f.relative_to(root)
            target.parent.mkdir(parents=True,exist_ok=True)
            f.rename(target)
            moved.append((f,target))
        if single:
            with closing(sqlite3.connect(db.as_uri()+'?mode=rw',uri=True)) as con, con:
                con.execute('BEGIN IMMEDIATE')
                names=_tables(con)
                con.execute('CREATE TABLE IF NOT EXISTS exclusions (participant TEXT PRIMARY KEY)')
                if action=='remove':
                    con.execute('INSERT INTO exclusions VALUES (?)',(code,))
                    for t in TABLES:
                        if t in names:
                            con.execute(f'DELETE FROM "{t}" WHERE participant=?',(code,))
                else:
                    con.execute('DELETE FROM exclusions WHERE participant=?',(code,))
                # Réexaminer les index, y compris les archives multi-participants.
                if action=='remove':
                    for key,ids in con.execute('SELECT chemin,participants FROM fichiers').fetchall():
                        if code in ids.split('|'):
                            others='|'.join(x for x in ids.split('|') if x!=code)
                            if others:
                                con.execute("UPDATE fichiers SET participants=?,empreinte='' WHERE chemin=?",(others,key))
                            else:
                                con.execute('DELETE FROM fichiers WHERE chemin=?',(key,))
                con.execute("INSERT OR REPLACE INTO infos VALUES ('reconstruire','1')")
    except Exception as exc:
        for f,target in reversed(moved):
            if not f.exists():
                target.rename(f)
        raise RuntimeError(f"Opération interrompue. Vérifiez la sauvegarde {backup}. {exc}") from exc
    return backup


def window(app):
    import tkinter as tk
    from tkinter import ttk,messagebox,filedialog
    from .interface import save_settings, recent_studies, study_key, default_settings
    s=app._settings()
    win=tk.Toplevel(app.root)
    win.title("ActiPoche Lab · Gérer l’étude")
    win.transient(app.root)
    win.grab_set()
    win.columnconfigure(0,weight=1)
    def note(msg):
        ttk.Label(win,text=msg,wraplength=650,justify='left').grid(sticky='ew',padx=18,pady=5)
    def choose(title):
        return filedialog.askdirectory(parent=win,title=title,mustexist=True)
    def finish(msg):
        app.outputs={}
        app.v_tout.set(False)
        for b in (app.b_exp,app.b_rap,app.b_xls,app.b_dir,app.b_studio):
            b.configure(state='disabled')
        app._refresh()
        app.status.set('Prêt')
        app.log_txt.configure(state='normal')
        app.log_txt.delete('1.0','end')
        app._log(msg)
        win.destroy()
        messagebox.showinfo('ActiPoche Lab',msg,parent=app.root)
    def create():
        folder=choose("Créez ou choisissez un dossier vide pour la nouvelle étude")
        if not folder or not messagebox.askokcancel("Nouvelle étude",
                f"Créer une étude vide dans {folder} ? L’ancienne étude et ses fichiers restent en place. Les réglages de connexion seront réinitialisés.",parent=win):
            return
        try:
            new=new_study(folder)
            save_settings(s)
            for k,v in new.items():
                app.v[k].set(v)
            save_settings(new)
            finish("Nouvelle étude créée. Placez les ZIP et CWA dans "+new['dossier'])
        except Exception as e:
            messagebox.showerror("Nouvelle étude",str(e),parent=win)
    def act(action,code=None):
        try:
            if action in ('remove','restore') and not code:
                raise ValueError("Sélectionnez d’abord un participant.")
            root,files=planned(s,action)
            if not files:
                messagebox.showinfo("Étude","Aucun fichier généré à déplacer dans "+str(root),parent=win)
                return
            dest=choose("Sauvegarde obligatoire · dossier local privé, hors import, sur le même disque")
            if not dest:
                return
            intent={'remove':f"Retirer {code} de la base et bloquer son réimport dans cette base",
                    'restore':f"Autoriser le réimport de {code} à la prochaine analyse",
                    'clear':"Vider la base locale, ses exclusions, ses exports et son cache Nextcloud",
                    'results':"Vider les résultats ponctuels, les comparaisons et leur cache Nextcloud"}[action]
            size=sum(f.stat().st_size for f in files)/1048576
            preview=tk.Toplevel(win)
            preview.title('Vérifier avant de confirmer')
            preview.transient(win)
            preview.grab_set()
            ttk.Label(preview,text=f"{intent} ?\n{root}\n{len(files)} fichier(s) · {size:.1f} Mo\nSauvegarde dans {dest}",
                      wraplength=650).pack(padx=16,pady=12)
            box=tk.Text(preview,height=10,width=76,wrap='char')
            box.pack(fill='both',expand=True,padx=12)
            box.insert('end','\n'.join(str(f.relative_to(root)) for f in files))
            box.configure(state='disabled')
            def cancel():
                preview.destroy()
                win.grab_set()
            preview.protocol('WM_DELETE_WINDOW',cancel)
            def confirm():
                cancel()
                try:
                    path=manage(s,action,dest,files,code)
                except Exception as exc:
                    messagebox.showerror('Gestion',str(exc),parent=win)
                    return
                finish("Sauvegarde créée dans "+str(path)+"\nRelancez l’analyse pour générer de nouveaux résultats. Vérifiez la source choisie avant toute synchronisation.")
            ttk.Label(preview,text="Les anciens résultats seront déplacés dans la sauvegarde. Vérifiez que ces dossiers ne sont pas synchronisés. Fermez Excel et les autres accès à la base. Les sauvegardes contiennent des données personnelles.",
                      wraplength=640).pack(padx=12,pady=8)
            ttk.Button(preview,text="Annuler",command=cancel).pack(side='left',padx=14,pady=12)
            ttk.Button(preview,text="Sauvegarder et confirmer",style='Action.TButton',command=confirm).pack(side='right',padx=14,pady=12)
        except Exception as exc:
            messagebox.showerror("Gestion",str(exc),parent=win)
    recent=[v for v in recent_studies() if study_key(v)!=study_key(s)]
    if recent:
        def reopen():
            if choices.current()<0:
                return
            target=recent[choices.current()]
            save_settings(s)
            for k in default_settings():
                app.v[k].set(target.get(k,''))
            save_settings(app._settings())
            finish("Étude ouverte · "+study_key(target)+"\nVérifiez la source puis lancez l’analyse.")
        row=ttk.Frame(win)
        row.grid(sticky='ew',padx=18,pady=6)
        choices=ttk.Combobox(row,state='readonly',width=58,values=[
            (Path(study_key(v)).parent.parent.name if Path(study_key(v)).parent.name=='etude'
             else Path(study_key(v)).stem)+' · '+study_key(v) for v in recent])
        choices.current(0)
        choices.pack(side='left',fill='x',expand=True)
        ttk.Button(row,text='Rouvrir',command=reopen).pack(side='right')
    ttk.Button(win,text="Nouvelle étude",style="Action.TButton",command=create).grid(sticky='ew',padx=18,pady=10)
    note("Base sélectionnée · "+s['base'])
    try:
        active,excluded=roster(database(s))
    except Exception as exc:
        active,excluded=[],[]
        note(str(exc))
    note(f"{len(active)} participant(s) · {len(excluded)} exclu(s). Le retrait concerne uniquement cette base. Les ZIP, les CWA, la fiche et les comparaisons indépendantes restent disponibles.")
    for title,items,action in [('Retirer de la base',active,'remove'),('Autoriser le réimport',excluded,'restore')]:
        row=ttk.Frame(win)
        row.grid(sticky='ew',padx=18,pady=4)
        combo=ttk.Combobox(row,values=items,state='readonly',width=30)
        combo.pack(side='left')
        ttk.Button(row,text=title,state='normal' if items else 'disabled',
                   command=lambda a=action,c=combo:act(a,c.get())).pack(side='right')
    ttk.Separator(win).grid(sticky='ew',padx=18,pady=10)
    note("Vider les données locales · sauvegarde préalable sur le même disque. Aucune commande de suppression envoyée à Nextcloud ou au téléphone. Utilisez des dossiers locaux hors synchronisation pour éviter de propager les déplacements. Les archives encore en ligne peuvent revenir au prochain import.")
    ttk.Button(win,text="Vider la base et son cache",command=lambda:act('clear')).grid(sticky='ew',padx=18,pady=5)
    note("Résultats et comparaisons · "+s['resultats'])
    ttk.Button(win,text="Vider les résultats et comparaisons",command=lambda:act('results')).grid(sticky='ew',padx=18,pady=5)
    ttk.Button(win,text="Fermer",command=win.destroy).grid(pady=10)
