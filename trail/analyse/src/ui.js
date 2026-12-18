/* TrailPoche · interface de la page d'analyse (PC et vue intégrée de l'appli). */
(function () {
  'use strict';
  const M = window.TrailMoteur;
  const $ = (s) => document.querySelector(s);
  const $$ = (s) => Array.from(document.querySelectorAll(s));
  const estNum = (v) => typeof v === 'number' && isFinite(v);
  const ANDROID = window.TrailPocheAndroid || null;
  const COUL = { 'montée': '#d9480f', descente: '#1c6fb8', plat: '#8f9893', course: '#2b8a3e', marche: '#e8a317', arret: '#adb5bd' };
  const COUL_REGIME = [null, COUL.arret, COUL.marche, COUL.course];

  const etat = {
    sorties: [],            // {nom, brut, gpx, res, options}
    courante: -1,
    axe: 'temps',
    allure: false,
    graphes: [],
    vueX: null,             // [min, max] en indices de secondes
    carte: null,
    curseurCarte: null,
  };
  let options = Object.assign({}, M.DEFAUTS);
  try { const o = JSON.parse(localStorage.getItem('trailpoche-options') || 'null'); if (o) Object.assign(options, o); } catch (e) { /* stockage indisponible */ }

  /* ------------------------------------------------------------ format */
  const fx = (v, d = 0) => estNum(v) ? v.toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d }) : '–';
  function duree(s) {
    if (!estNum(s)) return '–';
    s = Math.round(s); const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60), sec = s % 60;
    return h ? `${h} h ${String(m).padStart(2, '0')}` : `${m} min ${String(sec).padStart(2, '0')}`;
  }
  function allure(vms) {
    if (!estNum(vms) || vms < 0.3) return '–';
    const spk = 1000 / vms, m = Math.floor(spk / 60), s = Math.round(spk % 60);
    return `${m}:${String(s === 60 ? 0 : s).padStart(2, '0')}`;
  }
  const kmh = (v) => fx(v * 3.6, 1);
  function heure(ms) { return new Date(ms).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit', second: '2-digit' }); }
  function dateLongue(ms) { return new Date(ms).toLocaleDateString('fr-FR', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }); }
  const NOMS_EMPL = { poche_arriere: 'poche arrière', sac_poitrine: 'sac (poitrine)', poche_avant: 'poche avant', ceinture: 'ceinture', main: 'à la main', autre: 'autre' };

  function attente(txt) { $('#attente').classList.toggle('hidden', !txt); if (txt) $('#attente-txt').textContent = txt; }
  const pause = () => new Promise((r) => setTimeout(r, 30));

  /* ---------------------------------------------------------- chargement */
  async function lireFichiers(liste) {
    const out = [];
    for (const f of liste) out.push({ nom: f.name, donnees: new Uint8Array(await f.arrayBuffer()) });
    return out;
  }

  async function ouvrir(fichiers, nom) {
    attente('Lecture des fichiers…'); await pause();
    try {
      const gpxF = fichiers.filter((f) => /\.gpx$/i.test(f.nom));
      const autres = fichiers.filter((f) => !/\.gpx$/i.test(f.nom));
      // un ZIP par sortie ; des fichiers isolés forment une seule sortie
      const groupes = [];
      const zips = autres.filter((f) => /\.zip$/i.test(f.nom)), isoles = autres.filter((f) => !/\.zip$/i.test(f.nom));
      for (const z of zips) groupes.push({ nom: z.nom.replace(/\.zip$/i, ''), fichiers: [z] });
      if (isoles.length) groupes.push({ nom: nom || 'Sortie', fichiers: isoles });
      if (!groupes.length && gpxF.length && etat.courante >= 0) { await ajouterGpx(gpxF[0]); return; }
      for (const g of groupes) {
        attente(`Lecture de ${g.nom}…`); await pause();
        const brut = await M.chargerSortie(g.fichiers);
        const gpx = gpxF.length ? M.lireGpx(new TextDecoder().decode(gpxF[0].donnees)) : null;
        attente('Analyse…'); await pause();
        const res = M.analyser(brut, options, gpx);
        const titre = brut.meta && brut.meta.debut_ms ? dateLongue(brut.meta.debut_ms) + ' · ' + heure(brut.meta.debut_ms).slice(0, 5) : g.nom;
        etat.sorties.push({ nom: titre, brut, gpx, res });
      }
      majChoix();
      afficher(etat.sorties.length - 1);
    } catch (e) {
      console.error(e);
      $('#etat').textContent = 'Impossible de lire ces fichiers : ' + e.message;
      $('#accueil').classList.remove('hidden');
    } finally { attente(null); }
  }

  async function ajouterGpx(f) {
    const s = etat.sorties[etat.courante]; if (!s) return;
    attente('Couplage avec le GPX…'); await pause();
    s.gpx = M.lireGpx(new TextDecoder().decode(f.donnees));
    s.res = M.analyser(s.brut, options, s.gpx);
    attente(null);
    afficher(etat.courante);
  }

  function majChoix() {
    const sel = $('#choix-sortie');
    sel.innerHTML = etat.sorties.map((s, i) => `<option value="${i}">${s.nom}</option>`).join('');
    sel.classList.toggle('hidden', etat.sorties.length < 2);
  }

  /* ---------------------------------------------------------- affichage */
  function afficher(i) {
    etat.courante = i; $('#choix-sortie').value = String(i);
    const res = etat.sorties[i].res;
    $('#accueil').classList.add('hidden'); $('#vue').classList.remove('hidden');
    etat.vueX = null;
    titre(res); tuiles(res); sources(res);
    construireGraphes(res);
    tableSegments(res);
    if (!$('#o-pente').classList.contains('hidden')) graphePente();
    if (etat.carte) dessinerCarte();
    formReglages();
    infosTechniques(res);
  }

  function titre(res) {
    const m = res.meta || {};
    const t = m.debut_ms || res.sec.t0;
    $('#titre-sortie').innerHTML = `${dateLongue(t)} <span class="meta">départ ${heure(t).slice(0, 5)}${m.emplacement ? ' · téléphone : ' + (NOMS_EMPL[m.emplacement] || m.emplacement) : ''}${m.appareil ? ' · ' + [m.appareil.fabricant, m.appareil.modele].filter(Boolean).join(' ') : ''}</span>`;
  }

  function tuiles(res) {
    const T = res.totaux, aPos = res.sources.position !== 'aucune';
    const items = [
      ['Durée', duree(T.duree_s)], ['En mouvement', duree(T.mouvement_s)],
      aPos ? ['Distance', fx(T.distance_m / 1000, 2) + ' km'] : null,
      ['D+', fx(T.dplus_m) + ' m'], ['D−', fx(T.dmoins_m) + ' m'],
      ['Altitude max', fx(T.alt_max) + ' m'],
      aPos ? ['Vitesse en mouvement', kmh(T.vitesse_m_s) + ' km/h'] : null,
      aPos ? ['GAP (équivalent plat)', allure(T.gap_m_s) + ' /km'] : null,
      ['Meilleure montée 10 min', fx(T.meilleure_vam_10min.valeur_m_h) + ' m/h'],
      ['Meilleure descente 10 min', fx(-T.meilleure_descente_10min.valeur_m_h) + ' m/h'],
      ['Cadence moyenne', fx(T.cadence) + ' pas/min'], ['Pas', fx(T.nb_pas)],
    ].filter(Boolean);
    let h = items.map(([l, v]) => `<div class="tuile"><div class="v">${v}</div><div class="l">${l}</div></div>`).join('');
    h += `<div class="tuile"><div class="l">course ${fx(T.part_course * 100)} % · marche ${fx(T.part_marche * 100)} % · arrêt ${fx(T.part_arret * 100)} %</div>
      <div class="barre-regime"><span style="width:${T.part_course * 100}%;background:${COUL.course}"></span><span style="width:${T.part_marche * 100}%;background:${COUL.marche}"></span><span style="width:${T.part_arret * 100}%;background:${COUL.arret}"></span></div></div>`;
    $('#tuiles').innerHTML = h;
  }

  function sources(res) {
    const s = res.sources;
    const cal = { derive: 'recalé sur le GPS (dérive météo corrigée)', constante: 'recalé sur le GPS (décalage constant)', depart: "recalé sur l'altitude de départ", aucune: 'non recalé (atmosphère standard)', gps: 'GPS seul' }[s.calibration] || s.calibration;
    const ref = s.reference === 'gpx' ? ' via le GPX' : '';
    const pos = { telephone: 'GPS du téléphone', gpx: 'GPX ' + (s.gpxNom || ''), aucune: 'aucune' }[s.position] || s.position;
    let h = `Altitude : ${s.altitude}, ${cal}${s.calibration === 'derive' || s.calibration === 'constante' ? ref : ''} · Position : ${pos} · Accéléromètre : ${s.accelerometre ? s.fsAcc + ' Hz' : 'absent'}`;
    for (const a of res.avertissements) h += `<span class="avert">⚠ ${a}</span>`;
    $('#sources').innerHTML = h;
  }

  /* ------------------------------------------------------------ graphes */
  function xDe(res, i) { return etat.axe === 'temps' ? res.sec.t0 / 1000 + i : res.sec.dist[i] / 1000; }
  function indiceDe(res, x) {
    const s = res.sec;
    if (etat.axe === 'temps') return Math.round(x - s.t0 / 1000);
    let lo = 0, hi = s.n - 1; const d = x * 1000;
    while (lo < hi) { const m = (lo + hi) >> 1; if (s.dist[m] < d) lo = m + 1; else hi = m; }
    return lo;
  }

  function largeur() { return Math.max(320, $('#graphes').clientWidth || $('#vue').clientWidth - 30); }

  function construireGraphes(res) {
    for (const g of etat.graphes) g.u.destroy();
    etat.graphes = [];
    const cont = $('#graphes'); cont.innerHTML = '';
    const s = res.sec, n = s.n;
    const xs = new Float64Array(n); for (let i = 0; i < n; i++) xs[i] = xDe(res, i);
    const nanSi = (a, f) => Array.from(a, (v, i) => (estNum(v) && (!f || f(i)) ? v : null));
    const aPos = res.sources.position !== 'aucune';
    const vit = etat.allure ? Array.from(s.v, (v) => (estNum(v) && v > 0.5 ? 1000 / v / 60 : null)) : Array.from(s.v, (v) => (estNum(v) ? v * 3.6 : null));
    const gap = etat.allure ? Array.from(s.gap, (v) => (estNum(v) && v > 0.5 ? 1000 / v / 60 : null)) : Array.from(s.gap, (v) => (estNum(v) ? v * 3.6 : null));
    const enMvt = (i) => s.regime[i] !== 1;
    const defs = [
      { id: 'alt', titre: 'Altitude (m)', h: 210, series: [{ label: 'Altitude', stroke: '#2f3a36', width: 1.6, fill: 'rgba(47,58,54,.07)', data: nanSi(s.alt) }], bandes: true, reperes: true, fmt: (v) => fx(v, 1) + ' m' },
      { id: 'vz', titre: 'Vitesse verticale (m/h)', h: 150, series: [{ label: 'Vitesse verticale', stroke: '#7b3fa0', width: 1.3, data: nanSi(s.vz) }], zero: true, fmt: (v) => fx(v) + ' m/h' },
      aPos ? { id: 'v', titre: etat.allure ? 'Allure (min/km)' : 'Vitesse (km/h)', h: 150, inverse: etat.allure, series: [
        { label: 'Vitesse', stroke: '#1f5e4b', width: 1.3, data: vit, fmt: (v) => etat.allure ? allure(1000 / v / 60) + ' /km' : fx(v, 1) + ' km/h' },
        { label: 'GAP', stroke: '#e07a3a', width: 1, dash: [4, 3], data: gap, fmt: (v) => etat.allure ? allure(1000 / v / 60) + ' /km' : fx(v, 1) + ' km/h' }] } : null,
      aPos ? { id: 'pente', titre: 'Pente (%)', h: 130, series: [{ label: 'Pente', stroke: '#9c6b1f', width: 1.2, data: Array.from(s.pente, (v) => (estNum(v) ? v * 100 : null)) }], zero: true, fmt: (v) => fx(v, 1) + ' %' } : null,
      { id: 'cad', titre: 'Cadence (pas/min) · bande : course, marche, arrêt', h: 140, regime: true, series: [{ label: 'Cadence', stroke: '#2b6c8a', width: 1.2, data: nanSi(s.cad, enMvt) }], fmt: (v) => fx(v) + ' pas/min' },
      res.sources.accelerometre ? { id: 'imp', titre: 'Impact vertical au pas (g, médiane sur 10 s)', h: 120, series: [{ label: 'Impact', stroke: '#b23a48', width: 1.1, data: nanSi(s.imp, enMvt) }], fmt: (v) => fx(v, 2) + ' g' } : null,
    ].filter(Boolean);
    const sync = uPlot.sync('trailpoche');
    let propage = false;
    const runsRegime = [];
    for (let i = 0; i < n;) { let j = i; while (j < n && s.regime[j] === s.regime[i]) j++; runsRegime.push([i, j, s.regime[i]]); i = j; }
    const W = largeur();
    for (const d of defs) {
      const div = document.createElement('div'); div.className = 'graphe';
      div.innerHTML = `<div class="titre">${d.titre}</div>`; cont.appendChild(div);
      const opts = {
        width: W, height: d.h,
        cursor: { sync: { key: sync.key }, drag: { x: true, y: false, setScale: true }, points: { size: 5 } },
        legend: { show: true, live: true },
        scales: { x: { time: etat.axe === 'temps' }, y: d.inverse ? { dir: -1 } : {} },
        axes: [
          { stroke: '#5c6662', grid: { stroke: '#eceeeb' }, ticks: { stroke: '#dfe3df' }, values: etat.axe === 'distance' ? (u, vals) => vals.map((v) => fx(v, v % 1 ? 1 : 0) + ' km') : (u, vals) => vals.map((v) => heure(v * 1000).slice(0, 5)) },
          { stroke: '#5c6662', grid: { stroke: '#eceeeb' }, ticks: { stroke: '#dfe3df' }, size: 52 },
        ],
        series: [{ label: etat.axe === 'temps' ? 'Heure' : 'Distance', value: (u, v) => v == null ? '–' : etat.axe === 'temps' ? heure(v * 1000) : fx(v, 2) + ' km' }]
          .concat(d.series.map((se) => ({ label: se.label, stroke: se.stroke, width: se.width, fill: se.fill, dash: se.dash, spanGaps: false, points: { show: false },
            value: (u, v) => v == null ? '–' : (se.fmt || d.fmt)(v) }))),
        hooks: {
          drawClear: [(u) => {
            const ctx = u.ctx, { left, top, width, height } = u.bbox;
            ctx.save(); ctx.beginPath(); ctx.rect(left, top, width, height); ctx.clip();
            if (d.bandes) for (const g of res.segments) {
              if (g.type === 'plat') continue;
              const x1 = u.valToPos(xs[g.debut], 'x', true), x2 = u.valToPos(xs[Math.min(n - 1, g.fin - 1)], 'x', true);
              ctx.fillStyle = g.type === 'montée' ? 'rgba(217,72,15,.10)' : 'rgba(28,111,184,.10)';
              ctx.fillRect(x1, top, Math.max(1, x2 - x1), height);
            }
            if (d.zero) { const y0 = u.valToPos(0, 'y', true); ctx.strokeStyle = '#c9cfca'; ctx.lineWidth = 1; ctx.beginPath(); ctx.moveTo(left, y0); ctx.lineTo(left + width, y0); ctx.stroke(); }
            ctx.restore();
          }],
          draw: [(u) => {
            const ctx = u.ctx, { left, top, width, height } = u.bbox;
            ctx.save(); ctx.beginPath(); ctx.rect(left, top, width, height); ctx.clip();
            if (d.regime) {
              const hb = 7 * devicePixelRatio;
              for (const [a, b, r] of runsRegime) {
                if (!COUL_REGIME[r]) continue;
                const x1 = u.valToPos(xs[a], 'x', true), x2 = u.valToPos(xs[Math.min(n - 1, b)], 'x', true);
                if (x2 < left || x1 > left + width) continue;
                ctx.fillStyle = COUL_REGIME[r]; ctx.fillRect(x1, top + height - hb, Math.max(1, x2 - x1), hb);
              }
            }
            if (d.reperes) for (const r of res.reperes) {
              if (r.i < 0 || r.i >= n) continue;
              const x = u.valToPos(xs[r.i], 'x', true);
              ctx.strokeStyle = '#17322a'; ctx.setLineDash([4, 4]); ctx.lineWidth = 1.2 * devicePixelRatio;
              ctx.beginPath(); ctx.moveTo(x, top); ctx.lineTo(x, top + height); ctx.stroke(); ctx.setLineDash([]);
              ctx.fillStyle = '#17322a'; ctx.font = `${11 * devicePixelRatio}px system-ui`; ctx.fillText(r.nom, x + 4, top + 12 * devicePixelRatio);
            }
            ctx.restore();
          }],
          setScale: [(u, cle) => {
            if (cle !== 'x' || propage) return;
            propage = true;
            const { min, max } = u.scales.x;
            for (const g of etat.graphes) if (g.u !== u) g.u.setScale('x', { min, max });
            propage = false;
            const f = etat.selForcee, tol = Math.abs(max - min) * 1e-6 + 1e-9;
            if (f && Math.abs(min - f.xmin) <= tol && Math.abs(max - f.xmax) <= tol) etat.vueX = [f.a, f.b];
            else { etat.selForcee = null; etat.titreSel = null; etat.vueX = [Math.max(0, indiceDe(res, min)), Math.min(n, indiceDe(res, max) + 1)]; }
            statsSelection(res);
          }],
          setCursor: [(u) => {
            const i = u.cursor.idx;
            if (i == null || !etat.carte || !etat.curseurCarte) return;
            if (estNum(s.lat[i])) etat.curseurCarte.setLatLng([s.lat[i], s.lon[i]]);
          }],
        },
      };
      const donnees = [xs].concat(d.series.map((se) => se.data));
      const u = new uPlot(opts, donnees, div);
      u.over.addEventListener('dblclick', () => zoomTout());
      etat.graphes.push({ u, d });
    }
    statsSelection(res);
  }

  function zoomTout() {
    const res = etat.sorties[etat.courante].res;
    const xs0 = xDe(res, 0), xs1 = xDe(res, res.sec.n - 1);
    for (const g of etat.graphes) g.u.setScale('x', { min: xs0, max: xs1 });
    etat.vueX = null; etat.titreSel = null; statsSelection(res);
  }

  function zoomSur(a, b) {
    const res = etat.sorties[etat.courante].res;
    const marge = Math.max(30, Math.round((b - a) * 0.08));
    const i0 = Math.max(0, a - marge), i1 = Math.min(res.sec.n - 1, b + marge);
    if (etat.selForcee) { etat.selForcee.xmin = xDe(res, i0); etat.selForcee.xmax = xDe(res, i1); }
    etat.graphes[0] && etat.graphes[0].u.setScale('x', { min: xDe(res, i0), max: xDe(res, i1) });
    etat.vueX = [a, b]; statsSelection(res, true);
  }
  function zoomSegment(g) {
    etat.selForcee = { a: g.debut, b: g.fin }; etat.titreSel = `${g.type === 'montée' ? 'Montée' : g.type === 'descente' ? 'Descente' : 'Plat'} n° ${g.n}`;
    zoomSur(g.debut, g.fin);
  }

  function statsSelection(res, exact) {
    const [a, b] = etat.vueX || [0, res.sec.n];
    const st = M.statsPlage(res, a, b);
    if (!st) { $('#selection').innerHTML = ''; return; }
    const aPos = res.sources.position !== 'aucune';
    const t1 = res.sec.t0 + a * 1000, t2 = res.sec.t0 + b * 1000;
    $('#selection').innerHTML = `<span class="grp"><b>${etat.titreSel || (etat.vueX ? 'Zone affichée' : 'Sortie entière')}</b> ${heure(t1).slice(0, 5)} → ${heure(t2).slice(0, 5)} (${duree(st.duree_s)})</span>` +
      (aPos ? `<span class="grp">${fx(st.distance_m / 1000, 2)} km · ${fx(st.pente_moy * 100, 1)} %</span>` : '') +
      `<span class="grp">Δh <b>${fx(st.dh_m)} m</b> (D+ ${fx(st.dplus_m)} / D− ${fx(st.dmoins_m)})</span>` +
      `<span class="grp">vitesse verticale <b>${fx(st.vz_m_h)} m/h</b> (en mouvement ${fx(st.vz_mvt_m_h)})</span>` +
      (aPos ? `<span class="grp">vitesse <b>${kmh(st.vitesse_m_s)} km/h</b> (${allure(st.vitesse_m_s)} /km) · GAP ${allure(st.gap_m_s)} /km</span>` : '') +
      `<span class="grp">cadence ${fx(st.cadence)} · ${aPos ? 'pas ' + fx(st.long_pas_m, 2) + ' m · ' : ''}${fx(st.dh_par_pas_cm, 1)} cm de dénivelé par pas</span>` +
      `<span class="grp">course ${fx(st.part_course * 100)} % · marche ${fx(st.part_marche * 100)} % · arrêt ${fx(st.part_arret * 100)} % · impact ${fx(st.impact_med_g, 2)} g (p95 ${fx(st.impact_p95_g, 2)})</span>`;
  }

  /* ------------------------------------------------------------ segments */
  let tri = { cle: 'n', sens: 1 };
  const COLS = [
    ['n', 'N°', (g) => g.n], ['type', 'Type', (g) => `<span class="pastille ${g.type}">${g.type}</span>`, (g) => g.type],
    ['debut', 'Départ', (g, r) => heure(r.sec.t0 + g.debut * 1000).slice(0, 5), (g) => g.debut],
    ['km_debut', 'km', (g) => fx(g.km_debut, 2)], ['duree_s', 'Durée', (g) => duree(g.duree_s)],
    ['distance_m', 'Dist. (m)', (g) => fx(g.distance_m)], ['dh_m', 'Δh (m)', (g) => fx(g.dh_m)],
    ['pente_moy', 'Pente moy.', (g) => fx(g.pente_moy * 100, 1) + ' %'], ['pente_max', 'Pente p90', (g) => fx((g.signe < 0 ? g.pente_p10 : g.pente_p90) * 100, 1) + ' %', (g) => g.signe < 0 ? g.pente_p10 : g.pente_p90],
    ['vz_m_h', 'V. vert. (m/h)', (g) => fx(g.vz_m_h)], ['vz_mvt_m_h', 'V. vert. mvt', (g) => fx(g.vz_mvt_m_h)],
    ['vitesse_m_s', 'km/h', (g) => kmh(g.vitesse_m_s)], ['allure', 'Allure', (g) => allure(g.vitesse_m_s), (g) => -g.vitesse_m_s],
    ['gap_m_s', 'GAP', (g) => allure(g.gap_m_s), (g) => -g.gap_m_s],
    ['cadence', 'Cadence', (g) => fx(g.cadence)], ['long_pas_m', 'Pas (m)', (g) => fx(g.long_pas_m, 2)],
    ['dh_par_pas_cm', 'cm/pas', (g) => fx(g.dh_par_pas_cm, 1)],
    ['impact_med_g', 'Impact (g)', (g) => fx(g.impact_med_g, 2)], ['impact_p95_g', 'Impact p95', (g) => fx(g.impact_p95_g, 2)],
    ['part_course', 'Allure', (g) => `<span class="mini-regime" title="course ${fx(g.part_course * 100)} %, marche ${fx(g.part_marche * 100)} %, arrêt ${fx(g.part_arret * 100)} %"><span style="width:${g.part_course * 100}%;background:${COUL.course}"></span><span style="width:${g.part_marche * 100}%;background:${COUL.marche}"></span><span style="width:${g.part_arret * 100}%;background:${COUL.arret}"></span></span> ${fx(g.part_course * 100)} %`],
  ];
  function tableSegments(res) {
    const types = $$('.f-type').filter((c) => c.checked).map((c) => c.value);
    const aPos = res.sources.position !== 'aucune';
    const cols = COLS.filter((c) => aPos || !['km_debut', 'distance_m', 'pente_moy', 'pente_max', 'vitesse_m_s', 'allure', 'gap_m_s', 'long_pas_m'].includes(c[0]));
    const col = COLS.find((c) => c[0] === tri.cle);
    const cleTri = col[3] || ((g) => g[tri.cle]);
    const lignes = res.segments.filter((g) => types.includes(g.type)).slice().sort((a, b) => {
      const va = cleTri(a), vb = cleTri(b);
      return (va > vb ? 1 : va < vb ? -1 : 0) * tri.sens;
    });
    $('#t-segments').innerHTML = `<thead><tr>${cols.map((c) => `<th data-c="${c[0]}">${c[1]}${tri.cle === c[0] ? (tri.sens > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('')}</tr></thead>` +
      `<tbody>${lignes.map((g) => `<tr data-a="${g.debut}" data-b="${g.fin}">${cols.map((c) => `<td>${c[2](g, res)}</td>`).join('')}</tr>`).join('')}</tbody>`;
    // bilan par type
    const bil = ['montée', 'descente', 'plat'].map((t) => {
      const L = res.segments.filter((g) => g.type === t); if (!L.length) return '';
      const dur = L.reduce((s, g) => s + g.duree_s, 0), dh = L.reduce((s, g) => s + g.dh_m, 0), d = L.reduce((s, g) => s + g.distance_m, 0);
      const mvt = L.reduce((s, g) => s + g.mouvement_s, 0), crs = L.reduce((s, g) => s + g.part_course * g.duree_s, 0);
      return `<div class="b"><h4><span class="pastille ${t}">${t}s</span> ${L.length} tronçon${L.length > 1 ? 's' : ''}</h4>` +
        `${duree(dur)}${aPos ? ' · ' + fx(d / 1000, 2) + ' km' : ''} · Δh ${fx(dh)} m<br>` +
        (t !== 'plat' ? `vitesse verticale moyenne <b>${fx(dh / dur * 3600)} m/h</b>` : '') +
        (aPos ? ` · vitesse ${kmh(d / Math.max(1, mvt))} km/h` : '') + ` · course ${fx(crs / dur * 100)} %</div>`;
    }).join('');
    $('#bilan-types').innerHTML = bil;
  }

  /* ------------------------------------------------------ pente → vitesse */
  let gPente = null, gTemps = null;
  function valeurClasse(c, v) {
    if (v === 'v') return [c.v_med * 3.6, c.v_q1 * 3.6, c.v_q3 * 3.6];
    if (v === 'vz') return [c.vz_med, c.vz_q1, c.vz_q3];
    if (v === 'gap') return [c.gap_med * 3.6, NaN, NaN];
    if (v === 'cad') return [c.cad_med, NaN, NaN];
    return [c.part_course * 100, NaN, NaN];
  }
  function graphePente() {
    const sortie = etat.sorties[etat.courante]; if (!sortie) return;
    const res = sortie.res, v = $('#s-var').value, parties = $('#c-parties').checked, autres = $('#c-autres').checked;
    const C = res.courbe, MIN = 20;
    if (res.sources.position === 'aucune') { $('#g-pente').innerHTML = '<p class="aide">Il faut une position (GPS du téléphone ou GPX de montre) pour calculer la pente.</p>'; $('#t-pente').innerHTML = ''; return; }
    const xs = C.tout.map((c) => c.pente * 100);
    const val = (cl) => cl.map((c) => (c.n >= MIN ? valeurClasse(c, v)[0] : null)).map((x) => (estNum(x) ? x : null));
    const series = [{ label: 'Sortie entière', stroke: '#17322a', width: 2.2, data: val(C.tout), points: { show: true, size: 5 } }];
    const q1 = C.tout.map((c) => (c.n >= MIN ? valeurClasse(c, v)[1] : null)).map((x) => (estNum(x) ? x : null));
    const q3 = C.tout.map((c) => (c.n >= MIN ? valeurClasse(c, v)[2] : null)).map((x) => (estNum(x) ? x : null));
    const aQ = q1.some((x) => x !== null);
    if (aQ) { series.push({ label: '1er quartile', stroke: 'rgba(23,50,42,.35)', width: 1, dash: [3, 3], data: q1 }); series.push({ label: '3e quartile', stroke: 'rgba(23,50,42,.35)', width: 1, dash: [3, 3], data: q3 }); }
    if (parties) {
      const noms = C.parties.length === 2 ? ['1re moitié', '2e moitié'] : C.parties.map((_, k) => `partie ${k + 1}`);
      const cc = ['#2b8a3e', '#d9480f', '#1c6fb8', '#7b3fa0'];
      C.parties.forEach((p, k) => series.push({ label: noms[k], stroke: cc[k % 4], width: 1.6, data: val(p), points: { show: true, size: 4 } }));
    }
    if (autres) {
      const pal = ['#8a5a00', '#5a3d8a', '#00727a', '#a3324a'];
      etat.sorties.forEach((s2, k) => {
        if (k === etat.courante || s2.res.sources.position === 'aucune') return;
        series.push({ label: s2.nom, stroke: pal[k % 4], width: 1.4, dash: [6, 3], data: val(s2.res.courbe.tout), points: { show: true, size: 3 } });
      });
    }
    const unite = { v: 'km/h', vz: 'm/h', gap: 'km/h', cad: 'pas/min', course: '%' }[v];
    const W = Math.max(320, $('#o-pente').clientWidth - 30);
    if (gPente) gPente.destroy();
    $('#g-pente').innerHTML = '';
    const util = C.tout.map((c, k) => (c.n >= MIN ? k : -1)).filter((k) => k >= 0);
    const xmin = util.length ? xs[util[0]] - 2.5 : -40, xmax = util.length ? xs[util[util.length - 1]] + 2.5 : 40;
    gPente = new uPlot({
      width: W, height: 330,
      scales: { x: { time: false, range: [xmin, xmax] } },
      axes: [{ label: 'pente (%)', values: (u, vs) => vs.map((x) => fx(x) + ' %'), grid: { stroke: '#eceeeb' } }, { label: unite, size: 56, grid: { stroke: '#eceeeb' } }],
      series: [{ label: 'Pente', value: (u, x) => (x == null ? '–' : fx(x, 1) + ' %') }].concat(series.map((s) => ({ label: s.label, stroke: s.stroke, width: s.width, dash: s.dash, points: s.points || { show: false }, spanGaps: true, value: (u, x) => (x == null ? '–' : fx(x, v === 'v' || v === 'gap' ? 1 : 0) + ' ' + unite) }))),
      hooks: { drawClear: [(u) => { const x0 = u.valToPos(0, 'x', true); u.ctx.strokeStyle = '#c9cfca'; u.ctx.beginPath(); u.ctx.moveTo(x0, u.bbox.top); u.ctx.lineTo(x0, u.bbox.top + u.bbox.height); u.ctx.stroke(); }] },
    }, [xs].concat(series.map((s) => s.data)), $('#g-pente'));
    // temps passé par classe
    if (gTemps) gTemps.destroy();
    $('#g-temps-pente').innerHTML = '<div class="graphe"><div class="titre">Temps en mouvement par classe de pente (min)</div></div>';
    const barres = uPlot.paths.bars({ size: [0.85, 40] });
    gTemps = new uPlot({
      width: W, height: 150, legend: { show: false },
      scales: { x: { time: false, range: [xmin, xmax] } },
      axes: [{ values: (u, vs) => vs.map((x) => fx(x) + ' %'), grid: { show: false } }, { size: 56, grid: { stroke: '#eceeeb' } }],
      series: [{}, { label: 'minutes', fill: 'rgba(31,94,75,.55)', stroke: '#1f5e4b', paths: barres, points: { show: false } }],
    }, [xs, C.tout.map((c) => c.n / 60)], $('#g-temps-pente').firstChild);
    // tableau
    const tl = C.tout.filter((c) => c.n >= MIN);
    $('#t-pente').innerHTML = '<thead><tr><th>Pente</th><th>Temps</th><th>Vitesse (km/h)</th><th>Allure</th><th>V. verticale (m/h)</th><th>GAP</th><th>Cadence</th><th>Course</th>' +
      (C.parties.length === 2 ? '<th>Vitesse 1re moitié</th><th>Vitesse 2e moitié</th><th>Écart</th>' : '') + '</tr></thead><tbody>' +
      tl.map((c) => {
        const k = Math.round((c.pente + 0.4) / C.pas), p1 = C.parties[0] && C.parties[0][k], p2 = C.parties[1] && C.parties[1][k];
        const ok1 = p1 && p1.n >= MIN, ok2 = p2 && p2.n >= MIN;
        return `<tr><td>${fx(c.pente * 100, 1)} %</td><td>${duree(c.n)}</td><td>${kmh(c.v_med)}</td><td>${allure(c.v_med)}</td><td>${fx(c.vz_med)}</td><td>${allure(c.gap_med)}</td><td>${fx(c.cad_med)}</td><td>${fx(c.part_course * 100)} %</td>` +
          (C.parties.length === 2 ? `<td>${ok1 ? kmh(p1.v_med) : '–'}</td><td>${ok2 ? kmh(p2.v_med) : '–'}</td><td>${ok1 && ok2 ? fx((p2.v_med / p1.v_med - 1) * 100, 0) + ' %' : '–'}</td>` : '') + '</tr>';
      }).join('') + '</tbody>';
  }

  /* --------------------------------------------------------------- carte */
  function couleurPente(p) {
    if (!estNum(p)) return '#8f9893';
    const e = [[-0.25, '#08306b'], [-0.15, '#2171b5'], [-0.07, '#6baed6'], [-0.03, '#b7d4ea'], [0.03, '#9aa39e'], [0.07, '#fdd0a2'], [0.15, '#fd8d3c'], [0.25, '#d94801'], [9, '#7f2704']];
    for (const [s, c] of e) if (p < s) return c;
    return '#7f2704';
  }
  function couleurVz(v) {
    if (!estNum(v)) return '#8f9893';
    const e = [[-2000, '#08306b'], [-1000, '#2171b5'], [-300, '#6baed6'], [-100, '#b7d4ea'], [100, '#9aa39e'], [400, '#fdd0a2'], [800, '#fd8d3c'], [1200, '#d94801'], [1e9, '#7f2704']];
    for (const [s, c] of e) if (v < s) return c;
    return '#7f2704';
  }
  function dessinerCarte() {
    const res = etat.sorties[etat.courante].res, s = res.sec;
    if (typeof L === 'undefined') { $('#carte').textContent = 'Carte indisponible.'; return; }
    if (!etat.carte) {
      etat.carte = L.map('carte', { preferCanvas: true });
      L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 18, attribution: '© OpenStreetMap' }).addTo(etat.carte);
      etat.couche = L.layerGroup().addTo(etat.carte);
    }
    etat.couche.clearLayers();
    if (res.sources.position === 'aucune') { $('#legende-carte').textContent = 'Pas de position pour cette sortie.'; return; }
    const mode = $('#s-couleur').value;
    const segDe = new Int8Array(s.n); for (const g of res.segments) for (let i = g.debut; i < g.fin; i++) segDe[i] = g.signe;
    const coul = (i) => mode === 'pente' ? couleurPente(s.pente[i]) : mode === 'vz' ? couleurVz(s.vz[i])
      : mode === 'regime' ? (COUL_REGIME[s.regime[i]] || '#8f9893') : (segDe[i] > 0 ? COUL['montée'] : segDe[i] < 0 ? COUL.descente : COUL.plat);
    let pts = [], c0 = null; const bornes = L.latLngBounds([]);
    const pas = s.n > 40000 ? 3 : 2;
    for (let i = 0; i < s.n; i += pas) {
      if (!estNum(s.lat[i])) { if (pts.length > 1) L.polyline(pts, { color: c0, weight: 4, opacity: .9 }).addTo(etat.couche); pts = []; c0 = null; continue; }
      const c = coul(i), p = [s.lat[i], s.lon[i]]; bornes.extend(p);
      if (c !== c0 && pts.length) { pts.push(p); L.polyline(pts, { color: c0, weight: 4, opacity: .9 }).addTo(etat.couche); pts = [p]; }
      else pts.push(p);
      c0 = c;
    }
    if (pts.length > 1) L.polyline(pts, { color: c0, weight: 4, opacity: .9 }).addTo(etat.couche);
    for (const r of res.reperes) if (r.i >= 0 && r.i < s.n && estNum(s.lat[r.i])) L.marker([s.lat[r.i], s.lon[r.i]], { title: r.nom }).bindTooltip(r.nom).addTo(etat.couche);
    etat.curseurCarte = L.circleMarker(bornes.getCenter(), { radius: 7, color: '#17322a', fillColor: '#ff8a4c', fillOpacity: 1, weight: 2 }).addTo(etat.couche);
    if (bornes.isValid()) etat.carte.fitBounds(bornes, { padding: [20, 20] });
    const leg = {
      pente: [['< −15 %', '#2171b5'], ['−7 %', '#6baed6'], ['plat', '#9aa39e'], ['+7 %', '#fdd0a2'], ['+15 %', '#fd8d3c'], ['> +25 %', '#7f2704']],
      vz: [['< −1000 m/h', '#2171b5'], ['−300', '#6baed6'], ['≈ 0', '#9aa39e'], ['+400', '#fdd0a2'], ['+800', '#fd8d3c'], ['> +1200', '#7f2704']],
      regime: [['course', COUL.course], ['marche', COUL.marche], ['arrêt', COUL.arret]],
      segment: [['montée', COUL['montée']], ['plat', COUL.plat], ['descente', COUL.descente]],
    }[mode];
    $('#legende-carte').innerHTML = leg.map(([l, c]) => `<span><i style="background:${c}"></i>${l}</span>`).join('') + '<span class="aide">· le point orange suit le curseur des graphiques</span>';
  }

  /* ------------------------------------------------------------ réglages */
  const CHAMPS = [
    ['Altitude', [
      ['calibration', 'Recalage du baromètre', 'select', { auto: 'automatique', derive: 'sur le GPS, dérive corrigée', constante: 'sur le GPS, décalage constant', depart: "sur l'altitude de départ", aucune: 'aucun' }],
      ['altitude_depart', 'Altitude de départ (m)', 'number', null, 'pour le recalage « départ »'],
      ['fenetre_derive_min', 'Fenêtre de dérive (min)', 'number', null, 'variations plus lentes : météo, corrigées'],
      ['source_reference', 'Altitude de référence', 'select', { auto: 'automatique', telephone: 'GPS du téléphone', gpx: 'GPX de montre' }],
    ]],
    ['Position', [
      ['source_position', 'Source de la position', 'select', { auto: 'automatique', telephone: 'GPS du téléphone', gpx: 'GPX de montre' }],
      ['decalage_gpx_s', 'Décalage du GPX (s)', 'number', null, "si l'horloge de la montre diffère"],
      ['gps_precision_max_m', 'Précision GPS max. (m)', 'number'],
      ['ondulation_geoide_m', 'Ondulation du géoïde (m)', 'number', null, 'vide = auto (50 m en France) ; anciens téléphones seulement'],
    ]],
    ['Calculs', [
      ['fenetre_vz_s', 'Vitesse verticale : fenêtre (s)', 'number'],
      ['fenetre_pente_m', 'Pente : fenêtre (m)', 'number'],
    ]],
    ['Montées et descentes', [
      ['seuil_pente', 'Seuil de pente (fraction)', 'number', null, '0,05 = 5 %'],
      ['seuil_vz', 'Seuil sans GPS (m/h)', 'number'],
      ['denivele_min_m', 'Dénivelé minimal (m)', 'number'],
      ['duree_min_s', 'Durée minimale (s)', 'number'],
    ]],
    ['Pas et allure', [
      ['seuil_pas_g', 'Seuil de détection des pas (g)', 'number'],
      ['cadence_course', 'Cadence de course (pas/min)', 'number'],
      ['cadence_course_basse', 'Cadence basse de course', 'number', null, 'course si impacts ≥ seuil ci-dessous'],
      ['impact_course_g', 'Impact de course (g)', 'number'],
      ['seuil_arret_g', "Agitation d'arrêt (g)", 'number'],
      ['parties', 'Parties comparées (fatigue)', 'number'],
    ]],
  ];
  function formReglages() {
    $('#f-reglages').innerHTML = CHAMPS.map(([leg, champs]) => `<fieldset><legend>${leg}</legend>` + champs.map(([k, l, t, opts, expl]) => {
      const v = options[k];
      const ctl = t === 'select' ? `<select name="${k}">${Object.entries(opts).map(([a, b]) => `<option value="${a}"${a === v ? ' selected' : ''}>${b}</option>`).join('')}</select>`
        : `<input name="${k}" type="number" step="any" value="${v === null || v === undefined ? '' : v}">`;
      return `<label>${l}${ctl}</label>${expl ? `<div class="expl">${expl}</div>` : ''}`;
    }).join('') + '</fieldset>').join('');
  }
  function lireReglages() {
    for (const el of $('#f-reglages').elements) {
      if (!el.name) continue;
      if (el.type === 'number') options[el.name] = el.value === '' ? null : Number(el.value);
      else options[el.name] = el.value;
    }
    try { localStorage.setItem('trailpoche-options', JSON.stringify(options)); } catch (e) { /* rien */ }
  }
  async function recalculer() {
    lireReglages();
    attente('Recalcul…'); await pause();
    for (const s of etat.sorties) s.res = M.analyser(s.brut, options, s.gpx);
    attente(null);
    afficher(etat.courante);
  }

  /* -------------------------------------------------------------- exports */
  function telecharger(nom, texte, type) {
    if (ANDROID && ANDROID.partager) { ANDROID.partager(nom, type, texte); return; }
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([texte], { type }));
    a.download = nom; document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(a.href); a.remove(); }, 1000);
  }
  function nomBase(res) { const d = new Date(res.sec.t0); return 'TrailPoche_' + d.toISOString().slice(0, 16).replace(/[-:]/g, '').replace('T', '-'); }
  function exporter(type) {
    const res = etat.sorties[etat.courante].res, b = nomBase(res);
    if (type === 'segments') telecharger(b + '_segments.csv', M.csvSegments(res), 'text/csv');
    else if (type === 'secondes') telecharger(b + '_secondes.csv', M.csvSecondes(res), 'text/csv');
    else if (type === 'gpx') telecharger(b + '.gpx', M.gpx(res), 'application/gpx+xml');
    else if (type === 'pente') {
      const C = res.courbe, L = ['pente_pct;secondes;vitesse_km_h;vitesse_verticale_m_h;gap_km_h;cadence;part_course_pct' + C.parties.map((_, k) => `;vitesse_partie${k + 1}_km_h`).join('')];
      C.tout.forEach((c, k) => { if (c.n) L.push([c.pente * 100, c.n, c.v_med * 3.6, c.vz_med, c.gap_med * 3.6, c.cad_med, c.part_course * 100].concat(C.parties.map((p) => p[k].v_med * 3.6)).map((x) => (estNum(x) ? (+x).toFixed(2) : '')).join(';').replace(/\./g, ',')); });
      telecharger(b + '_pente_vitesse.csv', '\ufeff' + L.join('\r\n'), 'text/csv');
    }
  }
  function infosTechniques(res) {
    const m = res.meta || {}, o = res.options;
    $('#infos-techniques').textContent = `Moteur TrailPoche ${res.version} · fichiers : ${(etat.sorties[etat.courante].brut.fichiers || []).join(', ')}\n` +
      `Appareil : ${JSON.stringify(m.appareil || {})}\nCapteurs : ${JSON.stringify(m.capteurs || {})}\n` +
      `Paramètres : ${JSON.stringify(Object.fromEntries(Object.entries(o).filter(([k]) => k !== 't0')))}`;
  }

  /* ---------------------------------------------------------- événements */
  $('#f-zip').addEventListener('change', async (e) => { const f = await lireFichiers(e.target.files); e.target.value = ''; ouvrir(f); });
  $('#f-gpx').addEventListener('change', async (e) => {
    const f = await lireFichiers(e.target.files); e.target.value = '';
    if (etat.courante < 0) { $('#etat').textContent = "Ouvrez d'abord une sortie, puis ajoutez le GPX."; return; }
    ajouterGpx(f[0]);
  });
  $('#choix-sortie').addEventListener('change', (e) => afficher(+e.target.value));
  ['dragenter', 'dragover'].forEach((ev) => document.addEventListener(ev, (e) => { e.preventDefault(); document.body.classList.add('survol'); }));
  ['dragleave', 'drop'].forEach((ev) => document.addEventListener(ev, (e) => { e.preventDefault(); if (ev === 'drop' || e.target === document.documentElement) document.body.classList.remove('survol'); }));
  document.addEventListener('drop', async (e) => { const f = await lireFichiers(e.dataTransfer.files); if (f.length) ouvrir(f); });
  $('#depot').addEventListener('click', () => $('#f-zip').click());
  $$('#onglets button').forEach((b) => b.addEventListener('click', () => {
    $$('#onglets button').forEach((x) => x.classList.toggle('actif', x === b));
    $$('.onglet').forEach((o) => o.classList.toggle('hidden', o.id !== 'o-' + b.dataset.o));
    if (b.dataset.o === 'pente') graphePente();
    if (b.dataset.o === 'carte') { dessinerCarte(); setTimeout(() => etat.carte && etat.carte.invalidateSize(), 60); }
    if (b.dataset.o === 'profil') { const W = largeur(); etat.graphes.forEach((g) => g.u.setSize({ width: W, height: g.u.height })); }
  }));
  $$('input[name=axe]').forEach((r) => r.addEventListener('change', () => { etat.axe = r.value; construireGraphes(etat.sorties[etat.courante].res); }));
  $('#c-allure').addEventListener('change', (e) => { etat.allure = e.target.checked; construireGraphes(etat.sorties[etat.courante].res); });
  $('#b-zoom0').addEventListener('click', zoomTout);
  $$('.f-type').forEach((c) => c.addEventListener('change', () => tableSegments(etat.sorties[etat.courante].res)));
  $('#t-segments').addEventListener('click', (e) => {
    const th = e.target.closest('th');
    if (th) { const c = th.dataset.c; tri = { cle: c, sens: tri.cle === c ? -tri.sens : 1 }; tableSegments(etat.sorties[etat.courante].res); return; }
    const tr = e.target.closest('tr[data-a]'); if (!tr) return;
    $('#onglets button[data-o=profil]').click();
    const g = etat.sorties[etat.courante].res.segments.find((x) => x.debut === +tr.dataset.a);
    if (g) zoomSegment(g); else zoomSur(+tr.dataset.a, +tr.dataset.b);
    window.scrollTo({ top: $('#onglets').offsetTop - 60, behavior: 'smooth' });
  });
  ['#s-var', '#c-parties', '#c-autres'].forEach((s) => $(s).addEventListener('change', graphePente));
  $('#s-couleur').addEventListener('change', dessinerCarte);
  $('#b-recalc').addEventListener('click', recalculer);
  $('#b-defauts').addEventListener('click', () => { options = Object.assign({}, M.DEFAUTS); formReglages(); recalculer(); });
  $$('[data-ex]').forEach((b) => b.addEventListener('click', () => exporter(b.dataset.ex)));
  let minuteur = null;
  window.addEventListener('resize', () => {
    clearTimeout(minuteur);
    minuteur = setTimeout(() => {
      const W = largeur(); etat.graphes.forEach((g) => g.u.setSize({ width: W, height: g.u.height }));
      if (!$('#o-pente').classList.contains('hidden')) graphePente();
    }, 150);
  });

  /* ------------------------------------------ ouverture depuis l'appli */
  async function depuisAndroid() {
    const id = new URLSearchParams(location.search).get('session');
    if (!id) return;
    $('#f-zip').parentElement.classList.add('hidden');
    attente('Lecture de la sortie…');
    try {
      const noms = JSON.parse(ANDROID ? ANDROID.listeFichiers(id) : '[]');
      const fichiers = [];
      for (const nom of noms) {
        const r = await fetch('/session/' + encodeURIComponent(id) + '/' + encodeURIComponent(nom));
        fichiers.push({ nom, donnees: new Uint8Array(await r.arrayBuffer()) });
      }
      await ouvrir(fichiers, id);
    } catch (e) { $('#etat').textContent = 'Lecture impossible : ' + e.message; attente(null); }
  }
  window.TrailPocheUI = { ouvrir, etat };
  depuisAndroid();
})();
