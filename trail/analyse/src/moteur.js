/*
 * TrailPoche · moteur d'analyse
 *
 * Un seul moteur, utilisé tel quel par l'appli Android (vue intégrée) et par le logiciel
 * PC (page HTML hors ligne) : les chiffres sont donc les mêmes sur les deux.
 *
 * Entrées : les fichiers d'une sortie (session.json, acc_*.csv.gz, baro_*.csv.gz,
 * gps_*.csv.gz), et facultativement le GPX d'une montre.
 * Sorties : une série à 1 Hz (altitude, distance, vitesses, pente, cadence, impacts,
 * allure de déplacement), la liste des pas, les segments montée / plat / descente,
 * la courbe pente → vitesse et les totaux.
 *
 * Le téléphone peut être n'importe où (poche arrière, sac à la poitrine…) et dans
 * n'importe quel sens : on estime la gravité (passe-bas) puis on projette le signal
 * sur la verticale. Rien ne dépend de l'orientation du téléphone.
 */
(function (racine) {
  'use strict';

  const M = {};
  M.VERSION = '1.0.0';

  M.DEFAUTS = {
    // altitude
    calibration: 'auto',        // auto | derive | constante | depart | aucune
    altitude_depart: null,      // m, pour calibration « depart »
    fenetre_derive_min: 30,     // dérive météo du baromètre, recalée sur le GPS
    source_reference: 'auto',   // auto | telephone | gpx : altitude de référence
    // position
    source_position: 'auto',    // auto | telephone | gpx
    decalage_gpx_s: 0,          // GPX de montre : décalage d'horloge (s)
    gps_precision_max_m: 25,
    ondulation_geoide_m: null,  // GPS en altitude ellipsoïdale : écart au niveau de la mer (null = auto)
    // calculs
    fenetre_vz_s: 30,           // vitesse verticale : différence centrée sur 30 s
    fenetre_pente_m: 50,        // pente : différence centrée sur 50 m
    // segments
    seuil_pente: 0.05,          // 5 % : au-delà, montée ou descente
    seuil_vz: 150,              // m/h, si pas de GPS
    denivele_min_m: 10,         // une montée ou descente fait au moins 10 m
    duree_min_s: 45,            // tronçon plus court : fusionné avec ses voisins
    // pas et allure
    seuil_pas_g: 0.10,
    cadence_course: 140,        // pas/min : au-delà, course
    cadence_course_basse: 120,  // entre 120 et 140 : course si les impacts sont forts
    impact_course_g: 2.0,
    seuil_arret_g: 0.05,        // agitation moyenne sous laquelle on est à l'arrêt
    // courbe pente → vitesse
    pas_classe_pente: 0.025,
    parties: 2,                 // comparer la 1re et la 2e moitié de la sortie
  };

  const REGIME = { AUCUN: 0, ARRET: 1, MARCHE: 2, COURSE: 3 };
  M.REGIME = REGIME;
  M.NOM_REGIME = ['sans données', 'arrêt', 'marche', 'course'];

  /* ------------------------------------------------------------------ outils */

  function nan(n) { const a = new Float64Array(n); a.fill(NaN); return a; }
  const estNum = (v) => v === v && v !== null && v !== undefined && isFinite(v);

  /** Tableau typé extensible. */
  class Colonne {
    constructor(Type, cap) { this.T = Type; this.a = new Type(cap || 4096); this.n = 0; }
    push(v) {
      if (this.n === this.a.length) { const b = new this.T(this.a.length * 2); b.set(this.a); this.a = b; }
      this.a[this.n++] = v;
    }
    fin() { return this.a.slice(0, this.n); }
  }

  /** Moyenne glissante centrée (fenêtre impaire w), insensible aux NaN. */
  function moyenneGlissante(x, w) {
    const n = x.length, h = Math.floor(w / 2), out = nan(n);
    const s = new Float64Array(n + 1), c = new Float64Array(n + 1);
    for (let i = 0; i < n; i++) {
      const ok = estNum(x[i]);
      s[i + 1] = s[i] + (ok ? x[i] : 0);
      c[i + 1] = c[i] + (ok ? 1 : 0);
    }
    for (let i = 0; i < n; i++) {
      if (!estNum(x[i])) continue;
      const a = Math.max(0, i - h), b = Math.min(n, i + h + 1);
      const k = c[b] - c[a];
      if (k > 0) out[i] = (s[b] - s[a]) / k;
    }
    return out;
  }

  function mediane(arr) {
    const v = Array.from(arr).filter(estNum).sort((a, b) => a - b);
    if (!v.length) return NaN;
    const m = v.length >> 1;
    return v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2;
  }
  function quantile(arr, q) {
    const v = Array.from(arr).filter(estNum).sort((a, b) => a - b);
    if (!v.length) return NaN;
    const p = (v.length - 1) * q, i = Math.floor(p), f = p - i;
    return i + 1 < v.length ? v[i] * (1 - f) + v[i + 1] * f : v[i];
  }
  M.mediane = mediane; M.quantile = quantile;

  /** Interpolation linéaire des trous de NaN de moins de maxTrou points. */
  function boucherTrous(x, maxTrou) {
    const n = x.length; let i = 0;
    while (i < n) {
      if (estNum(x[i])) { i++; continue; }
      let j = i; while (j < n && !estNum(x[j])) j++;
      if (i > 0 && j < n && j - i <= maxTrou) {
        const a = x[i - 1], b = x[j];
        for (let k = i; k < j; k++) x[k] = a + (b - a) * (k - i + 1) / (j - i + 1);
      }
      i = j;
    }
    return x;
  }

  /** Biquad RBJ (Q = 1/√2), appliqué aller-retour (phase nulle). */
  function coefsBiquad(passeBas, fc, fs) {
    const q = Math.SQRT1_2, w0 = 2 * Math.PI * fc / fs, cw = Math.cos(w0), al = Math.sin(w0) / (2 * q), a0 = 1 + al;
    const b = passeBas ? [(1 - cw) / 2 / a0, (1 - cw) / a0, (1 - cw) / 2 / a0]
      : [(1 + cw) / 2 / a0, -(1 + cw) / a0, (1 + cw) / 2 / a0];
    return { b0: b[0], b1: b[1], b2: b[2], a1: -2 * cw / a0, a2: (1 - al) / a0 };
  }
  function biquadAllerRetour(x, c) {
    const n = x.length, y = new Float32Array(n);
    if (!n) return y;
    let x1 = x[0], x2 = x[0], y1 = x[0], y2 = x[0];
    for (let i = 0; i < n; i++) {
      const v = c.b0 * x[i] + c.b1 * x1 + c.b2 * x2 - c.a1 * y1 - c.a2 * y2;
      x2 = x1; x1 = x[i]; y2 = y1; y1 = v; y[i] = v;
    }
    x1 = x2 = y1 = y2 = y[n - 1];
    for (let i = n - 1; i >= 0; i--) {
      const u = y[i];
      const v = c.b0 * u + c.b1 * x1 + c.b2 * x2 - c.a1 * y1 - c.a2 * y2;
      x2 = x1; x1 = u; y2 = y1; y1 = v; y[i] = v;
    }
    return y;
  }

  const R_TERRE = 6371008.8;
  function haversine(la1, lo1, la2, lo2) {
    const r = Math.PI / 180, dla = (la2 - la1) * r, dlo = (lo2 - lo1) * r;
    const a = Math.sin(dla / 2) ** 2 + Math.cos(la1 * r) * Math.cos(la2 * r) * Math.sin(dlo / 2) ** 2;
    return 2 * R_TERRE * Math.asin(Math.min(1, Math.sqrt(a)));
  }
  M.haversine = haversine;

  /** Altitude « atmosphère standard » à partir de la pression (hPa). */
  function altitudePression(p) { return 44330.77 * (1 - Math.pow(p / 1013.25, 0.190263)); }
  M.altitudePression = altitudePression;

  /** Coût énergétique de la course en pente (Minetti 2002), J/kg/m ; i = pente (fraction). */
  function coutMinetti(i) {
    i = Math.max(-0.45, Math.min(0.45, i));
    return 155.4 * i ** 5 - 30.4 * i ** 4 - 43.3 * i ** 3 + 46.3 * i ** 2 + 19.5 * i + 3.6;
  }
  M.coutMinetti = coutMinetti;

  /* --------------------------------------------------------------- lecture */

  /** Décompresse (gzip ou deflate-raw) ; un fichier tronqué (arrêt brutal) est lu jusqu'à la coupure. */
  async function* decompresser(u8, format) {
    const flux = new Blob([u8]).stream().pipeThrough(new DecompressionStream(format));
    const lecteur = flux.getReader();
    while (true) {
      let r;
      try { r = await lecteur.read(); } catch (e) { return; }
      if (r.done) return;
      yield r.value;
    }
  }

  /**
   * Lecteur CSV numérique rapide, directement sur les octets. Ignore les lignes « # »
   * (sauf pour y lire t0_ms=…) et la ligne d'en-tête. Retourne {t0, cols}.
   */
  async function lireCsvGz(u8, types) {
    const nc = types.length, cols = types.map((T) => new Colonne(T, 1 << 16));
    let t0 = 0, enTete = '', modeEnTete = false, debutLigne = true, commentaire = false, entete = false;
    let champ = 0, val = 0, neg = false, dec = 0, aChiffre = false, vals = new Float64Array(nc), lignesHorsComment = 0;
    let ligneOk = true;
    const finChamp = () => {
      if (champ < nc) vals[champ] = aChiffre ? (neg ? -val : val) / (dec > 0 ? Math.pow(10, dec - 1) : 1) : NaN;
      champ++; val = 0; neg = false; dec = 0; aChiffre = false;
    };
    const source = (u8[0] === 0x1f && u8[1] === 0x8b) ? decompresser(u8, 'gzip') : (async function* () { yield u8; })();
    for await (const morceau of source) {
      for (let k = 0; k < morceau.length; k++) {
        const c = morceau[k];
        if (debutLigne) {
          debutLigne = false;
          if (c === 35) { commentaire = true; enTete = ''; continue; }
          if (lignesHorsComment === 0 && (c < 48 || c > 57) && c !== 45) { entete = true; continue; }
        }
        if (commentaire) {
          if (c === 10) { commentaire = false; debutLigne = true; const m = /t0_ms=(\d+)/.exec(enTete); if (m) t0 = Number(m[1]); }
          else if (enTete.length < 300) enTete += String.fromCharCode(c);
          continue;
        }
        if (entete) { if (c === 10) { entete = false; debutLigne = true; lignesHorsComment++; } continue; }
        if (c >= 48 && c <= 57) { val = val * 10 + (c - 48); aChiffre = true; if (dec > 0) dec++; }
        else if (c === 44) finChamp();
        else if (c === 45) neg = true;
        else if (c === 46) dec = 1;
        else if (c === 10) {
          finChamp();
          if (champ >= nc && ligneOk) for (let j = 0; j < nc; j++) cols[j].push(vals[j]);
          champ = 0; debutLigne = true; lignesHorsComment++; ligneOk = true;
        } else if (c !== 13 && c !== 32) ligneOk = false;
      }
    }
    return { t0, cols: cols.map((c) => c.fin()) };
  }

  /** Lit un ZIP (méthodes 0 et 8). Retourne [{nom, donnees}]. */
  async function lireZip(u8) {
    const dv = new DataView(u8.buffer, u8.byteOffset, u8.byteLength);
    let e = -1;
    for (let i = u8.length - 22; i >= Math.max(0, u8.length - 65557); i--) if (dv.getUint32(i, true) === 0x06054b50) { e = i; break; }
    if (e < 0) throw new Error('Fichier ZIP illisible');
    const nb = dv.getUint16(e + 10, true); let p = dv.getUint32(e + 16, true);
    const sortie = [], dec = new TextDecoder();
    for (let k = 0; k < nb; k++) {
      if (dv.getUint32(p, true) !== 0x02014b50) break;
      const meth = dv.getUint16(p + 10, true), tc = dv.getUint32(p + 20, true);
      const ln = dv.getUint16(p + 28, true), le = dv.getUint16(p + 30, true), lc = dv.getUint16(p + 32, true);
      const off = dv.getUint32(p + 42, true), nom = dec.decode(u8.subarray(p + 46, p + 46 + ln));
      p += 46 + ln + le + lc;
      if (nom.endsWith('/')) continue;
      const d0 = off + 30 + dv.getUint16(off + 26, true) + dv.getUint16(off + 28, true);
      const brut = u8.subarray(d0, d0 + tc);
      let donnees;
      if (meth === 0) donnees = brut;
      else if (meth === 8) {
        const morceaux = []; let n = 0;
        for await (const m of decompresser(brut, 'deflate-raw')) { morceaux.push(m); n += m.length; }
        donnees = new Uint8Array(n); let o = 0; for (const m of morceaux) { donnees.set(m, o); o += m.length; }
      } else continue;
      sortie.push({ nom, donnees });
    }
    return sortie;
  }
  M.lireZip = lireZip;

  function nomCourt(n) { return n.split(/[\\/]/).pop(); }

  /**
   * Charge une sortie à partir de ses fichiers : [{nom, donnees: Uint8Array}].
   * Accepte aussi un ZIP parmi les fichiers.
   */
  async function chargerSortie(fichiers) {
    let liste = [];
    for (const f of fichiers) {
      if (/\.zip$/i.test(f.nom)) liste = liste.concat(await lireZip(f.donnees));
      else liste.push(f);
    }
    const brut = { meta: {}, acc: null, baro: null, gps: null, fichiers: liste.map((f) => nomCourt(f.nom)), avertissements: [] };
    const parType = { acc: [], baro: [], gps: [] };
    for (const f of liste) {
      const n = nomCourt(f.nom);
      if (n === 'session.json') { try { brut.meta = JSON.parse(new TextDecoder().decode(f.donnees)); } catch (e) { brut.avertissements.push('session.json illisible'); } }
      else { const m = /^(acc|baro|gps)_.*\.csv(\.gz)?$/.exec(n); if (m) parType[m[1]].push(f); }
    }
    const I32 = Int32Array, F32 = Float32Array, F64 = Float64Array;
    async function lireType(fs, types) {
      const parts = [];
      for (const f of fs) {
        const r = await lireCsvGz(f.donnees, types);
        if (r.cols[0].length) parts.push(r);
      }
      parts.sort((a, b) => a.t0 - b.t0);
      return parts;
    }
    // accéléromètre : t relatif (ms, entier), x y z en mg (entiers 16 bits)
    const pa = await lireType(parType.acc, [F64, F32, F32, F32]);
    if (pa.length) {
      const T0 = pa[0].t0; let n = 0; for (const p of pa) n += p.cols[0].length;
      const t = new I32(n), x = new Int16Array(n), y = new Int16Array(n), z = new Int16Array(n); let o = 0;
      for (const p of pa) {
        const d = p.t0 - T0, c = p.cols;
        for (let i = 0; i < c[0].length; i++) { t[o] = c[0][i] + d; x[o] = c[1][i]; y[o] = c[2][i]; z[o] = c[3][i]; o++; }
      }
      brut.acc = { t0: T0, t, x, y, z, n };
    }
    const pb = await lireType(parType.baro, [F64, F64]);
    if (pb.length) {
      let n = 0; for (const p of pb) n += p.cols[0].length;
      const t = new F64(n), p_ = new F64(n); let o = 0;
      for (const p of pb) for (let i = 0; i < p.cols[0].length; i++) { t[o] = p.t0 + p.cols[0][i]; p_[o] = p.cols[1][i]; o++; }
      brut.baro = { t, p: p_, n };
    }
    const pg = await lireType(parType.gps, [F64, F64, F64, F64, F64, F64, F64, F64]);
    if (pg.length) {
      let n = 0; for (const p of pg) n += p.cols[0].length;
      const g = { t: new F64(n), lat: new F64(n), lon: new F64(n), alt: new F64(n), hacc: new F64(n), spd: new F64(n), brg: new F64(n), vacc: new F64(n), n };
      let o = 0;
      for (const p of pg) {
        const c = p.cols;
        for (let i = 0; i < c[0].length; i++) {
          g.t[o] = p.t0 + c[0][i]; g.lat[o] = c[1][i]; g.lon[o] = c[2][i]; g.alt[o] = c[3][i];
          g.hacc[o] = c[4][i]; g.spd[o] = c[5][i]; g.brg[o] = c[6][i]; g.vacc[o] = c[7][i]; o++;
        }
      }
      brut.gps = g;
    }
    if (!brut.acc && !brut.baro && !brut.gps) throw new Error('Aucune donnée TrailPoche trouvée (acc_, baro_ ou gps_…csv.gz).');
    return brut;
  }
  M.chargerSortie = chargerSortie;

  /** GPX (montre, Strava…) : points horodatés {t, lat, lon, ele}. */
  function lireGpx(texte) {
    const pts = [], re = /<trkpt\b([^>]*)>([\s\S]*?)<\/trkpt>/g;
    let m;
    while ((m = re.exec(texte))) {
      const la = /lat="([^"]+)"/.exec(m[1]), lo = /lon="([^"]+)"/.exec(m[1]);
      const ti = /<time>([^<]+)<\/time>/.exec(m[2]), el = /<ele>([^<]+)<\/ele>/.exec(m[2]);
      if (!la || !lo || !ti) continue;
      const t = Date.parse(ti[1].trim());
      if (!isFinite(t)) continue;
      pts.push({ t, lat: +la[1], lon: +lo[1], ele: el ? +el[1] : NaN });
    }
    pts.sort((a, b) => a.t - b.t);
    const n = pts.length;
    const g = { t: new Float64Array(n), lat: new Float64Array(n), lon: new Float64Array(n), alt: new Float64Array(n), n };
    pts.forEach((p, i) => { g.t[i] = p.t; g.lat[i] = p.lat; g.lon[i] = p.lon; g.alt[i] = p.ele; });
    const nom = /<name>([^<]*)<\/name>/.exec(texte);
    g.nom = nom ? nom[1] : 'GPX';
    return g;
  }
  M.lireGpx = lireGpx;

  /* ------------------------------------------------------------- analyse */

  /**
   * Accéléromètre → liste des pas (temps, impact) et agitation par seconde.
   * Traitement par blocs de 10 min (mémoire bornée, même pour 30 h de course).
   */
  function traiterAcc(acc, T0, n, o) {
    const pasT = new Colonne(Float64Array), pasImp = new Colonne(Float32Array);
    const sommeCarres = new Float64Array(n), compte = new Float64Array(n), inclin = nan(n);
    if (!acc || acc.n < 100) return { pasT: new Float64Array(0), pasImp: new Float32Array(0), rms: nan(n), couverture: new Float64Array(n), inclin };
    const t = acc.t;
    // fréquence : médiane des écarts
    const ech = []; for (let i = 1; i < Math.min(acc.n, 5000); i++) ech.push(t[i] - t[i - 1]);
    const dtMed = mediane(ech);
    const fs = dtMed <= 13 ? 100 : 50, dt = 1000 / fs;
    const cG = coefsBiquad(true, 0.3, fs), cBas = coefsBiquad(true, 4.0, fs), cHaut = coefsBiquad(false, 0.7, fs), cImp = coefsBiquad(true, 20, fs);
    const BLOC = 600 * fs, MARGE = 20 * fs;
    // segments continus (trou > 1 s)
    let deb = 0;
    const segments = [];
    for (let i = 1; i <= acc.n; i++) if (i === acc.n || t[i] - t[i - 1] > 1000) { segments.push([deb, i]); deb = i; }
    const refr = Math.round(0.25 * fs), demi = Math.round(0.12 * fs), w4 = 2 * fs;
    for (const [a, b] of segments) {
      const ta = t[a], tb = t[b - 1];
      const ng = Math.floor((tb - ta) / dt) + 1;
      if (ng < fs * 3) continue;
      for (let g0 = 0; g0 < ng; g0 += BLOC) {
        const c0 = g0, c1 = Math.min(ng, g0 + BLOC), e0 = Math.max(0, c0 - MARGE), e1 = Math.min(ng, c1 + MARGE), m = e1 - e0;
        const ax = new Float32Array(m), ay = new Float32Array(m), az = new Float32Array(m);
        // rééchantillonnage linéaire sur la grille
        let j = a;
        for (let k = 0; k < m; k++) {
          const tg = ta + (e0 + k) * dt;
          while (j < b - 2 && t[j + 1] < tg) j++;
          const t1 = t[j], t2 = t[j + 1] ?? t1, f = t2 > t1 ? Math.min(1, Math.max(0, (tg - t1) / (t2 - t1))) : 0;
          ax[k] = (acc.x[j] + f * ((acc.x[j + 1] ?? acc.x[j]) - acc.x[j])) / 1000;
          ay[k] = (acc.y[j] + f * ((acc.y[j + 1] ?? acc.y[j]) - acc.y[j])) / 1000;
          az[k] = (acc.z[j] + f * ((acc.z[j + 1] ?? acc.z[j]) - acc.z[j])) / 1000;
        }
        const gx = biquadAllerRetour(ax, cG), gy = biquadAllerRetour(ay, cG), gz = biquadAllerRetour(az, cG);
        const av = new Float32Array(m);
        for (let k = 0; k < m; k++) {
          const gn = Math.hypot(gx[k], gy[k], gz[k]) || 1;
          av[k] = (ax[k] * gx[k] + ay[k] * gy[k] + az[k] * gz[k]) / gn - gn; // accélération verticale dynamique (g)
          const sec = Math.floor((T0 + ta + (e0 + k) * dt - o.t0) / 1000);
          if (k >= c0 - e0 && k < c1 - e0 && sec >= 0 && sec < n) {
            const dyn = Math.hypot(ax[k], ay[k], az[k]) - gn;
            sommeCarres[sec] += dyn * dyn; compte[sec]++;
            if (k % fs === 0) inclin[sec] = Math.acos(Math.max(-1, Math.min(1, gz[k] / gn))) * 180 / Math.PI;
          }
        }
        const bp = biquadAllerRetour(biquadAllerRetour(av, cBas), cHaut);
        const avImp = biquadAllerRetour(av, cImp);
        // seuil adaptatif : moyenne glissante de |bp| sur 2 s
        const cum = new Float64Array(m + 1);
        for (let k = 0; k < m; k++) cum[k + 1] = cum[k] + Math.abs(bp[k]);
        let dernier = -1e9, dernierVal = 0, dernierIdx = -1;
        const garder = (k) => {
          let mx = -1e9;
          for (let q = Math.max(0, k - demi); q <= Math.min(m - 1, k + demi); q++) if (avImp[q] > mx) mx = avImp[q];
          pasT.push(T0 + ta + (e0 + k) * dt); pasImp.push(1 + mx);
        };
        for (let k = Math.max(1, c0 - e0); k < Math.min(m - 1, c1 - e0); k++) {
          if (!(bp[k] > bp[k - 1] && bp[k] >= bp[k + 1])) continue;
          const qa = Math.max(0, k - w4), qb = Math.min(m, k + w4);
          const seuil = Math.max(o.seuil_pas_g, 1.0 * (cum[qb] - cum[qa]) / (qb - qa));
          if (bp[k] < seuil) continue;
          if (k - dernier < refr) {
            if (bp[k] > dernierVal) { pasT.n--; pasImp.n--; garder(k); dernier = k; dernierVal = bp[k]; }
            continue;
          }
          garder(k); dernier = k; dernierVal = bp[k]; dernierIdx = k;
        }
      }
    }
    // séquences d'au moins 4 pas (écarts ≤ 2 s)
    const T = pasT.fin(), I = pasImp.fin(), garde = new Uint8Array(T.length);
    let s = 0;
    for (let i = 1; i <= T.length; i++) {
      if (i === T.length || T[i] - T[i - 1] > 2000) { if (i - s >= 4) for (let k = s; k < i; k++) garde[k] = 1; s = i; }
    }
    const nT = [], nI = [];
    for (let i = 0; i < T.length; i++) if (garde[i]) { nT.push(T[i]); nI.push(I[i]); }
    const rms = nan(n), couv = new Float64Array(n);
    for (let i = 0; i < n; i++) if (compte[i] > 0) { rms[i] = Math.sqrt(sommeCarres[i] / compte[i]); couv[i] = Math.min(1, compte[i] / fs); }
    return { pasT: Float64Array.from(nT), pasImp: Float32Array.from(nI), rms, couverture: couv, inclin, fs };
  }

  /** Points de position (téléphone ou GPX) → série 1 Hz lat/lon, vitesse Doppler, altitude de référence. */
  function positionsParSeconde(src, n, t0, o, estTelephone) {
    const lat = nan(n), lon = nan(n), spd = nan(n), altRef = nan(n);
    if (!src || !src.n) return { lat, lon, spd, altRef, nb: 0 };
    const keep = [];
    let pk = -1;
    for (let i = 0; i < src.n; i++) {
      if (!estNum(src.lat[i]) || !estNum(src.lon[i]) || (src.lat[i] === 0 && src.lon[i] === 0)) continue;
      if (estTelephone && estNum(src.hacc[i]) && src.hacc[i] > 0 && src.hacc[i] > o.gps_precision_max_m) continue;
      if (pk >= 0) {
        const d = haversine(src.lat[pk], src.lon[pk], src.lat[i], src.lon[i]), dts = (src.t[i] - src.t[pk]) / 1000;
        if (dts <= 0) continue;
        if (d / dts > 12 && d > 30) continue; // saut aberrant
      }
      keep.push(i); pk = i;
    }
    const decal = estTelephone ? 0 : o.decalage_gpx_s * 1000;
    for (let q = 0; q < keep.length; q++) {
      const i = keep[q], j = keep[q + 1];
      const ti = src.t[i] + decal, si = (ti - t0) / 1000;
      if (j === undefined) { const k = Math.round(si); if (k >= 0 && k < n) { lat[k] = src.lat[i]; lon[k] = src.lon[i]; } break; }
      const tj = src.t[j] + decal, sj = (tj - t0) / 1000;
      if (sj - si > 30) { const k = Math.round(si); if (k >= 0 && k < n) { lat[k] = src.lat[i]; lon[k] = src.lon[i]; } continue; }
      for (let k = Math.max(0, Math.ceil(si)); k <= Math.min(n - 1, Math.floor(sj)); k++) {
        const f = sj > si ? (k - si) / (sj - si) : 0;
        lat[k] = src.lat[i] + f * (src.lat[j] - src.lat[i]);
        lon[k] = src.lon[i] + f * (src.lon[j] - src.lon[i]);
        if (estTelephone && estNum(src.spd[i]) && src.spd[i] >= 0 && estNum(src.spd[j]) && src.spd[j] >= 0) spd[k] = src.spd[i] + f * (src.spd[j] - src.spd[i]);
      }
    }
    // altitude de référence : points assez précis seulement
    for (let i = 0; i < src.n; i++) {
      if (!estNum(src.alt[i])) continue;
      if (estTelephone) {
        const va = src.vacc[i], ha = src.hacc[i];
        if (estNum(va) && va > 0 ? va > 15 : (estNum(ha) && ha > 15)) continue;
        if (src.alt[i] === 0) continue;
      }
      const k = Math.round((src.t[i] + decal - t0) / 1000);
      if (k >= 0 && k < n) altRef[k] = src.alt[i];
    }
    let nb = 0; for (let k = 0; k < n; k++) if (estNum(lat[k])) nb++;
    return { lat: moyenneGlissante(lat, 5), lon: moyenneGlissante(lon, 5), spd: moyenneGlissante(spd, 5), altRef, nb };
  }

  /** Recalage du baromètre sur une altitude de référence (GPS, GPX ou départ). */
  function calerAltitude(altBaro, altRef, o, avert) {
    const n = altBaro.length, out = new Float64Array(altBaro);
    const diffs = [];
    for (let i = 0; i < n; i++) if (estNum(altBaro[i]) && estNum(altRef[i])) diffs.push([i, altRef[i] - altBaro[i]]);
    let mode = o.calibration;
    const etendue = diffs.length ? (diffs[diffs.length - 1][0] - diffs[0][0]) : 0;
    if (mode === 'auto') {
      if (diffs.length >= 120 && etendue >= 1800) mode = 'derive';
      else if (diffs.length >= 10) mode = 'constante';
      else if (estNum(o.altitude_depart)) mode = 'depart';
      else mode = 'aucune';
    }
    if ((mode === 'derive' || mode === 'constante') && diffs.length < 10) {
      avert.push("Pas assez de points d'altitude de référence pour recaler le baromètre.");
      mode = estNum(o.altitude_depart) ? 'depart' : 'aucune';
    }
    if (mode === 'constante') {
      const c = mediane(diffs.map((d) => d[1]));
      for (let i = 0; i < n; i++) out[i] += c;
    } else if (mode === 'derive') {
      // médiane par tranche de 5 min, puis médiane glissante sur la fenêtre de dérive
      const tr = 300, nbT = Math.ceil(n / tr), med = nan(nbT);
      const parT = Array.from({ length: nbT }, () => []);
      for (const [i, d] of diffs) parT[Math.floor(i / tr)].push(d);
      for (let k = 0; k < nbT; k++) if (parT[k].length >= 20) med[k] = mediane(parT[k]);
      const h = Math.max(1, Math.round(o.fenetre_derive_min * 60 / tr / 2)), lisse = nan(nbT);
      for (let k = 0; k < nbT; k++) {
        const v = []; for (let q = Math.max(0, k - h); q <= Math.min(nbT - 1, k + h); q++) if (estNum(med[q])) v.push(med[q]);
        if (v.length) lisse[k] = mediane(v);
      }
      // prolonger aux extrémités, puis interpoler entre centres de tranches
      let pr = -1; for (let k = 0; k < nbT; k++) if (estNum(lisse[k])) { if (pr < 0) for (let q = 0; q < k; q++) lisse[q] = lisse[k]; pr = k; }
      for (let k = pr + 1; k < nbT; k++) lisse[k] = lisse[pr];
      boucherTrous(lisse, 1e9);
      for (let i = 0; i < n; i++) {
        const x = i / tr - 0.5, k = Math.max(0, Math.min(nbT - 1, Math.floor(x))), f = Math.max(0, Math.min(1, x - k));
        const c = k + 1 < nbT ? lisse[k] * (1 - f) + lisse[k + 1] * f : lisse[k];
        out[i] += c;
      }
    } else if (mode === 'depart') {
      let i0 = 0; while (i0 < n && !estNum(altBaro[i0])) i0++;
      const v0 = mediane(altBaro.slice(i0, i0 + 30));
      for (let i = 0; i < n; i++) out[i] += o.altitude_depart - v0;
    }
    return { alt: out, mode };
  }

  /** Dénivelés positif et négatif cumulés, avec hystérésis (m). */
  function denivele(alt, a, b, hyst) {
    let ref = NaN, plus = 0, moins = 0;
    for (let i = a; i < b; i++) {
      const v = alt[i]; if (!estNum(v)) continue;
      if (!estNum(ref)) { ref = v; continue; }
      if (v - ref >= hyst) { plus += v - ref; ref = v; } else if (ref - v >= hyst) { moins += ref - v; ref = v; }
    }
    return { plus, moins };
  }

  /** Analyse complète d'une sortie. */
  function analyser(brut, options, gpx) {
    const o = Object.assign({}, M.DEFAUTS, options || {});
    const avert = brut.avertissements.slice();
    // bornes temporelles
    let tMin = Infinity, tMax = -Infinity;
    if (brut.acc) { tMin = Math.min(tMin, brut.acc.t0 + brut.acc.t[0]); tMax = Math.max(tMax, brut.acc.t0 + brut.acc.t[brut.acc.n - 1]); }
    if (brut.baro) { tMin = Math.min(tMin, brut.baro.t[0]); tMax = Math.max(tMax, brut.baro.t[brut.baro.n - 1]); }
    if (brut.gps) { tMin = Math.min(tMin, brut.gps.t[0]); tMax = Math.max(tMax, brut.gps.t[brut.gps.n - 1]); }
    if (brut.meta && brut.meta.debut_ms) tMin = Math.max(tMin, brut.meta.debut_ms - 60000);
    const t0 = Math.floor(tMin / 1000) * 1000, n = Math.max(1, Math.ceil((tMax - t0) / 1000) + 1);
    o.t0 = t0;

    // 1. accéléromètre
    const A = traiterAcc(brut.acc, brut.acc ? brut.acc.t0 : 0, n, o);
    const pasParSec = new Float64Array(n), impParSec = Array.from({ length: 0 });
    for (let i = 0; i < A.pasT.length; i++) { const k = Math.floor((A.pasT[i] - t0) / 1000); if (k >= 0 && k < n) pasParSec[k]++; }
    const cad = nan(n), imp = nan(n);
    {
      const cum = new Float64Array(n + 1); for (let i = 0; i < n; i++) cum[i + 1] = cum[i] + pasParSec[i];
      for (let i = 0; i < n; i++) {
        if (!(A.couverture[i] > 0.5)) continue;
        const a = Math.max(0, i - 5), b = Math.min(n, i + 5);
        cad[i] = (cum[b] - cum[a]) * 60 / (b - a);
      }
      // impact : médiane des pas dans ±5 s
      let lo = 0, hi = 0;
      for (let i = 0; i < n; i++) {
        const tc = t0 + i * 1000;
        while (lo < A.pasT.length && A.pasT[lo] < tc - 5000) lo++;
        while (hi < A.pasT.length && A.pasT[hi] <= tc + 5000) hi++;
        if (hi - lo >= 3) imp[i] = mediane(A.pasImp.subarray(lo, hi));
      }
    }
    const rms5 = moyenneGlissante(A.rms, 5);
    const regime = new Int8Array(n);
    for (let i = 0; i < n; i++) {
      if (!estNum(rms5[i])) { regime[i] = REGIME.AUCUN; continue; }
      const c = estNum(cad[i]) ? cad[i] : 0;
      if (c < 30 && rms5[i] < o.seuil_arret_g) regime[i] = REGIME.ARRET;
      else if (c >= o.cadence_course || (c >= o.cadence_course_basse && imp[i] >= o.impact_course_g)) regime[i] = REGIME.COURSE;
      else if (c < 30 && rms5[i] < o.seuil_arret_g * 2) regime[i] = REGIME.ARRET;
      else regime[i] = REGIME.MARCHE;
    }
    // lisser le régime (vote majoritaire sur 7 s)
    {
      const r2 = new Int8Array(regime);
      for (let i = 3; i < n - 3; i++) {
        if (regime[i] === 0) continue;
        const v = [0, 0, 0, 0]; for (let q = i - 3; q <= i + 3; q++) v[regime[q]]++;
        let best = regime[i]; for (let k = 1; k < 4; k++) if (v[k] > v[best]) best = k;
        r2[i] = best;
      }
      regime.set(r2);
    }
    const aAcc = !!brut.acc && A.pasT !== undefined && A.couverture.some((c) => c > 0);

    // 2. position : téléphone ou GPX
    let srcPos = o.source_position, posTel = positionsParSeconde(brut.gps, n, t0, o, true), posGpx = null;
    // Les téléphones anciens donnent l'altitude GPS au-dessus de l'ellipsoïde, pas du niveau
    // de la mer : en France, l'écart (ondulation du géoïde) vaut environ 50 m.
    const ellipsoide = brut.gps && !(brut.meta && brut.meta.gps && brut.meta.gps.altitude === 'msl');
    let ondulation = 0;
    if (ellipsoide && posTel.nb) {
      if (estNum(o.ondulation_geoide_m)) ondulation = o.ondulation_geoide_m;
      else {
        let la = NaN, lo = NaN;
        for (let i = 0; i < n; i++) if (estNum(posTel.lat[i])) { la = posTel.lat[i]; lo = posTel.lon[i]; break; }
        if (la > 41 && la < 51.5 && lo > -5.5 && lo < 10) ondulation = 50;
        else avert.push("Altitude GPS du téléphone au-dessus de l'ellipsoïde : l'altitude absolue peut être décalée de quelques dizaines de mètres (réglage « ondulation du géoïde »). Les dénivelés et vitesses verticales ne sont pas touchés.");
      }
      if (ondulation) for (let i = 0; i < n; i++) if (estNum(posTel.altRef[i])) posTel.altRef[i] -= ondulation;
    }
    if (gpx && gpx.n) posGpx = positionsParSeconde(gpx, n, t0, o, false);
    if (srcPos === 'auto') srcPos = posGpx && posGpx.nb > posTel.nb * 1.2 ? 'gpx' : (posTel.nb ? 'telephone' : (posGpx && posGpx.nb ? 'gpx' : 'aucune'));
    const pos = srcPos === 'gpx' && posGpx ? posGpx : posTel;
    if (srcPos === 'gpx' && !posGpx) avert.push('Aucun GPX chargé : position du téléphone utilisée.');
    if (!pos.nb) avert.push('Pas de position GPS : distance, vitesse et pente indisponibles. Les vitesses verticales restent calculées.');

    // 3. altitude
    let altBaro = nan(n), aBaro = false;
    if (brut.baro && brut.baro.n > 10) {
      const somme = new Float64Array(n), cpt = new Float64Array(n);
      for (let i = 0; i < brut.baro.n; i++) {
        const k = Math.floor((brut.baro.t[i] - t0) / 1000), p = brut.baro.p[i];
        if (k >= 0 && k < n && p > 200 && p < 1100) { somme[k] += p; cpt[k]++; }
      }
      for (let k = 0; k < n; k++) if (cpt[k]) altBaro[k] = altitudePression(somme[k] / cpt[k]);
      boucherTrous(altBaro, 120);
      altBaro = moyenneGlissante(moyenneGlissante(altBaro, 5), 5);
      aBaro = true;
    } else avert.push("Pas de baromètre : altitude tirée du GPS (moins précise, lissée sur 30 s).");
    let srcRef = o.source_reference;
    if (srcRef === 'auto') {
      const nbRefTel = posTel.altRef.reduce((s, v) => s + (estNum(v) ? 1 : 0), 0);
      const nbRefGpx = posGpx ? posGpx.altRef.reduce((s, v) => s + (estNum(v) ? 1 : 0), 0) : 0;
      srcRef = nbRefGpx > nbRefTel ? 'gpx' : 'telephone';
    }
    const altRef = srcRef === 'gpx' && posGpx ? posGpx.altRef : posTel.altRef;
    let alt, modeCal = 'aucune';
    if (aBaro) { const c = calerAltitude(altBaro, altRef, o, avert); alt = c.alt; modeCal = c.mode; }
    else {
      alt = boucherTrous(new Float64Array(altRef), 120);
      alt = moyenneGlissante(moyenneGlissante(alt, 31), 15);
      modeCal = 'gps';
    }

    // 4. distance et vitesse horizontale
    const dist = new Float64Array(n), v = nan(n), lat = pos.lat, lon = pos.lon;
    {
      // Distance : intégrale de la vitesse Doppler quand le GPS la donne (pas de cumul du
      // bruit de position), sinon somme des écarts entre positions lissées sur 9 s.
      const nbDop = pos.spd.reduce((s_, x) => s_ + (estNum(x) ? 1 : 0), 0);
      const aDoppler = nbDop > 0.5 * pos.nb;
      const la9 = moyenneGlissante(lat, 9), lo9 = moyenneGlissante(lon, 9);
      let dernier = -1, cumul = 0;
      for (let i = 0; i < n; i++) {
        if (estNum(lat[i])) {
          if (dernier >= 0 && i - dernier <= 120) {
            const arret = regime[i] === REGIME.ARRET && (!estNum(pos.spd[i]) || pos.spd[i] < 0.6);
            let d;
            if (aDoppler && i - dernier === 1 && estNum(pos.spd[i]) && estNum(pos.spd[dernier])) d = (pos.spd[i] + pos.spd[dernier]) / 2;
            else d = haversine(la9[dernier], lo9[dernier], la9[i], lo9[i]);
            if (!arret) cumul += d;
          }
          dernier = i;
        }
        dist[i] = cumul;
      }
      const vDer = nan(n);
      for (let i = 0; i < n; i++) { const a = Math.max(0, i - 4), b = Math.min(n - 1, i + 4); if (estNum(lat[i])) vDer[i] = (dist[b] - dist[a]) / (b - a); }
      for (let i = 0; i < n; i++) {
        let val = aDoppler && estNum(pos.spd[i]) ? pos.spd[i] : vDer[i];
        if (regime[i] === REGIME.ARRET && val < 0.6) val = 0;
        v[i] = val;
      }
    }
    const aPos = pos.nb > 0;

    // 5. vitesse verticale, pente, GAP, longueur de pas
    const vz = nan(n), pente = nan(n), gap = nan(n), lPas = nan(n), dhPas = nan(n);
    const hw = Math.max(1, Math.round(o.fenetre_vz_s / 2));
    for (let i = 0; i < n; i++) {
      const a = Math.max(0, i - hw), b = Math.min(n - 1, i + hw);
      if (b > a && estNum(alt[a]) && estNum(alt[b])) vz[i] = (alt[b] - alt[a]) / (b - a) * 3600;
    }
    if (aPos) {
      const L = o.fenetre_pente_m / 2;
      let a = 0, b = 0;
      for (let i = 0; i < n; i++) {
        if (!estNum(lat[i])) continue;
        while (a < i && dist[a] < dist[i] - L) a++;
        if (b < i) b = i;
        while (b < n - 1 && dist[b] < dist[i] + L) b++;
        const dd = dist[b] - dist[a];
        if (dd >= o.fenetre_pente_m * 0.6 && b - a <= 600 && estNum(alt[a]) && estNum(alt[b])) pente[i] = (alt[b] - alt[a]) / dd;
      }
    }
    for (let i = 0; i < n; i++) {
      if (estNum(v[i]) && estNum(pente[i])) gap[i] = v[i] * coutMinetti(pente[i]) / coutMinetti(0);
      if (estNum(cad[i]) && cad[i] >= 40) {
        if (estNum(v[i])) lPas[i] = v[i] / (cad[i] / 60);
        if (estNum(vz[i])) dhPas[i] = vz[i] / 60 / cad[i] * 100; // cm par pas
      }
    }

    const sec = { n, t0, alt, altBaro, altRef, lat, lon, dist, v, vz, pente, gap, cad, imp, rms: A.rms, regime, lPas, dhPas, pas: pasParSec, couvAcc: A.couverture, inclin: A.inclin };
    const res = {
      version: M.VERSION, options: o, meta: brut.meta || {}, sec,
      pas: { t: A.pasT, imp: A.pasImp },
      sources: { altitude: aBaro ? 'baromètre' : 'GPS', calibration: modeCal, reference: srcRef, position: aPos ? srcPos : 'aucune', fsAcc: A.fs || null, accelerometre: aAcc, gpxNom: gpx ? gpx.nom : null },
      avertissements: avert,
    };
    res.segments = segmenter(res);
    res.totaux = statsPlage(res, 0, n);
    res.totaux.meilleure_vam_10min = meilleureFenetre(alt, 600, 1);
    res.totaux.meilleure_descente_10min = meilleureFenetre(alt, 600, -1);
    res.courbe = courbePente(res);
    res.reperes = (brut.meta && brut.meta.reperes || []).map((r) => ({ t: r.t_ms, i: Math.round((r.t_ms - t0) / 1000), nom: r.nom || r.label || 'Repère' }));
    return res;
  }
  M.analyser = analyser;

  function meilleureFenetre(alt, w, signe) {
    let best = 0, iBest = -1;
    for (let i = 0; i + w < alt.length; i++) {
      if (!estNum(alt[i]) || !estNum(alt[i + w])) continue;
      const d = (alt[i + w] - alt[i]) * signe;
      if (d > best) { best = d; iBest = i; }
    }
    return { valeur_m_h: best / w * 3600 * signe, debut: iBest, duree_s: w };
  }

  /** Statistiques d'une plage de secondes [a, b). */
  function statsPlage(res, a, b) {
    const s = res.sec;
    a = Math.max(0, Math.floor(a)); b = Math.min(s.n, Math.ceil(b));
    if (b <= a) return null;
    let enMvt = 0, tC = 0, tM = 0, tA = 0, tSans = 0, nCad = 0, sCad = 0, sGap = 0, nGap = 0;
    const lp = [], dp = [];
    for (let i = a; i < b; i++) {
      const r = s.regime[i];
      if (r === REGIME.COURSE) tC++; else if (r === REGIME.MARCHE) tM++; else if (r === REGIME.ARRET) tA++; else tSans++;
      if (r !== REGIME.ARRET) {
        enMvt++;
        if (estNum(s.cad[i]) && s.cad[i] >= 40) { sCad += s.cad[i]; nCad++; }
        if (estNum(s.gap[i])) { sGap += s.gap[i]; nGap++; }
        if (estNum(s.lPas[i])) lp.push(s.lPas[i]);
      }
    }
    let nbPas = 0; for (let i = a; i < b; i++) nbPas += s.pas[i];
    const t1 = s.t0 + a * 1000, t2 = s.t0 + b * 1000;
    const imps = [];
    for (let i = 0; i < res.pas.t.length; i++) if (res.pas.t[i] >= t1 && res.pas.t[i] < t2) imps.push(res.pas.imp[i]);
    let ia = a, ib = b - 1;
    while (ia < ib && !estNum(s.alt[ia])) ia++;
    while (ib > ia && !estNum(s.alt[ib])) ib--;
    const dh = estNum(s.alt[ia]) && estNum(s.alt[ib]) ? s.alt[ib] - s.alt[ia] : NaN;
    const dn = denivele(s.alt, a, b, 1);
    const d = s.dist[b - 1] - s.dist[a];
    const duree = b - a;
    let aMin = Infinity, aMax = -Infinity;
    for (let i = a; i < b; i++) if (estNum(s.alt[i])) { aMin = Math.min(aMin, s.alt[i]); aMax = Math.max(aMax, s.alt[i]); }
    const pentes = []; for (let i = a; i < b; i++) if (estNum(s.pente[i])) pentes.push(s.pente[i]);
    const enMvtD = Math.max(1, enMvt);
    return {
      debut: a, fin: b, duree_s: duree, mouvement_s: enMvt,
      distance_m: d, km_debut: s.dist[a] / 1000, km_fin: s.dist[b - 1] / 1000,
      alt_debut: s.alt[ia], alt_fin: s.alt[ib], alt_min: aMin, alt_max: aMax,
      dh_m: dh, dplus_m: dn.plus, dmoins_m: dn.moins,
      pente_moy: d > 20 ? dh / d : NaN, pente_p90: quantile(pentes, 0.9), pente_p10: quantile(pentes, 0.1),
      vz_m_h: dh / duree * 3600, vz_mvt_m_h: dh / enMvtD * 3600,
      vitesse_m_s: d / enMvtD, vitesse_globale_m_s: d / duree,
      gap_m_s: nGap ? sGap / nGap : NaN,
      cadence: nCad ? sCad / nCad : NaN, nb_pas: nbPas,
      long_pas_m: mediane(lp), dh_par_pas_cm: nbPas > 0 && estNum(dh) ? dh / nbPas * 100 : NaN,
      impact_med_g: mediane(imps), impact_p95_g: quantile(imps, 0.95),
      part_course: tC / duree, part_marche: tM / duree, part_arret: tA / duree, part_sans: tSans / duree,
    };
  }
  M.statsPlage = statsPlage;

  /** Découpe en montées (+1), plats (0) et descentes (−1). */
  function segmenter(res) {
    const s = res.sec, o = res.options, n = s.n;
    const lab = new Int8Array(n);
    for (let i = 0; i < n; i++) {
      if (estNum(s.pente[i])) lab[i] = s.pente[i] >= o.seuil_pente ? 1 : (s.pente[i] <= -o.seuil_pente ? -1 : 0);
      else if (estNum(s.vz[i]) && s.regime[i] !== REGIME.ARRET) lab[i] = s.vz[i] >= o.seuil_vz ? 1 : (s.vz[i] <= -o.seuil_vz ? -1 : 0);
      else lab[i] = i > 0 ? lab[i - 1] : 0;
    }
    let runs = [];
    for (let i = 0; i < n;) { let j = i; while (j < n && lab[j] === lab[i]) j++; runs.push({ l: lab[i], a: i, b: j }); i = j; }
    const fusionner = () => {
      const r = [];
      for (const x of runs) { const p = r[r.length - 1]; if (p && p.l === x.l) p.b = x.b; else r.push({ ...x }); }
      runs = r;
    };
    const absorber = (min) => {
      while (runs.length > 1) {
        let k = -1, dmin = Infinity;
        runs.forEach((x, i) => { const d = x.b - x.a; if (d < min && d < dmin) { dmin = d; k = i; } });
        if (k < 0) break;
        const g = runs[k - 1], dr = runs[k + 1];
        const cible = !g ? dr : !dr ? g : ((g.b - g.a) >= (dr.b - dr.a) ? g : dr);
        runs[k].l = cible.l; fusionner();
      }
    };
    const dh = (x) => {
      let a = x.a, b = x.b - 1;
      while (a < b && !estNum(s.alt[a])) a++;
      while (b > a && !estNum(s.alt[b])) b--;
      return estNum(s.alt[a]) && estNum(s.alt[b]) ? s.alt[b] - s.alt[a] : 0;
    };
    absorber(o.duree_min_s);
    for (const x of runs) if (x.l !== 0 && dh(x) * x.l < o.denivele_min_m) x.l = 0;
    fusionner();
    absorber(o.duree_min_s);
    for (const x of runs) if (x.l !== 0 && dh(x) * x.l < o.denivele_min_m) x.l = 0;
    fusionner();
    // frontières placées sur les vrais sommets et creux (±90 s)
    for (let k = 0; k + 1 < runs.length; k++) {
      const A = runs[k], B = runs[k + 1];
      const chercheMax = A.l === 1 || B.l === -1;
      const lo = Math.max(A.a + 1, B.a - 90), hi = Math.min(B.b - 1, B.a + 90);
      let best = B.a, bv = chercheMax ? -Infinity : Infinity;
      for (let i = lo; i <= hi; i++) {
        const v = s.alt[i]; if (!estNum(v)) continue;
        if (chercheMax ? v > bv : v < bv) { bv = v; best = i; }
      }
      // à côté d'un plat, la montée (ou descente) s'arrête dès qu'on atteint le sommet
      // (ou le creux) à 1,5 m près, et non au point le plus haut du plateau, bruité
      if (estNum(bv) && (A.l === 0) !== (B.l === 0)) {
        const proche = (i) => estNum(s.alt[i]) && (chercheMax ? s.alt[i] >= bv - 1.5 : s.alt[i] <= bv + 1.5);
        if (A.l !== 0) { for (let i = lo; i <= best; i++) if (proche(i)) { best = i; break; } }
        else { for (let i = hi; i >= best; i--) if (proche(i)) { best = i; break; } }
      }
      A.b = best; B.a = best;
    }
    runs = runs.filter((x) => x.b > x.a);
    return runs.map((x, k) => Object.assign({ n: k + 1, type: x.l === 1 ? 'montée' : x.l === -1 ? 'descente' : 'plat', signe: x.l }, statsPlage(res, x.a, x.b)));
  }
  M.segmenter = segmenter;

  /** Vitesse selon la pente, par classes, sur la sortie entière et par parties (fatigue). */
  function courbePente(res) {
    const s = res.sec, o = res.options, pas = o.pas_classe_pente, nb = Math.round(0.8 / pas) + 1;
    const centre = (k) => -0.4 + k * pas;
    const parties = Math.max(1, o.parties | 0);
    let i0 = 0, i1 = s.n - 1;
    while (i0 < s.n && s.regime[i0] === 0 && !estNum(s.v[i0])) i0++;
    while (i1 > i0 && s.regime[i1] === 0 && !estNum(s.v[i1])) i1--;
    const span = Math.max(1, i1 - i0 + 1);
    const mk = () => Array.from({ length: nb }, () => ({ v: [], vz: [], cad: [], gap: [], course: 0, n: 0 }));
    const tout = mk(), parts = Array.from({ length: parties }, mk);
    for (let i = 0; i < s.n; i++) {
      if (!estNum(s.pente[i]) || s.regime[i] === REGIME.ARRET || !estNum(s.v[i]) || s.v[i] < 0.3) continue;
      const k = Math.round((Math.max(-0.4, Math.min(0.4, s.pente[i])) + 0.4) / pas);
      const p = Math.min(parties - 1, Math.floor((i - i0) / span * parties));
      for (const c of [tout[k], parts[p][k]]) {
        c.v.push(s.v[i]); if (estNum(s.vz[i])) c.vz.push(s.vz[i]); if (estNum(s.cad[i])) c.cad.push(s.cad[i]); if (estNum(s.gap[i])) c.gap.push(s.gap[i]);
        if (s.regime[i] === REGIME.COURSE) c.course++; c.n++;
      }
    }
    const resume = (cl) => cl.map((c, k) => ({
      pente: centre(k), n: c.n,
      v_med: mediane(c.v), v_q1: quantile(c.v, 0.25), v_q3: quantile(c.v, 0.75),
      vz_med: mediane(c.vz), vz_q1: quantile(c.vz, 0.25), vz_q3: quantile(c.vz, 0.75),
      cad_med: mediane(c.cad), gap_med: mediane(c.gap), part_course: c.n ? c.course / c.n : NaN,
    }));
    return { pas, tout: resume(tout), parties: parts.map(resume) };
  }
  M.courbePente = courbePente;

  /* ------------------------------------------------------------- exports */

  function f(v, d) { return estNum(v) ? (+v).toFixed(d) : ''; }
  function heure(ms) { const d = new Date(ms); return d.toLocaleTimeString('fr-FR', { hour12: false }); }
  M.heure = heure;

  function csvSegments(res) {
    const L = ['n;type;debut;fin;duree_s;mouvement_s;km_debut;distance_m;alt_debut_m;alt_fin_m;dh_m;dplus_m;dmoins_m;pente_moy_pct;pente_p90_pct;vz_m_h;vz_mouvement_m_h;vitesse_km_h;gap_km_h;cadence_pas_min;nb_pas;longueur_pas_m;dh_par_pas_cm;impact_med_g;impact_p95_g;part_course_pct;part_marche_pct;part_arret_pct'];
    for (const g of res.segments) {
      L.push([g.n, g.type, heure(res.sec.t0 + g.debut * 1000), heure(res.sec.t0 + g.fin * 1000), g.duree_s, g.mouvement_s, f(g.km_debut, 3), f(g.distance_m, 0),
        f(g.alt_debut, 1), f(g.alt_fin, 1), f(g.dh_m, 1), f(g.dplus_m, 0), f(g.dmoins_m, 0), f(g.pente_moy * 100, 1), f(g.pente_p90 * 100, 1),
        f(g.vz_m_h, 0), f(g.vz_mvt_m_h, 0), f(g.vitesse_m_s * 3.6, 2), f(g.gap_m_s * 3.6, 2), f(g.cadence, 0), g.nb_pas, f(g.long_pas_m, 2), f(g.dh_par_pas_cm, 1),
        f(g.impact_med_g, 2), f(g.impact_p95_g, 2), f(g.part_course * 100, 0), f(g.part_marche * 100, 0), f(g.part_arret * 100, 0)].join(';').replace(/\./g, ','));
    }
    return '\ufeff' + L.join('\r\n');
  }
  M.csvSegments = csvSegments;

  function csvSecondes(res) {
    const s = res.sec;
    const L = ['heure;t_s;distance_m;lat;lon;altitude_m;altitude_baro_brute_m;vitesse_km_h;vitesse_verticale_m_h;pente_pct;gap_km_h;cadence_pas_min;pas;impact_g;agitation_g;allure;longueur_pas_m;dh_par_pas_cm'];
    for (let i = 0; i < s.n; i++) {
      L.push([heure(s.t0 + i * 1000), i, f(s.dist[i], 1), f(s.lat[i], 6), f(s.lon[i], 6), f(s.alt[i], 2), f(s.altBaro[i], 2), f(s.v[i] * 3.6, 2), f(s.vz[i], 0),
        f(s.pente[i] * 100, 1), f(s.gap[i] * 3.6, 2), f(s.cad[i], 0), s.pas[i], f(s.imp[i], 2), f(s.rms[i], 3), M.NOM_REGIME[s.regime[i]], f(s.lPas[i], 2), f(s.dhPas[i], 1)]
        .join(';').replace(/(\d)\.(\d)/g, '$1,$2'));
    }
    return '\ufeff' + L.join('\r\n');
  }
  M.csvSecondes = csvSecondes;

  function gpx(res) {
    const s = res.sec, L = [];
    L.push('<?xml version="1.0" encoding="UTF-8"?>');
    L.push('<gpx version="1.1" creator="TrailPoche" xmlns="http://www.topografix.com/GPX/1/1"><trk><name>TrailPoche ' + new Date(s.t0).toISOString().slice(0, 16).replace('T', ' ') + '</name><trkseg>');
    for (let i = 0; i < s.n; i++) {
      if (!estNum(s.lat[i])) continue;
      L.push('<trkpt lat="' + s.lat[i].toFixed(7) + '" lon="' + s.lon[i].toFixed(7) + '">' + (estNum(s.alt[i]) ? '<ele>' + s.alt[i].toFixed(1) + '</ele>' : '') + '<time>' + new Date(s.t0 + i * 1000).toISOString().replace('.000', '') + '</time></trkpt>');
    }
    L.push('</trkseg></trk></gpx>');
    return L.join('\n');
  }
  M.gpx = gpx;

  racine.TrailMoteur = M;
  if (typeof module !== 'undefined' && module.exports) module.exports = M;
})(typeof globalThis !== 'undefined' ? globalThis : this);
