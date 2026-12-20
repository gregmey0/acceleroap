from pathlib import Path
import json
import math


def workbook_template(labels):
    """Classeur sans mesures. Le navigateur remplit les lignes sélectionnées."""
    from io import BytesIO
    from zipfile import ZipFile
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    book=Workbook()
    groups=[('Synthèse',['pas_total','enmo_moyen_mg','temps_mvpa_min','pct_mvpa']),
            ('Intensités',[k for k in labels if k.startswith(('temps_', 'pct_'))]),
            ('Autres mesures',[k for k in labels if not k.startswith(('temps_', 'pct_'))])]
    for i,(name,keys) in enumerate(groups):
        sheet=book.active if not i else book.create_sheet()
        sheet.title=name
        sheet.freeze_panes='C3'
        sheet.sheet_view.showGridLines=False
        sheet.row_dimensions[1].height=30
        sheet.row_dimensions[2].height=32
        cols=['Sujet','Date','Min communes','Pose détectée¹ (min)','Pose exclue','Seuil (min)','Décision']
        sheet.append(['Sélection']+[None]*6+[v for k in keys for v in (labels[k],None,None)])
        sheet.append(cols+['Téléphone','Ceinture','Écart']*len(keys))
        sheet.merge_cells('A1:G1')
        for j in range(len(keys)):
            sheet.merge_cells(start_row=1,end_row=1,start_column=8+3*j,end_column=10+3*j)
        for j,col in enumerate(sheet[2],1):
            sheet.column_dimensions[get_column_letter(j)].width=28 if j==7 else 17
            for cell,color in ((sheet.cell(1,j),'19274B'),(col,'374766' if j<=7 else ('087768','5348B9','44546B')[(j-8)%3])):
                cell.fill=PatternFill('solid',fgColor=color)
                cell.font=Font(name='Calibri',size=11,bold=True,color='FFFFFF')
                cell.alignment=Alignment(horizontal='center',vertical='center',wrap_text=True)
        sheet.auto_filter.ref=f'A2:{get_column_letter(sheet.max_column)}2'
    guide=book.create_sheet('Lecture')
    guide.column_dimensions['A'].width=115
    for line in ['ActiPoche Lab · Comparaison quotidienne', 'Une ligne par sujet et par date. Les deux appareils sont comparés sur les mêmes minutes.',
                 '¹ Seules les poses détectées sur des minutes comparables avant ce filtre sont dénombrées.',
                 'Pose exclue = Oui : les minutes de pose sont écartées des deux séries. Le non-port général reste exclu.',
                 'Écart = téléphone moins ceinture. Pour les pourcentages, la différence est exprimée en points.',
                 'Une cellule vide signale une mesure indisponible. Les durées et pourcentages utilisent le temps commun.',
                 'Le seuil est appliqué après filtrage. Vérifiez la colonne Décision avant toute analyse.']:
        guide.append([line])
    buf=BytesIO()
    book.save(buf)
    with ZipFile(buf) as z:
        return dict(parts={k:z.read(k).decode('utf8') for k in z.namelist()},groups=[ks for _,ks in groups])


def dashboard(root,tables,minimum,cfg):
    payload={k:json.loads(tables[k].to_json(orient='records',force_ascii=False))
             for k in ('accord','participants','jours','confusion')}
    from .appariement import LABELS
    payload['focus_mode'] = tables.get('focus_mode', False)
    payload['labels']=LABELS
    payload['workbook']=workbook_template(LABELS)
    payload['confusion']=json.loads(tables.get('all_conf',tables['confusion']).to_json(orient='records'))
    for row,detail in zip(payload['jours'],tables.get('daily_details',[])):
        row.update(detail)
        if row.get('avec_pose'):
            row['avec_pose']={k:float(v) if math.isfinite(v) else None for k,v in row['avec_pose'].items()}
    payload['pose_duration']=cfg.get('non_port',{}).get('pose_duree_min',10)
    payload['pose_enabled']=cfg.get('non_port',{}).get('regle_telephone_pose',True)
    payload.update(minimum=minimum,seuils=cfg['seuils_enmo'][cfg['intensite']['jeu_enmo']])
    template=(Path(__file__).with_name('static')/'comparaison.html').read_text(encoding='utf8')
    if 'interruptions_cwa' in tables:
        from html import escape
        quality = ['<section><h2>Interruptions de la ceinture</h2>',
                   '<p>Bilan du CWA entier, y compris hors séances du téléphone. Les minutes touchées sont exclues des deux séries. Aucune valeur ajoutée.</p>']
        for pid, group in tables['interruptions_cwa'].groupby('participant'):
            first = group.iloc[0]
            quality.append(f"<details><summary>{escape(str(pid))} · {len(group)} interruption(s) · "
                           f"{first.total_fichier_s:.2f} s ({first.pct_fichier:.3f} % du fichier) · Voir les horaires</summary>")
            for gap in group.itertuples():
                quality.append(f"<p>{gap.debut.replace('T',' ')} → {gap.fin.replace('T',' ')} · {gap.duree_s:.2f} s</p>")
            quality.append('</details>')
        template = template.replace('<main>', '<main>'+''.join(quality)+'</section>', 1)
    (root/'comparaison.html').write_text(template.replace('/*DATA*/null',json.dumps(payload,ensure_ascii=False,allow_nan=False).replace('<','\\u003c')),encoding='utf8')

