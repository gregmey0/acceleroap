from pathlib import Path
import sys
import pandas as pd
import numpy as np
import json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from acceleroap.modeles import classify, mixed, FEATURES, KEY, predict
from acceleroap.bilans import reports, figure


def example():
    days, info, minutes = [], [], []
    for i in range(12):
        pid = f"TST{i:03d}"
        g = i // 6
        info.append([pid,"APA" if g else "Témoin","2026-01-01"])
        for j in range(4):
            day = f"2026-01-{1+7*j:02d}"
            y = 55 + i%6 + j*(1-2*g) + (i%2-.5)*[2,-1,1,-2][j]
            days.append([pid,day,True,480,y,y*4.8,4000,20])
            for t in range(4):
                moving = t % 2
                minutes.append([pid,day+f" 10:0{t}",True,3+i*.1+moving*130,2+moving*80,
                                moving*100,70-moving*55,"marche" if moving else "assis"])
    d = pd.DataFrame(days,columns=["participant","date","jour_valide","duree_port_min","pct_sedentaire",
                                     "temps_sedentaire_min","pas_total","temps_mvpa_min"])
    f = pd.DataFrame(info,columns=["participant","groupe","date_inclusion"])
    m = pd.DataFrame(minutes,columns=KEY+["has_data"]+FEATURES+["observation"])
    return d,f,m


def test_modeles(tmp_path):
    d,f,m = example()
    a = m[m.participant != "TST011"][KEY+["observation"]]
    classify(m,a,tmp_path)
    pred = pd.read_csv(tmp_path/"predictions.csv", sep=";")
    assert pred.prediction.tolist() == m.observation.tolist()
    assert pred["mode"].nunique()==2
    model=json.loads((tmp_path/"modele.json").read_text(encoding="utf-8"))
    assert predict(model,m[FEATURES].to_numpy()).tolist()==m.observation.tolist()
    msg,w,_ = mixed(d,f,"pct_sedentaire","Témoin",1,4,1,tmp_path)
    effects = pd.read_csv(tmp_path/"effets.csv",sep=";",decimal=",")
    assert abs(effects.estimation.iloc[-1]+6) < 1e-6
    assert len(w)==48
    assert "12 personnes" in msg
    d.loc[0,"jour_valide"]=False
    _,w,_=mixed(d,f,"pct_sedentaire","Témoin",1,4,1,tmp_path)
    assert len(w)==47
    reports(d,tmp_path,True)
    assert len(list(tmp_path.glob("bilan-*.html")))==12
    assert "SIMULÉES" in (tmp_path/"index.html").read_text(encoding="utf-8")


def test_figures(tmp_path):
    d,f,m=example()
    _,w,_=mixed(d,f,"pct_sedentaire","Témoin",1,4,1,tmp_path)
    for frame,grouped in [(d,False),(w,True)]:
        figure(frame,"pct_sedentaire",tmp_path,grouped)
        for ext in ["pdf","svg","png"]:
            assert (tmp_path/("figure."+ext)).stat().st_size>1000


def test_gardes(tmp_path):
    import pytest
    d,f,m=example()
    with pytest.raises(ValueError):
        classify(m,m.iloc[:16],tmp_path)
    with pytest.raises(ValueError):
        mixed(d,f,"pct_sedentaire","Témoin",1,4,3,tmp_path)
    with pytest.raises(ValueError):
        classify(m,pd.concat([m,m]),tmp_path)
