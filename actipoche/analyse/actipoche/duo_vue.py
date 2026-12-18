from pathlib import Path
import json


def dashboard(root,tables,minimum,cfg):
    payload={k:json.loads(tables[k].to_json(orient='records',force_ascii=False))
             for k in ('accord','participants','jours','confusion')}
    from .appariement import LABELS
    payload['labels']=LABELS
    payload['confusion']=json.loads(tables.get('all_conf',tables['confusion']).to_json(orient='records'))
    payload.update(minimum=minimum,seuils=cfg['seuils_enmo'][cfg['intensite']['jeu_enmo']])
    template=(Path(__file__).with_name('static')/'comparaison.html').read_text(encoding='utf8')
    (root/'comparaison.html').write_text(template.replace('/*DATA*/null',json.dumps(payload,ensure_ascii=False,allow_nan=False).replace('<','\\u003c')),encoding='utf8')

