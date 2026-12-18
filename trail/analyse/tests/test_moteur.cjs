// Vérifie le moteur sur une sortie simulée dont on connaît la vérité.
//   node test_moteur.cjs dossier_simule [--gpx] [--verbeux]
const fs = require('fs');
const path = require('path');
const M = require('../src/moteur.js');

const dossier = process.argv[2];
const avecGpx = process.argv.includes('--gpx');
const verbeux = process.argv.includes('--verbeux');
const verite = JSON.parse(fs.readFileSync(path.join(dossier, 'verite.json'), 'utf8'));
let echecs = 0;
function verifier(nom, obtenu, attendu, tolRel, tolAbs = 0) {
  const ok = Math.abs(obtenu - attendu) <= Math.max(tolAbs, Math.abs(attendu) * tolRel);
  if (!ok) echecs++;
  console.log(`${ok ? 'OK  ' : 'ÉCHEC'} ${nom}: ${(+obtenu).toFixed(2)} (attendu ${(+attendu).toFixed(2)})`);
}

(async () => {
  const zip = fs.readdirSync(dossier).find((f) => f.endsWith('.zip'));
  const t = Date.now();
  const brut = await M.chargerSortie([{ nom: zip, donnees: new Uint8Array(fs.readFileSync(path.join(dossier, zip))) }]);
  const gpx = avecGpx ? M.lireGpx(fs.readFileSync(path.join(dossier, 'montre.gpx'), 'utf8')) : null;
  const tl = Date.now();
  const res = M.analyser(brut, avecGpx ? { source_position: 'gpx' } : {}, gpx);
  console.log(`lecture ${tl - t} ms, analyse ${Date.now() - tl} ms ; sources`, res.sources, res.avertissements);
  const T = res.totaux;
  verifier('distance (m)', T.distance_m, verite.distance_m, 0.03);
  verifier('D+ (m)', T.dplus_m, verite.dplus_m, 0.05);
  verifier('D- (m)', T.dmoins_m, verite.dmoins_m, 0.05);
  verifier('nombre de pas', T.nb_pas, verite.nb_pas, 0.03);
  verifier('part course', T.part_course, verite.part_course, 0, 0.05);
  verifier('part marche', T.part_marche, verite.part_marche, 0, 0.05);
  verifier('part arrêt', T.part_arret, verite.part_arret, 0, 0.01);
  const vraies = verite.segments.filter((s) => s.type !== 'plat');
  const trouvees = res.segments.filter((s) => s.type !== 'plat');
  verifier('montées + descentes', trouvees.length, vraies.length, 0, 0);
  for (const v of vraies) {
    const s = trouvees.find((x) => x.type === v.type && Math.abs(x.km_debut - v.km_debut) < 0.35);
    if (!s) { echecs++; console.log('ÉCHEC segment non trouvé', v); continue; }
    verifier(`${v.type} km ${v.km_debut.toFixed(1)} Δh`, s.dh_m, v.dh_m, 0.06, 5);
    verifier(`${v.type} km ${v.km_debut.toFixed(1)} vitesse verticale (m/h)`, s.vz_m_h, v.vz_m_h, 0.08, 30);
  }
  // cadence en course : secondes de course
  const s = res.sec; const cc = [], cm = [];
  for (let i = 0; i < s.n; i++) { if (s.regime[i] === 3 && s.cad[i] > 0) cc.push(s.cad[i]); if (s.regime[i] === 2 && s.cad[i] > 0) cm.push(s.cad[i]); }
  verifier('cadence en course', M.mediane(cc), verite.cadence_course, 0.04);
  verifier('cadence en marche', M.mediane(cm), verite.cadence_marche, 0.06);
  if (verbeux) {
    console.table(res.segments.map((g) => ({ n: g.n, type: g.type, km: g.km_debut.toFixed(2), d: g.distance_m.toFixed(0), dh: g.dh_m.toFixed(0), vz: g.vz_m_h.toFixed(0), v: (g.vitesse_m_s * 3.6).toFixed(1), cad: g.cadence.toFixed(0), run: (g.part_course * 100).toFixed(0), imp: g.impact_med_g.toFixed(2) })));
    console.table(verite.segments);
  }
  // exports
  if (!M.csvSegments(res).includes('montée')) { echecs++; console.log('ÉCHEC export CSV'); }
  if (!M.gpx(res).includes('<trkpt')) { echecs++; console.log('ÉCHEC export GPX'); }
  console.log(echecs ? `${echecs} échec(s)` : 'Tous les contrôles passent.');
  process.exit(echecs ? 1 : 0);
})().catch((e) => { console.error(e); process.exit(2); });
