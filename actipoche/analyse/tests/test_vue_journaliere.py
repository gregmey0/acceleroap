from types import SimpleNamespace
import pandas as pd
from actipoche.appariement import daily_view, paired_day
from actipoche.config import load_config


def test_retrait_synchrone():
    cfg=load_config()
    date='2026-03-10'
    def series():
        m=pd.DataFrame(dict(t_local=pd.date_range(date,periods=4,freq='min',tz='Europe/Paris'),
                            n=1800,has_data=True,non_port=False,non_port_general=False,
                            periode=True,valide=True,telephone_pose=False,
                            enmo_mg=10.,mad_mg=8.,pas=[1,2,3,4],pas_compteur=float('nan'),
                            incl_deg=0.,classe_enmo=0,classe_mad=0))
        return SimpleNamespace(minutes={date:m},short_epochs={date:pd.DataFrame(
            dict(n=[150]*48,enmo_mg=[10.]*48))})
    phone,belt=series(),series()
    m=phone.minutes[date]
    m.loc[[1,2],'telephone_pose']=True
    m.loc[[1,2],'non_port']=True
    m.loc[[1,2],'valide']=False
    m.loc[[1,2],'classe_enmo']=-1
    m.loc[2,'non_port_general']=True
    belt.minutes[date].loc[3,'n']=100
    row,minute,_=paired_day('A',date,phone,belt,cfg,2)
    view=daily_view('A',date,phone,belt,cfg,2,row,minute)
    assert row['commun_min']==1 and not row['retenu']
    assert [r[:2] for r in view['trace']]==[[0,0],[1,1]]
    assert view['trace'][1][8]==0 and m.classe_enmo.iloc[1]==-1
    assert view['pose_min']==1
    for side in ['telephone','ceinture']:
        assert row['pas_total_'+side]==1
        assert view['avec_pose']['pas_total_'+side]==3
    assert not m.valide.iloc[1]
