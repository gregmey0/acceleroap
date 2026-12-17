"""Bilans individuels imprimables et illustrations scientifiques hors ligne."""
from __future__ import annotations

from html import escape
import hashlib
from pathlib import Path
import math
import pandas as pd
import numpy as np
from .modeles import METRICS, csv

BRAND = '<svg width="48" height="48" aria-hidden="true" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100"><rect width="100" height="100" rx="23" fill="#161B42"/><path fill="#FFF9F1" d="M44 31 Q48 17 56 26 L77.5 69 C81 77 70 82 66.8 75 L49 39 Z"/><path fill="#31F2C2" d="M20.5 69 L42 27 Q47.7 18.3 56 25.7 L30.7 75 C27 82 16 77.8 20.5 69 Z"/><path fill="#31F2C2" d="M38 61 L72 43.7 C80 39.5 81 46.5 75 48.6 Z"/><path fill="#FF830F" d="M63 26.5 A7.35 7.35 0 1 0 77.7 26.5 A7.35 7.35 0 1 0 63 26.5 Z"/></svg>'
STYLE = """<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<style>
body{background:#edf3f4;color:#163448;font:16px/1.5 system-ui;margin:0}
main{max-width:820px;margin:2em auto;background:white;padding:5%}
h1{font-size:30px;margin:10px 0}h2{font-size:19px;margin-top:24px}
strong{color:#00685d}small{color:#426071}b{font-size:23px}
a{display:block;color:#07695e;padding:10px;border-bottom:1px solid #d5e0e0}
.cards{display:flex;flex-wrap:wrap;gap:12px}.cards div{flex:1;background:#e6f5f2;padding:16px;border-radius:12px}
button{float:right;padding:10px 14px;background:#133848;color:white;border:0;border-radius:6px}
.row{display:grid;grid-template-columns:104px 1fr 100px;align-items:center;margin:8px 0;gap:8px;break-inside:avoid}
.bar{background:#edf3f5;border-radius:5px;height:12px}.bar i{display:block;height:100%;background:#08786f;border-radius:5px}
aside{background:#f2f6fa;padding:14px;border-left:4px solid #315779}
@media print{body{background:white;font-size:12px;print-color-adjust:exact}main{margin:0;padding:0}button{display:none}h2{break-after:avoid}}
body{background:#f4f5fb;color:#161b42;font-family:"Segoe UI",system-ui,sans-serif}
main{border-radius:24px;padding:32px;box-shadow:0 10px 40px #161b4208}
main>header{display:flex;align-items:center;gap:12px;background:#161b42;border-radius:16px;padding:12px 18px;margin-bottom:24px;flex-wrap:wrap}
main>header strong{color:#31f2c2;letter-spacing:1.2px;font-size:13px}
main>header button{margin-left:auto;background:#31f2c2;color:#161b42;font-weight:bold;border-radius:9px;cursor:pointer}
h1{letter-spacing:-.8px}h2{display:flex;align-items:center;gap:10px;line-height:1.25}
h2:before{content:"";width:9px;height:9px;flex:none;border-radius:50%;background:#ff830f}
.cards div{display:flex;flex-direction:column;justify-content:center;min-width:135px;border-radius:16px;background:#e9ecfa;padding:18px}
.cards div:first-child{background:#161b42;color:#fff}.cards div:first-child b{color:#31f2c2}
.cards div:last-child{background:#def8f0}.cards b{font-size:27px;font-variant-numeric:tabular-nums}.cards br{display:none}
aside{border-left-color:#ff830f;border-radius:0 12px 12px 0;background:#fff3e5}
a:hover{background:#e8faf6}a{text-decoration:none}
@media(max-width:600px){main{margin:0;padding:16px}.cards div{min-width:110px}.row{grid-template-columns:90px 1fr 66px}main>header button{margin:0}h1{font-size:25px}}
@media print{main{box-shadow:none;padding:0;border-radius:0;margin:0}main>header{padding:4px 12px;margin:0 0 12px}.cards div{padding:12px}h2{margin-top:15px}.row{margin:4px 0}}
</style>"""


def valid(d):
    return d.jour_valide.astype(str).str.lower().isin(["1","true","1.0"]) & (d.duree_port_min > 0)


def duration(x):
    if not np.isfinite(x):
        return "—"
    h,m = divmod(round(x),60)
    return f"{h} h {m:02d}" if h else f"{m} min"


def reports(days, folder, demo=False):
    folder = Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    links = []
    badge = "DÉMONSTRATION · DONNÉES SIMULÉES" if demo else "ACTIPOCHE LAB · APA-S"
    for pid,d in days.groupby("participant"):
        d = d.sort_values("date")
        code = escape(str(pid))
        name = "bilan-" + hashlib.sha256(str(pid).encode()).hexdigest()[:20] + ".html"
        v = d[valid(d)]
        page = [f'<!doctype html><html lang="fr"><title>Bilan {code}</title>{STYLE}<main>',
                f'<header>{BRAND}<strong>{badge}</strong><button onclick="print()">Imprimer / PDF</button></header>',
                f'<h1>Mon activité au quotidien</h1>Code {code} · Du {escape(str(d.date.min()))} au {escape(str(d.date.max()))}',
                f'<p><b>{len(v)} sur {len(d)}</b> journées enregistrées retenues pour les moyennes.</p>']
        if not v.empty:
            page.append('<h2>En moyenne, par journée retenue</h2><section class="cards">')
            for label,key in [("Téléphone porté","duree_port_min"),("Pas détectés","pas_total"),
                              ("Activité modérée à vigoureuse","temps_mvpa_min")]:
                x = pd.to_numeric(v[key],errors="coerce").mean()
                text = (f"{x:,.0f}".replace(","," ") if pd.notna(x) else "—") if key=="pas_total" else duration(x)
                page.append(f'<div><b>{text}</b><br>{label}</div>')
            page.append('</section>')
            sed = v.temps_sedentaire_min.sum(min_count=1)
            port = v.loc[v.temps_sedentaire_min.notna(),"duree_port_min"].sum()
            if port and pd.notna(sed):
                page.append(f"<p>Le téléphone a détecté peu de mouvement pendant <strong>{100*sed/port:.0f} %</strong> du temps de port analysable. Cela peut aussi correspondre à une activité debout.</p>")
            best = v.dropna(subset=["temps_mvpa_min"])
            if not best.empty and best.temps_mvpa_min.max()>0:
                day = best.loc[best.temps_mvpa_min.idxmax()]
                page.append(f'<aside>Le {escape(str(day.date))}, le téléphone a relevé {duration(day.temps_mvpa_min)} d’activité modérée à vigoureuse pour {duration(day.duree_port_min)} de port. Quelles activités avez-vous faites ce jour-là ?</aside>')
        else:
            page.append("<p>La durée ou la qualité des mesures ne permet pas de calculer une moyenne. Vérifiez le port et les réglages avec votre enseignant en APA.</p>")
        page.append("<h2>Durée de port estimée</h2><small>La barre complète correspond à 24 heures. Les jours marqués * sont exclus des moyennes.</small>")
        for (_,r),ok in zip(d.iterrows(),valid(d)):
            width = min(100,max(0,r.duree_port_min/14.4))
            page.append(f'<div class="row"><small>{escape(str(r.date))}</small><div class="bar"><i style="width:{width:.2f}%;background:{"#08786f" if ok else "#85959d"}"></i></div><small>{duration(r.duree_port_min)}{"" if ok else " *"}</small></div>')
        page.append("<h2>À discuter lors de ma prochaine séance</h2><p>Quels moments de la journée sont les plus faciles pour bouger ? Quand le téléphone est-il resté posé ?</p><small>Ces estimations dépendent du port et de la position du téléphone. Une période sans mesure ne signifie pas une absence d’activité. Bilan à interpréter avec le professionnel APA. Aucun diagnostic médical.</small></main></html>")
        (folder/name).write_text("".join(page),encoding="utf-8")
        links.append(f'<a href="{name}">{code} · {len(v)} / {len(d)} jours retenus</a>')
    (folder/"index.html").write_text(f'<!doctype html><html lang="fr"><title>Bilans APA-S</title>{STYLE}<main><header>{BRAND}<strong>{badge}</strong></header><h1>Bilans individuels</h1>Ouvrir un bilan pour l’imprimer ou le conserver en PDF. Partager uniquement le document individuel après vérification.'+"".join(links)+"</main></html>",encoding="utf-8")


def figure(data, metric, folder, grouped=False):
    from matplotlib.backends import backend_svg, backend_pdf, backend_agg  # PyInstaller
    from matplotlib.figure import Figure
    from matplotlib import rc_context
    from scipy.stats import t
    with rc_context({"svg.fonttype":"none","pdf.fonttype":42,"font.size":9,"text.parse_math":False}):
        f = Figure(figsize=(7.1,4.2),layout="constrained")
        ax = f.subplots()
        ax.spines[["top","right"]].set_visible(False)
        ax.set_axisbelow(True)
        ax.grid(axis="y",color="#dce4e7",linewidth=.65)
        ax.set_ylabel(METRICS[metric])
        if grouped:
            rows = []
            for (name,d),color,marker,ls in zip(data.groupby("groupe"),["#00695f","#a84318"],["o","s"],["-","--"]):
                a = d.groupby("semaine")[metric].agg(["mean","std","count"])
                ci = a["std"]/np.sqrt(a["count"])*t.ppf(.975,a["count"]-1)
                a["demi_IC95"] = ci
                a["groupe"] = name
                rows.append(a.reset_index())
                ax.errorbar(a.index,a["mean"],yerr=ci.fillna(0),label=str(name),marker=marker,
                            color=color,linestyle=ls,capsize=3)
                for week,val in a.iterrows():
                    if val["count"]==1:
                        ax.annotate("n=1",(week,val["mean"]),xytext=(5,4),textcoords="offset points")
            ax.set_xlabel("Semaine depuis l’inclusion")
            ax.set_xticks(sorted(data.semaine.unique()))
            ax.legend(frameon=False)
            csv(pd.concat(rows),folder/"source_figure.csv")
            caption = "Moyennes observées par groupe et semaine, IC 95 % de Student entre participants (aucun IC si n=1). Les points relient les semaines observées. Les prédictions du modèle ne sont pas représentées."
        else:
            d = data.loc[valid(data),["participant",metric]].copy()
            d[metric] = pd.to_numeric(d[metric],errors="coerce")
            d = d.loc[np.isfinite(d[metric])]
            a = d.groupby("participant")[metric].mean().sort_values().reset_index(drop=True)
            if a.empty:
                raise ValueError("Aucune journée valide pour cet indicateur.")
            ax.scatter(np.arange(1,len(a)+1),a,color="#00695f",s=26)
            ax.axhline(a.mean(),color="#a84318",ls="--",label="Moyenne des participants")
            ax.set_xlabel("Rang du participant")
            from matplotlib.ticker import MaxNLocator
            ax.xaxis.set_major_locator(MaxNLocator(integer=True))
            ax.legend(frameon=False)
            csv(pd.DataFrame({"rang":np.arange(1,len(a)+1),metric:a}),folder/"source_figure.csv")
            caption = f"Une moyenne par participant sur les journées valides, par ordre croissant. n = {len(a)}. La ligne représente la moyenne non pondérée."
        (folder/"legende.txt").write_text(METRICS[metric]+". "+caption,encoding="utf-8")
        for ext in ("svg","pdf","png"):
            f.savefig(folder/("figure."+ext),dpi=600)
        f.clear()
