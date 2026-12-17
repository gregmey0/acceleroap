"""Assistant d'appariement local, séparé du dépôt d'étude."""
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from .appariement import inventory, run_pairs


def pairing(app):
    s=app._settings()
    win=tk.Toplevel(app.root)
    win.title("ActiPoche Lab · Téléphone et ceinture")
    win.geometry("850x600")
    win.minsize(680,500)
    win.transient(app.root)
    win.grab_set()
    win.columnconfigure(1,weight=1)
    win.rowconfigure(6,weight=1)
    head=tk.Label(win,text="Comparer les deux appareils",anchor='w',bg='#161B42',fg='#58F3CE',
                  font=('Segoe UI',15,'bold'),padx=18,pady=10)
    head.grid(row=0,column=0,columnspan=3,sticky='ew')
    values=[tk.StringVar(value=v) for v in (s.get('dossier',''),'',s.get('resultats',''))]
    phones={}
    choices={}
    offsets={}
    files={}
    current=[]
    def select(i):
        d=filedialog.askdirectory(parent=win,title='Choisir le dossier',mustexist=True)
        if d:
            values[i].set(d)
    for i,label in enumerate(['ZIP téléphone','Ceintures CWA / GT3X','Destination']):
        ttk.Label(win,text=label).grid(row=i+1,column=0,padx=10,sticky='w')
        ttk.Entry(win,textvariable=values[i]).grid(row=i+1,column=1,sticky='ew',pady=4)
        ttk.Button(win,text='Parcourir…',command=lambda i=i:select(i)).grid(row=i+1,column=2,padx=10)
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
        if not all(v.get().strip() and Path(v.get().strip()).is_dir() for v in values[:2]):
            raise ValueError('Choisissez les deux dossiers contenant les mesures.')
        return [Path(v.get().strip()).resolve() for v in values[:2]]
    def scan():
        try:
            current.clear()
            p,b=folders()
            found=inventory(p)
            belts={str(f.relative_to(b)):f for f in sorted(b.rglob('*')) if f.is_file() and f.suffix.lower() in ('.cwa','.gt3x')}
            if not belts:
                raise ValueError('Aucun fichier .cwa ou .gt3x dans le dossier ceinture.')
            phones.clear()
            phones.update(found)
            files.clear()
            files.update(belts)
            choices.clear()
            offsets.clear()
            for widget in rows.winfo_children():
                widget.destroy()
            for col,title in enumerate(['Code / ZIP','Fichier de ceinture','Ajouter (s)']):
                ttk.Label(rows,text=title).grid(row=0,column=col,sticky='w',padx=8)
            for i,code in enumerate(sorted(phones),1):
                matches=[k for k,f in files.items() if f.stem.casefold()==code.casefold()]
                choices[code]=tk.StringVar(value=matches[0] if len(matches)==1 else '')
                offsets[code]=tk.StringVar(value='0')
                ttk.Label(rows,text=f'{code}  ·  {len(phones[code])}').grid(row=i,column=0,padx=8,sticky='w')
                ttk.Combobox(rows,textvariable=choices[code],values=['',*files],state='readonly').grid(row=i,column=1,padx=6,pady=3,sticky='ew')
                ttk.Entry(rows,textvariable=offsets[code],width=9).grid(row=i,column=2,padx=8)
            label.set(f'{len(phones)} codes · {len(files)} ceintures. Vérifiez les correspondances. Une case vide exclut ce code.')
            current.extend([p,b])
        except Exception as e:
            messagebox.showerror('Lecture des dossiers',str(e),parent=win)
    ttk.Button(bar,text='1   Détecter les fichiers',command=scan).pack(side='left')
    ttk.Label(bar,text='Minutes communes minimum par jour').pack(side='left',padx=10)
    ttk.Entry(bar,width=6,textvariable=minimum).pack(side='left')
    ttk.Label(win,text="Alignez la ceinture sur l’heure locale du téléphone. Ajoutez 60 si elle retarde d’une minute. "
              "Contrôlez aussi le fuseau des GT3X. Les réglages du protocole et la fiche des participants sont repris de la fenêtre principale.",
              wraplength=650).grid(row=7,column=0,columnspan=3,padx=12,pady=5,sticky='w')
    def start():
        try:
            if current!=folders():
                raise ValueError('Cliquez sur Détecter les fichiers.')
            if not values[2].get().strip():
                raise ValueError('Choisissez le dossier de destination.')
            links={p:(files[v.get()],int(offsets[p].get())) for p,v in choices.items() if v.get()}
            n=int(minimum.get())
            if not links or not 1<=n<=1440 or any(abs(v[1])>86400 for v in links.values()):
                raise ValueError('Sélectionnez les paires et vérifiez les durées et corrections en secondes.')
            used={v[0].resolve() for v in links.values()}
            if len(used)!=len(links):
                raise ValueError('Une ceinture a été affectée à plusieurs participants.')
            if not messagebox.askokcancel('Vérifier les paires',f'{len(links)} paire(s) · {len(phones)-len(links)} code(s) exclu(s) · {len(files)-len(used)} ceinture(s) inutilisée(s).\nSeuil de {n} minutes communes. Les horloges ont-elles été vérifiées ?',parent=win):
                return
            dest=values[2].get().strip()
            win.destroy()
            app._start(run_pairs,phones,links,dest,n,s.get('config'),s.get('participants'))
        except Exception as e:
            messagebox.showerror('Appariement',str(e),parent=win)
    ttk.Button(win,text='2   Lancer la comparaison',style='Action.TButton',command=start).grid(row=8,column=0,columnspan=3,sticky='ew',padx=10,pady=8)
