"""Sortie de trail simulée, au format TrailPoche, avec sa « vérité » connue.

    python simulateur.py dossier_sortie [--emplacement poche_arriere|sac_poitrine] [--sans-gps]

Écrit dans le dossier : session.json, acc_*.csv.gz, baro_*.csv.gz, gps_*.csv.gz,
un ZIP de l'ensemble (comme l'export de l'appli), un GPX « montre » et verite.json.

Modèle : profil connu (montées, descentes, plats), vitesse selon la pente (coût de
Minetti), marche au-delà de 13 % de pente, arrêt au ravitaillement ; téléphone de
travers dans la poche arrière (ou à plat dans le sac), orientation qui varie lentement ;
baromètre avec dérive météo de -1,5 hPa sur la sortie ; GPS bruité.
"""
import argparse
import gzip
import json
import math
import os
import zipfile

import numpy as np

T0 = 1_766_040_000_000  # 18/12/2025 06:40 UTC, valeur fixe : sorties reproductibles
RNG = np.random.default_rng(42)

# profil : (longueur m, dénivelé m)
PROFIL = [
    (800, 5), (3000, 450), (2500, -400), (1500, 10), (1200, 260),
    (600, 0), (2000, -310), (2000, 15), (900, 120), (1700, -150),
]
DEPART_ALT = 320.0
ARRET = (9500.0, 180.0)  # ravitaillement au km 9,5 pendant 3 min


def cout(i):
    i = max(-0.45, min(0.45, i))
    return 155.4 * i**5 - 30.4 * i**4 - 43.3 * i**3 + 46.3 * i**2 + 19.5 * i + 3.6


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dossier")
    ap.add_argument("--emplacement", default="poche_arriere")
    ap.add_argument("--sans-gps", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.dossier, exist_ok=True)

    # profil en fonction de la distance
    bornes = [0.0]
    alts = [DEPART_ALT]
    for L, dh in PROFIL:
        bornes.append(bornes[-1] + L)
        alts.append(alts[-1] + dh)
    D = bornes[-1]
    bornes = np.array(bornes)
    alts = np.array(alts)

    def alt_de(d):
        return np.interp(d, bornes, alts)

    def pente_de(d):
        k = min(len(PROFIL) - 1, int(np.searchsorted(bornes, d, side="right") - 1))
        return PROFIL[k][1] / PROFIL[k][0]

    # simulation à 100 Hz
    fs = 100
    dt = 1 / fs
    d = 0.0
    t = 0.0
    arret_fait = False
    arret_fin = None
    phase = 0.0
    T, Dd, REG, CAD, V = [], [], [], [], []
    av_l, af_l, al_l = [], [], []
    v_plat = 3.0
    pas_t = []
    while d < D:
        g = pente_de(d)
        if not arret_fait and d >= ARRET[0]:
            arret_fait = True
            arret_fin = t + ARRET[1]
        if arret_fin is not None and t < arret_fin:
            reg, cad, v = 1, 0.0, 0.0
        elif g > 0.13:
            reg = 2
            v = 750 / 3600 / g * (1 + 0.05 * math.sin(t / 40))  # ~750 m/h en marche
            cad = 112 + 6 * math.sin(t / 50)
        else:
            reg = 3
            v = min(4.2, v_plat * cout(0) / cout(g)) if g >= 0 else min(4.0, v_plat * (1 - 2.0 * g))
            v *= 1 + 0.03 * math.sin(t / 30)
            cad = 164 + (8 if g < -0.05 else 0) + 3 * math.sin(t / 25)
        d += v * dt
        if reg != 1:
            prev = phase
            phase += cad / 60 * dt
            if math.floor(phase) > math.floor(prev):
                pas_t.append(t)
        ph = phase % 1.0
        if reg == 3:
            amp = 0.75
            choc = 1.1 * (1.6 if g < -0.05 else 1.0)
            av = amp * math.cos(2 * math.pi * ph) + choc * math.exp(-((ph - 0.04) / 0.035) ** 2) - choc * 0.035 * math.sqrt(math.pi)
            af = 0.35 * math.sin(2 * math.pi * ph + 0.6)
            al = 0.2 * math.sin(math.pi * phase)
        elif reg == 2:
            av = 0.28 * math.cos(2 * math.pi * ph) + 0.08 * math.cos(4 * math.pi * ph)
            af = 0.15 * math.sin(2 * math.pi * ph)
            al = 0.1 * math.sin(math.pi * phase)
        else:
            av = af = al = 0.0
        T.append(t); Dd.append(d); REG.append(reg); CAD.append(cad); V.append(v)
        av_l.append(av); af_l.append(af); al_l.append(al)
        t += dt
    T = np.array(T); Dd = np.array(Dd); REG = np.array(REG); V = np.array(V)
    n = len(T)
    ALT = alt_de(Dd)

    # orientation du téléphone (lente) et signal mesuré
    if a.emplacement == "sac_poitrine":
        base = np.array([math.radians(80), 0.0, math.radians(10)])  # à plat contre la poitrine
    else:
        base = np.array([math.radians(160), math.radians(25), math.radians(-30)])  # tête en bas, de travers
    tt = T / 60
    rx = base[0] + 0.15 * np.sin(tt * 1.3) + 0.05 * np.sin(T * 2 * math.pi * 0.7)
    ry = base[1] + 0.12 * np.sin(tt * 0.9 + 1)
    rz = base[2] + 0.2 * np.sin(tt * 0.4 + 2)
    w = np.stack([np.array(af_l), np.array(al_l), 1.0 + np.array(av_l)], axis=1)
    cx, sx, cy, sy, cz, sz = np.cos(rx), np.sin(rx), np.cos(ry), np.sin(ry), np.cos(rz), np.sin(rz)
    # R = Rz Ry Rx ; mesure téléphone = R^T w
    R = np.empty((n, 3, 3))
    R[:, 0, 0] = cz * cy; R[:, 0, 1] = cz * sy * sx - sz * cx; R[:, 0, 2] = cz * sy * cx + sz * sx
    R[:, 1, 0] = sz * cy; R[:, 1, 1] = sz * sy * sx + cz * cx; R[:, 1, 2] = sz * sy * cx - cz * sx
    R[:, 2, 0] = -sy;     R[:, 2, 1] = cy * sx;                R[:, 2, 2] = cy * cx
    ph_ = np.einsum("nji,nj->ni", R, w) + RNG.normal(0, 0.012, (n, 3))
    mg = np.round(ph_ * 1000).astype(int)
    tms = np.round(T * 1000 + RNG.normal(0, 0.8, n)).astype(np.int64)
    tms = np.maximum.accumulate(tms)

    # trajet : courbe dans le plan → lat/lon
    lat0, lon0 = 43.95, 4.80
    s = np.linspace(0, D, 4000)
    ang = 0.6 * np.sin(s / 900) + 0.3 * np.sin(s / 260) + s / 4000
    xs = np.concatenate([[0], np.cumsum(np.cos(ang[1:]) * np.diff(s))])
    ys = np.concatenate([[0], np.cumsum(np.sin(ang[1:]) * np.diff(s))])

    def latlon(dd):
        x = np.interp(dd, s, xs); y = np.interp(dd, s, ys)
        return lat0 + y / 111_195.0, lon0 + x / (111_195.0 * math.cos(math.radians(lat0)))

    fichiers = []
    t_abs0 = T0

    def ecrire(nom, entete, lignes):
        chemin = os.path.join(a.dossier, nom)
        with gzip.open(chemin, "wt", encoding="utf-8", newline="\n") as f:
            f.write(entete)
            f.writelines(lignes)
        fichiers.append(nom)

    # accéléromètre : un fichier par heure
    heure = 3_600_000
    for h0 in range(0, int(tms[-1]) + 1, heure):
        sel = (tms >= h0) & (tms < h0 + heure)
        if not sel.any():
            continue
        t0c = t_abs0 + int(tms[sel][0])
        rel = tms[sel] - int(tms[sel][0])
        m = mg[sel]
        lignes = [f"{r},{x},{y},{z}\n" for r, (x, y, z) in zip(rel.tolist(), m.tolist())]
        ecrire(f"acc_{t0c}.csv.gz", f"# trailpoche acc v1 t0_ms={t0c} unites=mg\nt_ms,x,y,z\n", lignes)

    # baromètre 10 Hz
    ib = np.arange(0, n, 10)
    derive = -1.5 * T[ib] / T[-1]
    p = 1013.25 * (1 - ALT[ib] / 44330.77) ** (1 / 0.190263) + derive + RNG.normal(0, 0.015, len(ib)) + 0.8
    lignes = [f"{int(tms[i])},{pp:.4f}\n" for i, pp in zip(ib.tolist(), p.tolist())]
    ecrire(f"baro_{t_abs0}.csv.gz", f"# trailpoche baro v1 t0_ms={t_abs0} unites=hPa\nt_ms,p_hpa\n", lignes)

    # GPS 1 Hz
    ig = np.arange(0, n, 100)
    la, lo = latlon(Dd[ig])
    k = len(ig)
    ex = np.zeros(k); ey = np.zeros(k); ez = np.zeros(k)
    for i in range(1, k):
        ex[i] = 0.9 * ex[i - 1] + RNG.normal(0, 1.2)
        ey[i] = 0.9 * ey[i - 1] + RNG.normal(0, 1.2)
        ez[i] = 0.97 * ez[i - 1] + RNG.normal(0, 1.5)
    la = la + ey / 111_195.0
    lo = lo + ex / (111_195.0 * math.cos(math.radians(lat0)))
    galt = ALT[ig] + 6 + ez
    gspd = np.maximum(0, V[ig] + RNG.normal(0, 0.15, k))
    if not a.sans_gps:
        lignes = [f"{int(tms[i])},{la_:.7f},{lo_:.7f},{al_:.1f},4.0,{sp:.2f},0.0,6.0\n"
                  for i, la_, lo_, al_, sp in zip(ig.tolist(), la.tolist(), lo.tolist(), galt.tolist(), gspd.tolist())]
        ecrire(f"gps_{t_abs0}.csv.gz", f"# trailpoche gps v1 t0_ms={t_abs0}\nt_ms,lat,lon,alt,precision_h,vitesse,cap,precision_v\n", lignes)

    # GPX « montre » (altitude barométrique de la montre ≈ vraie + 3 m)
    ig5 = np.arange(0, n, 100)
    la5, lo5 = latlon(Dd[ig5])
    import datetime as _dt
    pts = []
    for i, la_, lo_ in zip(ig5.tolist(), la5.tolist(), lo5.tolist()):
        tiso = _dt.datetime.fromtimestamp((t_abs0 + T[i] * 1000) / 1000, _dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        pts.append(f'<trkpt lat="{la_:.7f}" lon="{lo_:.7f}"><ele>{ALT[i] + 3:.1f}</ele><time>{tiso}</time></trkpt>')
    with open(os.path.join(a.dossier, "montre.gpx"), "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?><gpx version="1.1" creator="sim"><trk><name>Montre simulée</name><trkseg>'
                + "".join(pts) + "</trkseg></trk></gpx>")

    fin = t_abs0 + int(tms[-1])
    t_arret = None
    i_arr = np.where(REG == 1)[0]
    if len(i_arr):
        t_arret = t_abs0 + int(tms[i_arr[0]])
    session = {
        "format": "trailpoche-1", "id": "20251218-074000", "debut_ms": t_abs0, "fin_ms": fin,
        "emplacement": a.emplacement,
        "appareil": {"fabricant": "Simulé", "modele": "simulateur.py", "android": 0},
        "capteurs": {"acc": {"nom": "sim", "hz_demande": 100}, "baro": {"nom": "sim"}},
        "gps": {"intervalle_s": 0 if a.sans_gps else 1, "altitude": "msl"},
        "reperes": [{"t_ms": t_arret, "nom": "Ravitaillement"}] if t_arret else [],
        "fichiers": fichiers,
    }
    with open(os.path.join(a.dossier, "session.json"), "w", encoding="utf-8") as f:
        json.dump(session, f, ensure_ascii=False, indent=1)
    fichiers.append("session.json")

    with zipfile.ZipFile(os.path.join(a.dossier, "TrailPoche_20251218-074000.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for nom in fichiers:
            z.write(os.path.join(a.dossier, nom), nom)

    # vérité
    segs = []
    for (L, dh), b0, b1 in zip(PROFIL, bornes[:-1], bornes[1:]):
        typ = "montée" if dh / L >= 0.05 else ("descente" if dh / L <= -0.05 else "plat")
        i0 = int(np.searchsorted(Dd, b0)); i1 = min(n - 1, int(np.searchsorted(Dd, b1)))
        dur = T[i1] - T[i0]
        segs.append({"type": typ, "km_debut": b0 / 1000, "distance_m": L, "dh_m": dh,
                     "duree_s": round(dur, 1), "vz_m_h": dh / dur * 3600 if dur else 0})
    moving = REG != 1
    verite = {
        "distance_m": D, "dplus_m": float(sum(dh for _, dh in PROFIL if dh > 0)),
        "dmoins_m": float(-sum(dh for _, dh in PROFIL if dh < 0)), "duree_s": float(T[-1]),
        "nb_pas": len(pas_t), "segments": segs,
        "part_course": float((REG == 3).mean()), "part_marche": float((REG == 2).mean()), "part_arret": float((REG == 1).mean()),
        "cadence_course": float(np.mean(np.array(CAD)[REG == 3])), "cadence_marche": float(np.mean(np.array(CAD)[REG == 2])),
    }
    with open(os.path.join(a.dossier, "verite.json"), "w", encoding="utf-8") as f:
        json.dump(verite, f, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in verite.items() if k != "segments"}, ensure_ascii=False))


if __name__ == "__main__":
    main()
