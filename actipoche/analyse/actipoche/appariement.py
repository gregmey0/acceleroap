"""Comparaison téléphone et ceinture en heure civile, après correction de l'horloge."""
from __future__ import annotations
from datetime import datetime
import json
import re
from pathlib import Path
import numpy as np
import pandas as pd
from .analyse import run_analysis
from .lecture import read_export, merge_exports, peek_export, find_exports
from .resumes import summarize_day, hourly_profile
from .config import load_config
from .cwa import read_cwa
from .gt3x import read_gt3x

SIDES = ['telephone','ceinture']
LABELS = {'pas_total':'Pas', 'enmo_moyen_mg':'ENMO (mg)', 'mad_moyen_mg':'MAD (mg)',
          'pas_par_heure_port':'Pas par heure', 'nb_interruptions_sedentarite':'Interruptions de faible activité',
          'plus_longue_periode_sed_min':'Plus longue faible activité (min)'}
for k,n in zip(['sedentaire','leger','modere','vigoureux','mvpa'],
               ['Faible activité','Légère','Modérée','Élevée','Modérée + élevée']):
    LABELS['temps_'+k+'_min'] = n+' (min)'
    LABELS['pct_'+k] = n+' (%)'


def inventory(folder, *, files=None):
    phones={}
    for path in (find_exports(folder) if files is None else files):
        if path.suffix.lower()=='.cwa':
            continue
        for pid,dates in peek_export(path):
            if not dates:
                continue
            if pid=='inconnu' or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}',pid):
                raise ValueError(f'Code participant absent ou invalide dans {path.name}')
            phones.setdefault(pid,set()).add(path)
    if not phones:
        raise ValueError('Aucun ZIP ActiPoche avec code et journées dans le dossier.')
    if len(set(p.casefold() for p in phones))!=len(phones):
        raise ValueError('Deux codes ne diffèrent que par la casse.')
    return phones


def batches(phones, links, side):
    for pid,(path,offset) in sorted(links.items()):
        if side=='telephone':
            exports=[e for f in sorted(phones[pid]) for e in read_export(f) if e.participant==pid]
            if len({e.meta.get('fuseau') or 'Europe/Paris' for e in exports})>1:
                raise ValueError(f'{pid} · plusieurs fuseaux pour le même téléphone')
            exp=merge_exports(exports)[pid]
        else:
            exp=read_cwa(path,offset) if path.suffix.lower()=='.cwa' else read_gt3x(path,pid,offset)
            exp.meta['participant']=pid
        yield pid,exp


def agreement(df):
    # Chaque ligne représente une personne, après moyenne de ses journées.
    rows=[]
    for k,label in LABELS.items():
        a,b=k+'_telephone',k+'_ceinture'
        x=df[[a,b]].dropna().to_numpy(float) if a in df and b in df else np.empty((0,2))
        n=len(x)
        if not n:
            continue
        d=x[:,0]-x[:,1]
        bias=d.mean()
        sd=d.std(ddof=1) if n>1 else np.nan
        icc=np.nan
        if n>1:
            subjects=2*x.mean(axis=1).var(ddof=1)
            devices=n*x.mean(axis=0).var(ddof=1)
            residual=((x-x.mean(axis=0)-x.mean(axis=1)[:,None]+x.mean())**2).sum()/(n-1)
            denom=subjects+residual+2*(devices-residual)/n
            if denom>1e-12:
                icc=(subjects-residual)/denom
        rows.append(dict(variable=k,indicateur=label,n=n,telephone=x[:,0].mean(),ceinture=x[:,1].mean(),
                         biais=bias,MAE=np.abs(d).mean(),RMSE=np.sqrt(np.mean(d*d)),
                         limite_basse=bias-1.96*sd,limite_haute=bias+1.96*sd,ICC_A1=icc))
    return pd.DataFrame(rows)


def side_summary(r,date,common,cfg):
    m=r.minutes[date].copy()
    m['periode']=common
    row,mm=summarize_day(m,r.short_epochs[date],cfg,False)
    for k in ('sedentaire','leger','modere','vigoureux','mvpa'):
        row['pct_'+k]=100*row['temps_'+k+'_min']/common.sum()
    return row,hourly_profile(mm,cfg)


def paired_day(pid,date,phone,belt,cfg,minimum):
    base=dict(participant=pid,date=date)
    valid=[]
    for side,r in zip(SIDES,[phone,belt]):
        m=r.minutes.get(date)
        count=0 if m is None else int(m.valide.sum())
        base['port_'+side+'_min']=count
        if m is not None:
            # Heures locales en double au passage à l'heure d'hiver : exclure les deux occurrences.
            clock=m.t_local.dt.tz_localize(None)
            mask=m.valide & ~clock.duplicated(keep=False) & (m.n>=0.9*60*cfg['signal']['frequence_hz'])
            valid.append(pd.DatetimeIndex(clock[mask]))
        else:
            valid.append(pd.DatetimeIndex([]))
    times=valid[0].intersection(valid[1]).sort_values()
    n=len(times)
    base.update(commun_min=n,retenu=n>=minimum,
                decision='Retenu' if n>=minimum else 'Port commun trop court' if n else 'Aucune minute commune')
    if not n:
        return base,None,None
    metrics=[]
    minutes=pd.DataFrame({'participant':pid,'minute':times.strftime('%Y-%m-%d %H:%M'),'retenu':n>=minimum})
    hours=[]
    for side,r in zip(SIDES,[phone,belt]):
        m=r.minutes[date]
        mask=m.t_local.dt.tz_localize(None).isin(times).to_numpy()
        if mask.sum()!=n:
            raise ValueError(f'{pid} · heure ambiguë')
        row,h=side_summary(r,date,mask,cfg)
        metrics.append(row)
        hours.append(h.set_index('heure').add_suffix('_'+side))
        for k in ('enmo_mg','mad_mg','pas','classe_enmo','classe_mad','n'):
            minutes[k+'_'+side]=m.loc[mask,k].to_numpy()
    for k in sorted(metrics[0].keys() & metrics[1].keys()):
        a,b=metrics[0][k],metrics[1][k]
        if not isinstance(a,(float,int,np.number)) or isinstance(a,bool) or k.startswith(('duree_','pas_compteur','temps_non_porte','pct_port')):
            continue
        base[k+'_telephone']=a
        base[k+'_ceinture']=b
        base[k+'_ecart']=a-b
    for k in ('enmo_mg','mad_mg','pas'):
        minutes[k+'_ecart']=minutes[k+'_telephone']-minutes[k+'_ceinture']
    h=hours[0].join(hours[1],how='outer').reset_index()
    h.insert(0,'date',date)
    h.insert(0,'participant',pid)
    h['retenu']=n>=minimum
    return base,minutes,h


def daily_view(pid,date,phone,belt,cfg,minimum,row,minute):
    """Deux masques appariés. La détection générale de non-port reste prioritaire."""
    from copy import copy
    m=phone.minutes.get(date)
    alternate=None
    marked=set()
    if m is not None and 'telephone_pose' in m and m.telephone_pose.any():
        proposed=m.telephone_pose & m.has_data & m.periode & ~m.non_port_general
        if proposed.any():
            other=copy(phone)
            clone=m.copy()
            clone['non_port']=clone.non_port_general
            clone['valide']=clone.valide | proposed
            # Le non-port avait remplacé la classe des minutes de pose par -1.
            from .classification import classify_enmo
            thresholds=cfg['seuils_enmo'][cfg['intensite']['jeu_enmo']]
            clone.loc[proposed,'classe_enmo']=classify_enmo(clone.loc[proposed,'enmo_mg'].to_numpy(),thresholds)
            other.minutes={date:clone}
            alt,full,_=paired_day(pid,date,other,belt,cfg,minimum)
            if alt['commun_min']>row['commun_min']:
                minute=full
                alternate={k:v for k,v in alt.items() if k in ('commun_min','port_telephone_min') or
                           any(k==key+'_'+suffix for key in LABELS for suffix in ('telephone','ceinture','ecart'))}
                marked=set(m.loc[proposed,'t_local'].dt.strftime('%Y-%m-%d %H:%M'))
    trace=[]
    if minute is not None:
        clock=pd.to_datetime(minute.minute)
        data=pd.DataFrame({'minute':clock.dt.hour*60+clock.dt.minute,'pose':minute.minute.isin(marked).astype(int)})
        for key in ('enmo_mg','pas','mad_mg','classe_enmo'):
            for side in SIDES:
                data[key+'_'+side]=minute[key+'_'+side]
        trace=json.loads(data.to_json(orient='values',double_precision=9))
    return dict(trace=trace,avec_pose=alternate,pose_min=len(trace)-row['commun_min'])


def compare(results,out,cfg,minimum,links,log=print):
    days,profiles,conf=[],[],[]
    details=[]
    path=out/'minutes_communes.csv'
    first=True
    for pid,(file,offset) in sorted(links.items()):
        p,b=(results[s][pid] for s in SIDES)
        for date in sorted(set(p.minutes)|set(b.minutes)):
            row,minute,h=paired_day(pid,date,p,b,cfg,minimum)
            row.update(correction_ceinture_s=offset,capteur=b.meta['source_capteur'])
            days.append(row)
            details.append(daily_view(pid,date,p,b,cfg,minimum,row,minute))
            if minute is None:
                continue
            profiles.append(h)
            minute.to_csv(path,mode='w' if first else 'a',header=first,index=False)
            first=False
            mat=np.zeros((4,4),int)
            np.add.at(mat,(minute.classe_enmo_ceinture.astype(int),minute.classe_enmo_telephone.astype(int)),1)
            conf.extend([dict(participant=pid,date=date,ceinture=i,telephone=j,minutes=int(mat[i,j]))
                         for i in range(4) for j in range(4)])
        log(f"{pid} · {sum(d['commun_min'] for d in days if d['participant']==pid)} min communes avant seuil")
    daily=pd.DataFrame(days)
    ok=daily.loc[daily.retenu]
    variables=[k for k in daily if k.endswith(('_telephone','_ceinture','_ecart')) or k=='commun_min']
    people=ok.groupby('participant')[variables].mean()
    people.insert(0,'jours',ok.groupby('participant').size())
    people=people.reset_index()
    stats=agreement(people)
    all_conf = conf
    accepted = set(zip(ok.participant,ok.date))
    conf = [r for r in conf if (r['participant'],r['date']) in accepted]
    tables={'accord':stats,'participants':people,'jours':daily,
            'horaires':pd.concat(profiles,ignore_index=True) if profiles else pd.DataFrame(),
            'confusion':pd.DataFrame(conf),'appariement':pd.DataFrame([
                dict(participant=k,fichier=v[0].name,correction_ceinture_s=v[1],minimum_commun_min=minimum)
                for k,v in sorted(links.items())])}
    interruptions = []
    for pid, result in results['ceinture'].items():
        meta = result.meta
        for start, stop in meta.get('interruptions_cwa', []):
            interruptions.append(dict(participant=pid,
                debut=pd.Timestamp(round(start), unit='ms').isoformat(timespec='milliseconds'),
                fin=pd.Timestamp(round(stop), unit='ms').isoformat(timespec='milliseconds'),
                duree_s=round((stop-start)/1000, 3), total_fichier_s=meta['interruption_s'],
                pct_fichier=meta['interruption_pct']))
    if interruptions:
        tables['interruptions_cwa'] = pd.DataFrame(interruptions)
    with pd.ExcelWriter(out/'comparaison.xlsx',engine='openpyxl') as writer:
        for name,df in tables.items():
            df.to_csv(out/(name+'.csv'),index=False)
            df.to_excel(writer,sheet_name=name,index=False)
            ws=writer.sheets[name]
            ws.freeze_panes='B2'
            ws.auto_filter.ref=ws.dimensions
            for cell in ws[1]:
                ws.column_dimensions[cell.column_letter].width=min(45,max(14,len(str(cell.value))+4))
            if name=='appariement':
                for cell in ws['B']:
                    cell.data_type='s'
    tables['all_conf'] = pd.DataFrame(all_conf)
    tables['daily_details'] = details
    return tables


def run_pairs(phones,links,dest,minimum,config='',participants='',log=print):
    if not links or not set(links)<=set(phones) or not 1<=minimum<=1440:
        raise ValueError('Vérifier les correspondances et la durée commune.')
    if len({f.resolve() for f,_ in links.values()})!=len(links):
        raise ValueError('Un fichier ceinture ne peut être utilisé pour deux personnes.')
    cfg=load_config(config or None)
    if participants:
        cfg['sorties']['fichier_participants']=participants
    if cfg['epoques']['classification_s']!=60:
        raise ValueError('La comparaison nécessite des époques de classification de 60 s.')
    root=Path(dest)/datetime.now().strftime('Comparaison_%Y%m%d_%H%M%S_%f')
    root.mkdir(parents=True)
    results={}
    for side in SIDES:
        log('Analyse · '+side)
        job=run_analysis(root,root/side,cfg,log,batches=batches(phones,links,side))
        results[side]={r.participant:r for r in job['resultats']}
    tables=compare(results,root,cfg,minimum,links,log)
    from .duo_vue import dashboard
    dashboard(root,tables,minimum,cfg)
    return dict(explorateur=root/'comparaison.html',excel=root/'comparaison.xlsx',dossier=root,
                rapports=root/'telephone'/'rapports'/'index.html',paired=True)



class SelectedBlocks:
    """Tranches disjointes du même index AX, bornes en heure civile du capteur."""
    def __init__(self, source, minutes):
        self.source = source
        starts = np.unique(minutes)
        groups = np.split(starts, np.flatnonzero(np.diff(starts) != 1) + 1)
        self.ranges = [(source.start + int(g[0])*60000, source.start + (int(g[-1])+1)*60000)
                       for g in groups if len(g)]

    def read(self):
        from copy import copy
        times, axes = [], []
        for start, end in self.ranges:
            part = copy(self.source)
            part.start, part.end = start, end
            t, xyz = part.read()
            times.append(t)
            axes.append(xyz)
        return np.concatenate(times), np.concatenate(axes)


def restrict_cwa(belt, phone, log):
    total = len(belt.days)
    for date, day in list(belt.days.items()):
        frame = phone.minutes.get(date)
        if frame is not None:
            local = frame.t_local.dt.tz_localize(None)
            clock = local[frame.has_data & frame.periode & ~local.duplicated(keep=False)]
            if len(clock):
                selected = SelectedBlocks(day.raw[0], (clock.dt.hour*60 + clock.dt.minute).to_numpy())
                day.raw = [selected]
                log(f"{date} · {len(selected.ranges)} plage(s) · {len(clock)} min à lire")
                continue
        del belt.days[date]
    log(f"Ceinture · {len(belt.days)} jour(s) à décoder sur {total}")


def run_focus(phones, pid, path, offset, dest, minimum, config='', log=print):
    from .analyse import analyse_participant
    cfg = load_config(config or None)
    if cfg['epoques']['classification_s'] != 60 or not 1 <= minimum <= 1440:
        raise ValueError("Époques de 60 s et minimum commun entre 1 et 1 440 min requis.")
    links = {pid: (Path(path), offset)}
    log(f"{pid} · lecture des archives téléphone")
    phone = analyse_participant(next(batches(phones, links, 'telephone'))[1], cfg, log, keep_short=True)
    if not phone.minutes:
        raise ValueError("Aucune journée exploitable dans les archives du téléphone.")
    log("Indexation du CWA et recherche des horaires du téléphone…")
    raw = read_cwa(path, offset)
    raw.meta['participant'] = pid
    span = f"{min(raw.days)} au {max(raw.days)}"
    restrict_cwa(raw, phone, log)
    belt = analyse_participant(raw, cfg, log, keep_short=True)
    if not belt.minutes:
        raise ValueError(f"Aucun chevauchement exploitable. CWA du {span}, téléphone du {min(phone.minutes)} au {max(phone.minutes)}. Vérifiez la date et la correction horaire.")
    root = Path(dest)/datetime.now().strftime('Comparaison_%Y%m%d_%H%M%S_%f')
    root.mkdir(parents=True)
    tables = compare({'telephone': {pid: phone}, 'ceinture': {pid: belt}}, root, cfg, minimum, links, log)
    tables['focus_mode'] = True
    from .duo_vue import dashboard
    dashboard(root, tables, minimum, cfg)
    return dict(explorateur=root/'comparaison.html', excel=root/'comparaison.xlsx',
                dossier=root, paired=True, focus_mode=True)
